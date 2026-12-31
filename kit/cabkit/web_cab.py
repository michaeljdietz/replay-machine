"""The cabinet as the phone page sees it: what is running, its picture and sound, and who is watching.

Games: the emulator itself sends its picture (MPEG-1) and sound over the network command STREAMING_TOGGLE, only while
somebody is watching. Menus: a picture whenever something changes.
"""
import collections
import contextlib
import json
import os
import re
import select
import socket
import struct
import subprocess
import threading
import time
import zlib

import controls
import files
import library
import png
import simple
import volume
import web_common
from framebuffer import DEVICE as FRAMEBUFFER
from framebuffer import Geometry
from paths import RETROARCH_PORT, SHARE, SHM
from web_common import log
from web_keyboard import Keyboard, key_codes

LOCAL = '127.0.0.1'
STREAM_PORT = 56402  # web/stream.cfg has the settings of the stream, cab_sync.py the address
EMULATOR_LOG = os.environ.get('CAB_RALOG', '/dev/shm/runcommand.log')
STICK_WAYS = os.environ.get('CAB_WAYS', '/home/pi/cabmenu/ways.txt')
WATCHED = SHM + '/cab-eye'  # while this file is fresh, the menu makes pictures of itself
MENU_PICTURE = SHM + '/cab-screen'
NEXT_GAME = SHM + '/cab-play'

WIDTH, HEIGHT = 240, 320
LINE = WIDTH * 3
PICTURE = LINE * HEIGHT  # bytes: red, green, blue

ENOUGH = 60000  # bytes of film to pass on at once
STILL_LIVE = 1.5  # seconds without film until it counts as stopped
BETWEEN_TOGGLES = 3
STOP_TIME = 15  # seconds a game has to stop
NOT_POPULAR = 9999
MOST_HELD = 12  # buttons at once

SCREENS = {'settings.py': 'settings', 'gameset.py': 'settings', 'simple.py': 'simple', 'attract.py': 'attract'}
ATTRACT_PROGRAM = '|^[^ ]*python3 [^ ]*/attract.py'
SETTINGS_PROGRAMS = '|^[^ ]*python3 [^ ]*/gameset.py page|^[^ ]*python3 [^ ]*/settings.py'


def _command_lines():
    """The words of the command line of every program that is running."""
    for name in os.listdir('/proc'):
        if name.isdigit():
            try:
                data = files.read_bytes('/proc/%s/cmdline' % name)
            except OSError:  # it has just ended
                continue
            if data:
                yield data.decode('utf-8', 'replace').rstrip('\0').split('\0')


def _what_runs():
    """(command line of the emulator, name of the screen, is the main menu there). None = isn't running"""
    emulator = screen = None
    menu = False
    for words in _command_lines():
        name = os.path.basename(words[0])
        if name == 'retroarch':
            emulator = words
        elif words[0].endswith('/emulationstation/emulationstation'):
            menu = True
        elif name.startswith('python3') and len(words) > 1 and words[2:3] not in (['start'], ['end']):
            # start and end: the same programs, but only for a moment around a game and without a screen
            screen = SCREENS.get(os.path.basename(words[1]), screen)
    return emulator, screen, menu


class Cab:
    """What is running, and everybody who watches."""

    def __init__(self):
        self.jobs = controls.load()
        self.keyboard = Keyboard()
        self.viewers = []
        self.state = {}
        self.rights = web_common.rights()
        self.upright = 'ROTATE=1' not in files.read_text(SHARE + '/cab-settings.txt')  # the side the monitor lies on
        self._games = None  # {zip file name: game}
        self._viewers_lock = threading.Lock()
        self._somebody_came = threading.Event()
        self._starting = threading.Lock()
        self._rotation = (None, None)  # game, quarter turns

        self._commands = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._commands.settimeout(.25)
        self._last_film = 0.
        self._last_toggle = 0.
        self._emulator_ready = None  # since when it answers
        self._film = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._film.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 20)
        self._film.bind((LOCAL, STREAM_PORT))

        self._shown = None  # which menu picture was sent last, and to whom
        self._shown_to = set()
        self._png = b''

    def start(self):
        for loop in (self._watch_programs, self._pass_film, self._send_screens):
            threading.Thread(target=loop, daemon=True).start()

    # ---- the games in the menu

    def games(self):
        """The games in the menu, the most popular first.

        r = zip file name, x = picture name, n = title, p = path, s = category, y = year, two = number of players,
        up = made for an upright screen, both = the players play at the same time.
        """
        try:
            facts = {game['r']: game for game in library.base()['games']}
        except (OSError, KeyError, TypeError, ValueError) as error:
            log('games:', repr(error))
            facts = {}
        by_popularity = sorted(facts, key=lambda rom: -float(facts[rom].get('k') or 0))
        rank = {rom: i for i, rom in enumerate(by_popularity)}
        games = []
        for picture, (title, path) in simple.games().items():
            rom = os.path.basename(path)[:-4]
            fact = facts.get(rom, {})
            players = fact.get('p', 1)
            games.append({
                'r': rom, 'x': picture, 'n': title, 'p': path, 's': fact.get('s', ''), 'y': fact.get('y', ''),
                'two': int(players), 'up': fact.get('up', 0), 'both': int(players > 1 and not fact.get('t'))})
        games.sort(key=lambda game: rank.get(game['r'], NOT_POPULAR))
        self._games = {game['r']: game for game in games}
        return games

    def forget_games(self):
        """The list has changed."""
        self._games = None

    def _game(self, rom):
        if self._games is None:
            self.games()
        return self._games.get(rom, {})

    # ---- what is running

    def _watch_programs(self):
        """Twice a second while somebody watches."""
        while True:
            if not self.viewers:
                self._somebody_came.wait()
                self._somebody_came.clear()
                self.jobs = controls.load()
            try:
                self._update()
            except Exception as error:  # the page must go on whatever happens here
                log('state:', repr(error))
            time.sleep(.4)

    def _update(self):
        rights = web_common.rights()
        if rights != self.rights:
            self.rights = rights
            self.state = {}
            if rights < web_common.PLAY:
                for viewer in list(self.viewers):
                    self.keyboard.hold(viewer, ())
        state = self._find_state()
        if state != self.state:
            self.state = state
            self.tell_all()
        if rights:
            _touch(WATCHED)

    def _find_state(self):
        """What the page shows.

        at = game, menu, other or one of SCREENS, r = zip file name, n = title, turn = quarter turns, both = the players
        play at the same time, ways = how many the stick has, tall = the picture is upright.
        """
        emulator, screen, menu = _what_runs()
        state = {'at': screen or ('menu' if menu else 'other'), 'r': '', 'n': '', 'turn': 0, 'both': 0, 'ways': 8,
                 'tall': 1}
        if emulator and screen != 'attract':
            path = next((word for word in reversed(emulator) if word.endswith('.zip')), '')
            rom = os.path.basename(path)[:-4]
            game = self._game(rom)
            turns = self._quarter_turns(rom)
            state.update(at='game', r=rom, n=game.get('n', rom), both=game.get('both', 0), turn=turns,
                         ways=_stick_ways(rom))
            # up = the emulator already sends an upright picture
            state['tall'] = 1 if game.get('up') else turns % 2
        return state

    def _quarter_turns(self, rom):
        """How far the emulator turns the picture, for games with an upright screen."""
        if self._rotation[0] != rom or self._rotation[1] is None:
            try:
                with open(EMULATOR_LOG, errors='ignore') as file:
                    turns = re.findall(r'SET_ROTATION: "?(\d)', file.read())
            except OSError:
                turns = []
            self._rotation = (rom, int(turns[-1]) % 4 if turns else None)
        return self._rotation[1] or 0

    # ---- who is watching

    def _message(self):
        jobs = {job: self.jobs[job] for job in ('play', 'back', 'fav', 'exit')}
        return json.dumps(dict(self.state, may=self.rights, jobs=jobs, colors=self.jobs['colors'],
                               keys=self.keyboard.device is not None, layout=web_common.button_places()))

    def tell_all(self):
        message = self._message()
        for viewer in list(self.viewers):
            viewer.send(message)

    def join(self, viewer):
        self.rights = web_common.rights()
        with self._viewers_lock:
            self.viewers.append(viewer)
        self._somebody_came.set()
        viewer.send(self._message())

    def leave(self, viewer):
        with self._viewers_lock:
            if viewer in self.viewers:
                self.viewers.remove(viewer)
        self.keyboard.hold(viewer, ())

    def receive(self, viewer, message):
        """Something from the page: t = its clock, h = names of all buttons it holds now, p = player, do = a wish."""
        if 't' in message:  # there and back, for the delay it shows
            viewer.send(json.dumps({'t': message['t']}))
        if 'h' in message:
            viewer.held = [str(button) for button in message['h']][:MOST_HELD]
            viewer.player = message.get('p') if message.get('p') in (1, 2, 3, 4) else 1
        if self.rights < web_common.PLAY:
            viewer.held = []
            return
        if 'h' in message or viewer.held:
            state = self.state
            self.keyboard.hold(viewer, key_codes(
                viewer.held, viewer.player, state.get('both'), state.get('at') == 'game', self.jobs))
        wish = message.get('do')
        if wish == 'layout':
            web_common.set_button_places(message.get('l'))
            self.tell_all()
        elif wish in ('play', 'settings', 'menu'):
            self.go_to(wish, str(message.get('r', '')))

    # ---- the picture and sound of a game

    def _command(self, command, answer=False):
        """A network command for the emulator. Returns the answer if there should be one, None = there was none."""
        try:
            self._commands.sendto(command, (LOCAL, RETROARCH_PORT))
            return self._commands.recv(99) if answer else None
        except OSError:
            return None

    def _pass_film(self):
        while True:
            if not self._pass_film_on():
                self._switch_film()

    def _pass_film_on(self):
        """Waits for half a second. True = there was some, and it has gone to the viewers."""
        if not select.select([self._film], [], [], .5)[0]:
            return False
        film = self._film.recv(65536)
        self._last_film = time.monotonic()
        while len(film) < ENOUGH and select.select([self._film], [], [], 0)[0]:
            film += self._film.recv(65536)
        if not self.viewers or not self.rights:
            return False
        for viewer in list(self.viewers):
            viewer.send_film(film)
        return True

    def _switch_film(self):
        """Turns the emulator's stream on when somebody watches a game, and off when nobody does."""
        now = time.monotonic()
        is_live = now - self._last_film < STILL_LIVE
        is_watched = bool(self.viewers) and self.rights > 0
        is_wanted = is_watched and self.state.get('at') == 'game'
        if not is_wanted:
            self._emulator_ready = None
        if now - self._last_toggle < BETWEEN_TOGGLES:
            return
        if is_wanted and not is_live:
            # It only listens once the game runs, so it has to have answered a moment ago.
            if self._emulator_ready is None:
                self._emulator_ready = now if self._command(b'VERSION', answer=True) else None
            elif now - self._emulator_ready > .5:
                self._toggle_film(now)
                self._emulator_ready = None
        elif is_live and not is_watched:
            self._toggle_film(now)

    def _toggle_film(self, now):
        self._last_toggle = now
        self._command(b'STREAMING_TOGGLE')

    # ---- pictures of the menus

    def _send_screens(self):
        while True:
            if not self.viewers or not self.rights or self.state.get('at') == 'game':
                self._shown = None
                time.sleep(.3)
                continue
            try:
                self._send_screen(self.state.get('at'))
            except (OSError, ValueError):  # the menu is just starting, or is writing its picture
                pass
            except Exception as error:  # never stop showing the menu
                log('picture:', repr(error))
                time.sleep(1)
            time.sleep(.1)

    def _send_screen(self, at):
        """The main menu leaves pictures of itself, the other screens draw straight to the display."""
        if at == 'menu':
            sign = (at, os.stat(MENU_PICTURE).st_mtime_ns)
            pixels = files.read_bytes(MENU_PICTURE) if sign != self._shown else None
        else:
            memory = files.read_bytes(FRAMEBUFFER)
            sign = (at, zlib.crc32(memory))
            pixels = _from_framebuffer(memory) if sign != self._shown else None
        somebody_new = any(viewer not in self._shown_to for viewer in list(self.viewers))
        if (pixels and len(pixels) == PICTURE) or (somebody_new and self._shown):
            if pixels:
                self._png = png.encode(WIDTH, HEIGHT, pixels if self.upright else _upside_down(pixels), level=1)
            for viewer in list(self.viewers):
                viewer.send(self._png)
            self._shown_to = set(self.viewers)
            self._shown = sign

    # ---- start a game, open the settings, back to the menu

    def go_to(self, place, rom=None):
        """place: play, settings or menu. One at a time. The start-up loop (autostart.sh) does the rest."""
        if self._starting.acquire(False):
            threading.Thread(target=self._go_to, args=(place, rom), daemon=True).start()

    def _go_to(self, place, rom):
        try:
            path = self._game(rom).get('p') if place == 'play' else None
            if place == 'play' and not (path and os.path.exists(path)):
                return
            if not self._stop_game():
                log('the game does not stop')
                return
            if place == 'play':
                files.write_text(NEXT_GAME, path + '\n')
            elif place == 'settings':
                _touch(volume.FLAG)
            if place != 'menu' or self.state.get('at') in ('settings', 'attract'):
                screens = volume.MENU + ATTRACT_PROGRAM + ('' if place == 'settings' else SETTINGS_PROGRAMS)
                subprocess.call(['pkill', '-TERM', '-f', screens])
            log(place, rom or '')
            time.sleep(1)
        except Exception as error:  # the next try may work
            log(place, repr(error))
        finally:
            self._starting.release()

    def _stop_game(self):
        """True = no game is running (any more)."""
        if self.state.get('at') != 'game' and not volume.playing():
            return True
        end = time.monotonic() + STOP_TIME
        self._command(b'QUIT')
        while volume.playing() and time.monotonic() < end:
            time.sleep(.3)
        return not volume.playing()


def _touch(path):
    with open(path, 'w'):
        pass


def _stick_ways(rom):
    """4 or 8: how many ways the stick of a game has."""
    found = re.search(r'(?m)^%s (\d)' % re.escape(rom), files.read_text(STICK_WAYS))
    return int(found[1]) if found else 8


def _upside_down(pixels):
    return b''.join(pixels[i:i + 3] for i in range(PICTURE - 3, -1, -3))


def _from_framebuffer(memory):
    """The display's memory lies on its side. Returns an upright picture: red, green, blue."""
    screen = Geometry()
    stride, size = screen.stride, screen.bytes_per_dot
    memory = memory[:stride * screen.height]
    step = screen.height / WIDTH
    if step != 1:
        starts = [int(line * step) * stride for line in range(WIDTH)]
        memory = b''.join(memory[start:start + stride] for start in starts)
    pixels = bytearray(PICTURE)
    for y in range(HEIGHT):
        # One column of the memory is one line of the picture, from right to left.
        column = (2 * y + 1) * screen.width // (2 * HEIGHT) * size
        if size == 4:
            colors = [memory[column + channel::stride][::-1] for channel in (2, 1, 0)]
        else:
            colors = _split_16_bits(memory[column::stride], memory[column + 1::stride])
        for channel in range(3):
            pixels[y * LINE + channel:(y + 1) * LINE:3] = colors[channel][:WIDTH]
    return bytes(pixels)


def _split_16_bits(low, high):
    """Dots with 5 bits of red, 6 of green and 5 of blue, from their two bytes, in reverse."""
    dots = [a | b << 8 for a, b in zip(low, high)][::-1]
    return (bytes(dot >> 11 << 3 for dot in dots),
            bytes((dot >> 5 & 63) << 2 for dot in dots),
            bytes((dot & 31) << 3 for dot in dots))


class Viewer:
    """One phone, with a queue of its own.

    When the network can't keep up, old film is thrown away: late is worse than a short blur.
    """

    MOST_FILM = 180000  # bytes that may wait
    TEXT, BINARY = 1, 2
    FINAL = 0x80

    def __init__(self, connection):
        self.is_open = True
        self.held = []  # names of buttons
        self.player = 1
        self._connection = connection
        self._queue = collections.deque()  # (data, how much of it is film)
        self._waiting_film = 0
        self._changed = threading.Condition()
        threading.Thread(target=self._send_queue, daemon=True).start()

    def send(self, message):
        """Text (str) or a picture (bytes)."""
        with self._changed:
            self._queue.append((message, 0))
            self._changed.notify()

    def send_film(self, film):
        with self._changed:
            if self._waiting_film > self.MOST_FILM:
                self._queue = collections.deque(entry for entry in self._queue if not entry[1])
                self._waiting_film = 0
            self._queue.append((film, len(film)))
            self._waiting_film += len(film)
            self._changed.notify()

    def _send_queue(self):
        while self.is_open:
            with self._changed:
                while not self._queue and self.is_open:
                    self._changed.wait(5)
                if not self.is_open:
                    return
                message, film = self._queue.popleft()
                self._waiting_film -= film
            try:
                self._connection.sendall(self._frame(message))
            except OSError:
                self.close()

    def _frame(self, message):
        """A WebSocket frame, see RFC 6455."""
        kind = self.TEXT if isinstance(message, str) else self.BINARY
        data = message.encode() if isinstance(message, str) else message
        if len(data) < 126:
            size = bytes([len(data)])
        elif len(data) < 1 << 16:
            size = b'\x7e' + struct.pack('>H', len(data))
        else:
            size = b'\x7f' + struct.pack('>Q', len(data))
        return bytes([self.FINAL | kind]) + size + data

    def close(self):
        self.is_open = False
        with self._changed:
            self._changed.notify()
        with contextlib.suppress(OSError):  # it is already gone
            self._connection.shutdown(socket.SHUT_RDWR)
