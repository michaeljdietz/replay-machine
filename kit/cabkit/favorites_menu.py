"""The screen of the favorites menu. simple.py starts it, and the start-up script looks at the code it stops with."""
import contextlib
import os
import signal
import subprocess
import sys
import time

import colors
import controls
import files
import glyphs
import lock
import look
import music
import paths
import saver
import simple
import sounds
import ui
import volume
from canvas import HEIGHT, WIDTH, Screen
from console import Console
from favorites_views import Carousel, Wall
from game_pictures import GamePictures

# What the program stops with.
SET_UP_GAME, NO_FAVORITES = 0, 3
# For gameset.py: the game to set up.
SET_UP_FILE = '/dev/shm/cab-config-game'

STICK = (ui.UP, ui.DOWN, ui.LEFT, ui.RIGHT)
ESCAPE = 1
PRESSED, HELD = 1, 2

# In seconds. A held stick moves on at most this often.
REPEAT = .11
# How long buttons do nothing after a game or a black screen: it was one of them that woke it up.
PAUSE = .3
WAIT = .3
SHORT_WAIT = .001
MESSAGE = 5
# So many games on both sides of the selected one get their pictures ahead of time.
AHEAD = 40

FOOTER_TOP = 266
NAME_TOP, NAME_BOTTOM = 267, 288
NAME_ROOM = 216


class FavoritesMenu:
    """The favorites on the screen, and everything the buttons do with them."""

    def __init__(self, rotation, games, console):
        self.games = games
        self.console = console
        self.screen = Screen(rotation)
        self.pictures = GamePictures(self.screen)
        self.names = [picture for _, _, picture, _ in games]
        self.hints_on_top = not look.load()[1]
        self.view = self._make_view()
        self.at = self._last_selected()
        self.exit_code = None
        # Pictures that are ready or on their way there, and whether there are more to make while nobody plays.
        self.prepared = set()
        self.preparing = True
        self.black = False
        self.black_after = saver.menu() * 60
        self._set_buttons(controls.load())
        self.keys = None
        self.start_held = False
        self.start_since = 0
        # A key that is still held from before counts only when it is pushed again.
        self.pushed = set()
        self.silent_repeat = False
        self.last_touch = self.busy_until = 0

    def _make_view(self):
        _, kind, most_tiles, most_logos = simple.load()
        if kind == simple.CAROUSEL:
            return Carousel(self.screen, self.pictures, self.names)
        logos = kind == simple.WALL_OF_LOGOS
        most = most_logos if logos else most_tiles
        return Wall(self.screen, self.pictures, self.names, most, logos, look.pages())

    def _last_selected(self):
        roms = [game[0] for game in self.games]
        last = files.read_text(simple.SELECTED_FILE).strip()
        return roms.index(last) if last in roms else 0

    def _set_buttons(self, jobs):
        """Which keys open the setup of a game together with 1P Start."""
        if jobs['setup'] == controls.NONE:
            self.setup_keys = ()
        elif jobs['setup'] == jobs['exit']:
            # The button driver makes the key that leaves a game out of this pair.
            self.setup_keys = (controls.CODE[jobs['setup']], ESCAPE)
        else:
            self.setup_keys = (controls.CODE[jobs['setup']],)

    # ---- drawing
    def draw(self):
        self._draw_edges()
        self._draw_name()
        self.view.draw(self.at)
        self.screen.show()

    def _draw_edges(self):
        """everything but the games: title, stripes, hints"""
        self.screen.rect(0, 0, WIDTH, HEIGHT, colors.BACKGROUND)
        head = [colors.BACKGROUND] * (WIDTH * 40)
        foot = [colors.FOOTER] * (WIDTH * HEIGHT)
        hints = [('play', 'PLAY'), ('S+switch', 'ALL GAMES')]
        if self.hints_on_top:
            ui.hint(head, hints, top=11)
        else:
            ui.text(head, 'PICK A GAME', None, 18, 2, colors.WORDS['orange'])
            ui.hint(foot, hints, bottom=311)
            foot[WIDTH * 291 + 16:WIDTH * 291 + 224] = [colors.LINE] * 208
        self.screen.paint(head, 0, 36)
        for i, color in enumerate(colors.STRIPES):
            self.screen.rect(0, 37 + i * 2, WIDTH, 2, color)
        self.screen.paint(foot, FOOTER_TOP, HEIGHT)

    def _draw_name(self):
        name = self.games[self.at][1].upper()
        scale = 2 if glyphs.width(name) * 2 <= NAME_ROOM else 1
        while glyphs.width(name) * scale > NAME_ROOM:
            name = name[:-1]
        pixels = [colors.FOOTER] * (WIDTH * NAME_BOTTOM)
        ui.text(pixels, name, None, 270 if scale == 2 else 274, scale, colors.WORDS['yellow'])
        self.screen.paint(pixels, NAME_TOP, NAME_BOTTOM)

    def _prepare_picture(self):
        """Makes one picture that comes next, while nobody presses anything. False = there are no more to make."""
        count = len(self.games)
        for distance in range(1, min(count, AHEAD)):
            for i in ((self.at + distance) % count, (self.at - distance) % count):
                for size in self.view.sizes:
                    if (i, size) not in self.prepared:
                        self.prepared.add((i, size))
                        self.pictures.get(self.names[i], *size)
                        return True
        return False

    # ---- what the player does
    def _play_music(self):
        """the sound of the selected game, after a moment"""
        path = self.games[self.at][3]
        music.say(os.path.basename(path)[:-4])

    def _remember_selected(self):
        files.write_text(simple.SELECTED_FILE, self.games[self.at][0])

    def _open_keys(self, wait):
        self.keys = volume.Keys(0)
        self.keys.read(wait)

    def _move(self, key, value):
        now = time.time()
        if value == HELD and now - self.busy_until < REPEAT:
            return
        self.busy_until = now
        was, self.at = self.at, self.view.next(self.at, key)
        if self.at == was:
            return
        self._play_music()
        sound_for_every_game = sounds.load()[2]
        self.silent_repeat = value == HELD and not sound_for_every_game
        if not self.silent_repeat:
            sounds.play('move')
        self.preparing = True
        self._draw_name()
        self.view.moved(was, self.at)
        self.screen.show()

    def _play_game(self):
        # If this doesn't work the menu starts with another game selected the next time.
        with contextlib.suppress(OSError):
            self._remember_selected()
        music.say('')
        sounds.play('start')
        self.console.usual()
        subprocess.call(['bash', paths.KIT + '/play.sh', self.games[self.at][3]])
        self.console.quiet()
        self._open_keys(PAUSE)
        self.start_held = False
        self.pushed.clear()
        self.last_touch = time.time()
        self.busy_until = self.last_touch + PAUSE
        self.draw()

    def _set_up_game(self):
        """Leaves the game's name for the start-up script, which then opens its features. False = that didn't work"""
        try:
            self._remember_selected()
            files.write_text(SET_UP_FILE, self.games[self.at][3] + '\n')
        except OSError as error:
            print('setup not opened:', error, file=sys.stderr)
            return False
        self.exit_code = SET_UP_GAME
        return True

    def _is_new(self, key, value):
        """Keeps track of what is held. False for a key that was let go, or is held since before this screen."""
        if key == ui.START:
            self.start_held = value > 0
            if value != HELD:
                self.start_since = time.time()
        if value == PRESSED:
            self.pushed.add(key)
        elif not value:
            self.pushed.discard(key)
            if self.silent_repeat and key in STICK:
                self.silent_repeat = False
                sounds.play('move')
        return value and key in self.pushed

    def handle(self, key, value):
        """One key of the driver: 1 pressed, 2 still held, 0 let go. True = don't use the keys that came with it."""
        if not self._is_new(key, value):
            return False
        now = self.last_touch = time.time()
        if self.black:
            self.black = False
            self.screen.show()
            self.busy_until = now + PAUSE
            return False
        together = self.start_held and now - self.start_since < volume.LEEWAY
        if together and key in self.setup_keys and value == PRESSED and self._set_up_game():
            return True
        # 1P Start and the stick: volume, settings, all games. volume.py does that.
        if self.start_held and key != ui.RED or now < self.busy_until:
            return False
        if key in STICK:
            self._move(key, value)
        elif key == ui.RED and value == PRESSED:
            self._play_game()
            return True
        return False

    def _rest(self):
        """nobody pressed anything"""
        if self.preparing and not self.black:
            self.preparing = self._prepare_picture()

    def _go_black(self):
        self.black = True
        self.preparing = False
        self.screen.show(black=True)
        music.say('')

    def run(self):
        """Returns the code for the start-up script."""
        self.draw()
        self._open_keys(.05)
        self.last_touch = self.busy_until = time.time()
        self._play_music()
        while self.exit_code is None:
            events = self.keys.read(SHORT_WAIT if self.preparing else WAIT)
            if not events:
                self._rest()
            if self.black_after and not self.black and time.time() - self.last_touch > self.black_after:
                self._go_black()
            for key, value in events:
                if self.handle(key, value):
                    break
        return self.exit_code


def _explain_no_favorites():
    if lock.load()['fav'] == lock.SHUT:
        words = 'THEY ARE LOCKED:', 'SEE THE SETTINGS'
    else:
        words = 'PRESS {fav} ON A GAME', 'TO ADD IT'
    ui.say('NO FAVORITES YET', *words, 'teal:HERE ARE ALL GAMES')
    time.sleep(MESSAGE)


def _stop(*_):
    music.say('')
    sys.exit(0)


def main(rotation):
    signal.signal(signal.SIGTERM, _stop)
    console = Console()
    console.quiet()
    try:
        games = simple.favorites()
        if not games:
            _explain_no_favorites()
            return NO_FAVORITES
        return FavoritesMenu(rotation, games, console).run()
    finally:
        console.close()
