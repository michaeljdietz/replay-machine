#!/usr/bin/env python3
"""The helper in the background: volume, button shortcuts, attract mode, power off and updates.

While 1P Start is held, the stick means something else:
  left / right           quieter / louder. Games and the menu each have a volume of their own
  down, for a moment     in the menu: the settings screen
  up, for a moment       in the menu: all games, or just the favorites
  yellow, for a moment   in a game: keep a picture of the screen, for the burn-in maker
(The owner can swap up and down, and pick another button for the pictures: see controls.py.)

The other programs use the functions at the top for the volume and to see what is running.
"""
import os
import socket
import subprocess
import time

import attract
import controls
import fresh
import online
import saver
from files import write_numbers
from keys import COIN, DOWN, LEFT, PRESSED, RELEASED, RIGHT, START, UP, Keys
from paths import MENU_MODE, RETROARCH_PORT, SETTINGS_OPEN, SHM, VOLUME_FILE

MENU_VOLUME_FILE = os.path.join(os.path.dirname(VOLUME_FILE), 'cab-menu-volume.txt')
FIRST_VOLUME, LOWEST, HIGHEST, STEP = 45, 0, 100, 5

# For pgrep: the menu itself (either one), not the script around it.
MENU_PROCESS = '^[^ ]*/emulationstation/emulationstation |^[^ ]*python3 [^ ]*/simple.py [0-9]'
GAME_PROCESS = 'runcommand.sh'
ATTRACT_PROCESS = 'python3 [^ ]*/attract.py'
SETTINGS_PROCESS = '/settings.py|/burnin.py'

PHONE_FILE = SHM + '/cab-eye'  # web.py touches it while somebody looks at the phone page
PHONE_SECONDS = 20

# All times in seconds.
TOGETHER = 1.  # 1P Start and the stick within this time are held together, even when 1P Start drops out again
LEEWAY = 2.  # the stick may come this much later than 1P Start. The same as in settings_controls.py and CabKeys.h
HOLD = .7  # "for a moment"
READ_SECONDS = .25
SAVE_DELAY = 1  # the stick is pushed several times in a row: save only the last volume
MENU_CLOSE_SECONDS = 4
STALE_MARK_SECONDS = 15
UPDATE_IDLE, UPDATE_EVERY = 8, 5
ONLINE_EVERY = 1

# Nobody is there: no need to read the settings for these before the shortest time they can be set to.
SAVER_FROM = 300
ATTRACT_FROM, ATTRACT_EVERY = 55, 10
POWER_OFF_FROM, POWER_OFF_EVERY = 880, 30

LONG_AGO = -99.
MOST_NOTES = 60
MOST_START_NOTES = 12

# Old names, until every caller is changed.
FLAG = SETTINGS_OPEN
MENU = MENU_PROCESS


# ---- volume

def _read_volume(path):
    try:
        with open(path) as file:
            return _in_range(int(file.read().split()[0]))
    except (OSError, ValueError, IndexError):
        return None


def _in_range(volume):
    return max(LOWEST, min(HIGHEST, volume))


def load(menu=False):
    """How loud the games are, or the menu. The menu is as loud as the games until it is changed."""
    for path in (MENU_VOLUME_FILE, VOLUME_FILE) if menu else (VOLUME_FILE,):
        volume = _read_volume(path)
        if volume is not None:
            return volume
    return FIRST_VOLUME


def save(volume, menu=False):
    path = MENU_VOLUME_FILE if menu else VOLUME_FILE
    try:
        if not menu and not os.path.exists(MENU_VOLUME_FILE):
            save(load(), True)  # from now on they go their own ways
        write_numbers(path, volume)
    except OSError as error:
        print('volume not saved:', error)


def set_mixer(volume):
    """Makes the sound this loud right now. False if there is no mixer."""
    for control in ('Headphone', 'PCM', 'Master'):
        # -M: steps that sound even to the ear
        command = ['amixer', '-q', '-M', 'set', control, '%d%%' % volume, 'unmute']
        if subprocess.call(command, stderr=subprocess.DEVNULL) == 0:
            return True
    return False


def step(volume, direction):
    """One step louder (1) or quieter (-1)."""
    return _in_range(volume + STEP * direction)


# ---- what is running

def _is_running(pattern):
    return subprocess.call(['pgrep', '-f', pattern], stdout=subprocess.DEVNULL) == 0


def playing():
    """Is a game running?"""
    return _is_running(GAME_PROCESS)


def _processes(pattern):
    """'number command' of each one, shortened"""
    found = subprocess.run(['pgrep', '-af', pattern], stdout=subprocess.PIPE).stdout.decode('utf-8', 'replace')
    return [line[:80] for line in found.split('\n') if line]


def _process_ids(pattern):
    return [process.split()[0] for process in _processes(pattern)]


def _stop(pattern):
    subprocess.call(['pkill', '-TERM', '-f', pattern])


def _phone_page_in_use():
    try:
        return time.time() - os.path.getmtime(PHONE_FILE) < PHONE_SECONDS
    except OSError:
        return False


def _settings_open():
    return os.path.exists(SETTINGS_OPEN)


def _touch(path):
    open(path, 'w').close()


def _switch_menus():
    """All games, or just the favorites: whichever the menu doesn't show now."""
    try:
        with open(MENU_MODE) as file:
            mode = file.read().strip()
    except OSError:
        mode = 'full'
    with open(MENU_MODE, 'w') as file:
        file.write('full' if mode == 'simple' else 'simple')


# ---- the helper

class Helper:
    """Everything that goes on in the background. run() never ends.

    Moments are times of time.monotonic(), None = not now. The menu can't be told anything while it runs, so it is
    closed: autostart.sh then sees from the marks (files in memory) what to start instead.
    """

    def __init__(self):
        jobs = controls.load()
        self.settings_key, self.switch_key = (DOWN, UP) if jobs['settings'] == 'D' else (UP, DOWN)
        self.picture_key = controls.CODE[jobs['grab']]
        self.coin_shortcut = jobs['coin'] != 'N'
        # The driver sends its coin key for this pair, whatever the menu uses it for.
        self.coin_means_switch = jobs['coin'] == jobs['switch']

        self.notes = set()
        self.start_notes = 0

        self.in_menu = not playing()
        self.volume = load(self.in_menu)
        works = set_mixer(self.volume)
        print('Volume %d%%%s' % (self.volume, '' if works else ': NO MIXER FOUND'), flush=True)
        self.save_volume_at = None

        self.keys = Keys(log=self.note)
        self.last_touch = time.monotonic()
        self.start_held = False
        self.start_since = None  # held since then
        self.start_pressed = LONG_AGO  # stays when it is let go
        self.settings_since = self.switch_since = self.coin_since = self.picture_since = None

        self.menu_must_close = None  # (until when, its process numbers)
        self.copied_updates = fresh.Watch()
        self.online_updates = online.Auto()
        self.next_attract = self.next_power_off = self.next_copied = self.next_online = 0

    def run(self):
        while True:
            for key, value in self.keys.read(READ_SECONDS):
                self.last_touch = time.monotonic()
                self.on_key(key, value)
            self.close_menu_for_sure()
            self.save_volume()
            self.leave_forgotten_game()
            self.start_attract_mode()
            self.power_off()
            self.install_copied_update()
            self.fetch_online_updates()
            self.keep_picture()
            self.follow_shortcut()

    def note(self, text):
        """A line for cab-log.txt, each one only once."""
        if text not in self.notes and len(self.notes) < MOST_NOTES:
            self.notes.add(text)
            print('Shortcuts:', text, flush=True)

    def idle(self):
        """Seconds since the last touch."""
        return time.monotonic() - self.last_touch

    # -- buttons

    def on_key(self, key, value):
        if key == START:
            self.on_start(value)
        elif key == COIN:  # the driver sends one coin press for 1P Start + stick
            self.coin_since = self.held_since(self.coin_since, value) if self.coin_shortcut else None
        elif key == self.picture_key:
            self.picture_since = self.held_since(self.picture_since, value)
        elif key == self.switch_key:
            self.switch_since = self.held_since(self.switch_since, value)
        elif key == self.settings_key:
            # A held stick keeps sending: if the press itself was missed, count from the first one that arrives.
            self.settings_since = (self.settings_since or time.monotonic()) if value != RELEASED else None
        elif key in (LEFT, RIGHT) and value == PRESSED and self.start_is_with_it():
            self.change_volume(1 if key == RIGHT else -1)

    def start_is_with_it(self):
        return self.start_held or self.last_touch - self.start_pressed < TOGETHER

    @staticmethod
    def held_since(since, value):
        if value == PRESSED:
            return time.monotonic()
        return None if value == RELEASED else since

    def on_start(self, value):
        if value == PRESSED:
            self.start_pressed = self.last_touch
        elif value == RELEASED and self.start_notes < MOST_START_NOTES:
            self.start_notes += 1
            stick = ', stick down' if self.settings_since else ', stick up' if self.switch_since else ''
            seconds = self.last_touch - self.start_pressed
            self.note('%d: 1P Start was down for %.2f seconds%s' % (self.start_notes, seconds, stick))
        self.start_held = value != RELEASED
        self.note('1P Start works')
        if value == RELEASED:
            self.start_since = None
        elif value == PRESSED or self.start_since is None:
            self.start_since = time.monotonic()

    def change_volume(self, direction):
        if self.save_volume_at is None:
            self.in_menu = not playing() and not os.path.exists(attract.FLAG)
            self.volume = load(self.in_menu)
        self.volume = step(self.volume, direction)
        self.note('volume changes: %s' % set_mixer(self.volume))
        self.save_volume_at = time.monotonic() + SAVE_DELAY

    def save_volume(self):
        if self.save_volume_at is not None and time.monotonic() > self.save_volume_at:
            self.save_volume_at = None
            save(self.volume, self.in_menu)

    def keep_picture(self):
        """The emulator writes a picture of the game to the folder burn-in."""
        if not self.start_held or self.picture_since is None or time.monotonic() - self.picture_since <= HOLD:
            return
        self.picture_since = None
        if playing():
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as emulator:
                emulator.sendto(b'SCREENSHOT', ('127.0.0.1', RETROARCH_PORT))

    def wanted_shortcut(self):
        """'settings', 'switch' or None"""
        held_before = time.monotonic() - HOLD

        def long_held(since):
            return since is not None and since < held_before

        def held_with_start(since):
            """Together means pressed about together: somebody who plays may hold both, too."""
            if not long_held(since):
                return False
            if abs(since - self.start_pressed) < TOGETHER:
                return True
            return self.start_held and not (self.start_since is not None and since - self.start_since > LEEWAY)

        coin = long_held(self.coin_since)
        if held_with_start(self.settings_since) or coin and not self.coin_means_switch:
            return 'settings'
        if held_with_start(self.switch_since) or coin:
            return 'switch'
        return None

    def follow_shortcut(self):
        shortcut = self.wanted_shortcut()
        if not shortcut:
            return
        self.settings_since = self.switch_since = self.coin_since = None
        self.forget_stale_mark()
        self.note('%s: game running %s, settings open %s, menu %s' % (
            shortcut, _processes(GAME_PROCESS) or 'no', _settings_open(), len(_processes(MENU_PROCESS))))
        if playing() or _settings_open() or not _is_running(MENU_PROCESS):
            return
        if shortcut == 'settings':
            _touch(SETTINGS_OPEN)
        else:
            _switch_menus()
        self.menu_must_close = time.monotonic() + MENU_CLOSE_SECONDS, _process_ids(MENU_PROCESS)
        _stop(MENU_PROCESS)

    def forget_stale_mark(self):
        """The settings are marked as open but are not: left over from something that went wrong."""
        if (_settings_open() and time.time() - os.path.getmtime(SETTINGS_OPEN) > STALE_MARK_SECONDS
                and not _processes(SETTINGS_PROCESS)):
            self.note('settings were marked as open but are not')
            os.remove(SETTINGS_OPEN)

    def close_menu_for_sure(self):
        """The menu was asked to close. If that very one is still there after a while, it is made to."""
        if not self.menu_must_close or time.monotonic() <= self.menu_must_close[0]:
            return
        asked = self.menu_must_close[1]
        left = [process for process in _process_ids(MENU_PROCESS) if process in asked]
        self.menu_must_close = None
        if left and not playing():
            self.note('the menu did not close by itself')
            subprocess.call(['kill', '-KILL'] + left)

    # -- nobody is there

    def leave_forgotten_game(self):
        """Settings > Screen saver: leaves the game, and the menu then goes black. That saves the picture tube."""
        if self.idle() <= SAVER_FROM:
            return
        minutes = saver.load()[1]
        if minutes and self.idle() > minutes * 60:
            self.last_touch = time.monotonic()
            if playing():
                subprocess.call(['pkill', '-TERM', '-x', 'retroarch'])

    def start_attract_mode(self):
        if self.idle() <= ATTRACT_FROM or time.monotonic() <= self.next_attract:
            return
        self.next_attract = time.monotonic() + ATTRACT_EVERY
        minutes = attract.load()[0]
        if (minutes and self.idle() > minutes * 60 and not playing() and not _settings_open()
                and _is_running(MENU_PROCESS) and attract.ready()):
            _touch(attract.FLAG)
            _stop(MENU_PROCESS)

    def power_off(self):
        """Nobody at the menu for a very long time: the cabinet turns itself off, if that is wanted."""
        if self.idle() <= POWER_OFF_FROM or time.monotonic() <= self.next_power_off:
            return
        self.next_power_off = time.monotonic() + POWER_OFF_EVERY
        minutes = saver.load()[2]
        if not minutes or self.idle() <= minutes * 60 or playing() or _settings_open():
            return
        if self.copied_updates.any() or self.online_updates.running():
            return
        if (os.path.exists(attract.FLAG) or _is_running(MENU_PROCESS)) and not _phone_page_in_use():
            print('Nobody here for %d minutes: turning off' % minutes, flush=True)
            subprocess.call(['sync'])
            subprocess.call(['sudo', 'poweroff'])
            self.last_touch = time.monotonic()

    # -- updates

    def install_copied_update(self):
        """An update in the network share goes in as soon as nobody is playing or in the settings."""
        if time.monotonic() <= self.next_copied or self.idle() <= UPDATE_IDLE:
            return
        self.next_copied = time.monotonic() + UPDATE_EVERY
        attract_mode = os.path.exists(attract.FLAG)
        if not self.copied_updates.any() or playing() or _settings_open() or os.path.exists(fresh.FLAG):
            return
        if not attract_mode and not _is_running(MENU_PROCESS):
            return
        try:
            update = self.copied_updates.look()
            if update:
                print('Update found:', update, flush=True)
                fresh.take(update)
                _stop(ATTRACT_PROCESS if attract_mode else MENU_PROCESS)
        except OSError as error:
            print('update not started:', error, flush=True)

    def fetch_online_updates(self):
        """Settings > Updates: only while nobody is there, and stopped as soon as somebody comes."""
        if time.monotonic() > self.next_online:
            self.next_online = time.monotonic() + ONLINE_EVERY
            self.online_updates.tick(self.idle(), self.busy)

    @staticmethod
    def busy():
        return playing() or _settings_open() or _phone_page_in_use()


def main():
    Helper().run()


if __name__ == '__main__':
    main()
