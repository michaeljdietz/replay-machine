"""What attract mode shows: one clip after the other, until somebody pushes a button. Started by attract.py.

The button that plays starts the game on the screen, anything else goes back to the menu.
"""
import os
import random
import subprocess
import sys
import time

import attract
import clips
import colors
import files
import paths
import show
import simple
import ui
import volume

PLAY, MENU = 'play', 'menu'

EMULATOR_SETTINGS = '/tmp/cab-attract.cfg'
CORES = ('MAME 2003-Plus', 'FinalBurn Neo')
DECIBELS = {attract.QUIET: '-14.0', attract.FULL: '0.0'}
# Letters of a game's name that fit on a line.
NAME_LENGTH = 22

# In seconds.
STARTING = 1.5
TOO_SHORT = 2.5
LOOK_AGAIN = .25
SHORTEST_WAIT = .2
TIME_TO_STOP = 4
# So many clips in a row that ended at once mean that they don't play here.
MOST_FAILURES = 3


def _write_emulator_settings(sound):
    settings = {
        'builtin_mediaplayer_enable': 'true',
        'config_save_on_exit': 'false',
        'video_font_enable': 'false',
        'menu_enable_widgets': 'false',
        'history_list_enable': 'false',
        'savestate_auto_save': 'false',
        'vrr_runloop_enable': 'false',
        'network_cmd_enable': 'false',
        'audio_mute_enable': 'true' if sound == attract.OFF else 'false',
        'audio_volume': DECIBELS.get(sound, '-14.0'),
    }
    files.write_text(EMULATOR_SETTINGS, ''.join('%s = "%s"\n' % setting for setting in settings.items()))


def _command(picture, path, sound):
    """The emulator plays the clip itself, with the game's own settings: same place, same frame, same burn-in fix."""
    _write_emulator_settings(sound)
    rom = os.path.basename(path)[:-4]
    settings = EMULATOR_SETTINGS
    for core in CORES:
        own = '%s/%s/%s.cfg' % (paths.RETROARCH_CONFIGS, core, rom)
        if os.path.exists(own):
            settings = own + '|' + settings
            break
    return [paths.RETROARCH, '--config', paths.RETROARCH_ARCADE_SETTINGS, '--appendconfig', settings,
            clips.path(picture)]


def _stop(process):
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(TIME_TO_STOP)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


class Buttons:
    """What a push means here. 1P Start with left or right is the volume (volume.py), and doesn't end the show."""

    def __init__(self):
        self._keys = volume.Keys()
        self._keys.read(SHORTEST_WAIT)
        self._start_held = False
        self._volume_used = False

    def pressed(self, seconds):
        """PLAY, MENU, or None if nobody pushed a button in this time"""
        end = time.time() + seconds
        while True:
            left = end - time.time()
            for key, value in self._keys.read(max(0, min(SHORTEST_WAIT, left))):
                meaning = self._meaning(key, value)
                if meaning:
                    return meaning
            if left <= 0:
                return None

    def _meaning(self, key, value):
        if key == ui.START:
            return self._start_button(value)
        if value != 1:
            return None
        if self._start_held and key in (ui.LEFT, ui.RIGHT):
            self._volume_used = True
            return None
        return PLAY if key == ui.RED else MENU

    def _start_button(self, value):
        """1P Start counts when it is let go: only then it is clear that it wasn't for the volume."""
        was_held, self._start_held = self._start_held, value > 0
        if value and not was_held:
            self._volume_used = False
        return MENU if was_held and not value and not self._volume_used else None


class Show:
    """The clips, their order and how long they go on."""

    def __init__(self, rotation, games, seconds, sound, black_after):
        self.rotation = rotation
        self.games = games
        self.seconds = seconds
        self.sound = sound
        self.black_after = black_after * 60
        self.buttons = Buttons()
        self.began = time.time()
        self.order = []
        self.failures = 0

    def _next(self):
        """all games in a random order, then all of them again in another one"""
        if not self.order:
            self.order = list(self.games)
            random.shuffle(self.order)
        return self.order.pop()

    def _play_clip(self, picture, name, path):
        """What was pressed meanwhile, or None."""
        ui.say(name[:NAME_LENGTH], '{play} PLAY IT', 'teal:ANYTHING ELSE: MENU')
        process = subprocess.Popen(_command(picture, path, self.sound), stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        started = time.time()
        pressed = None
        try:
            while not pressed and process.poll() is None and time.time() - started < self.seconds + STARTING:
                pressed = self.buttons.pressed(LOOK_AGAIN)
        finally:
            _stop(process)
        failed = not pressed and time.time() - started < TOO_SHORT
        self.failures = self.failures + 1 if failed else 0
        return pressed

    def _stay_black(self):
        show.push(self.rotation, [colors.BLACK] * (show.WIDTH * show.HEIGHT))
        while not self.buttons.pressed(60):
            pass

    def run(self):
        while True:
            # Moving pictures are easy on the tube, but not all night.
            if self.black_after and time.time() - self.began > self.black_after:
                self._stay_black()
                return
            picture = self._next()
            name, path = self.games[picture]
            pressed = self._play_clip(picture, name, path)
            if self.failures >= MOST_FAILURES:
                files.write_text(attract.BROKEN_FLAG, '')
                print('attract mode: clips do not play here', file=sys.stderr)
                return
            if pressed == PLAY:
                # The favorites menu starts with it selected afterwards.
                files.write_text(simple.SELECTED_FILE, os.path.basename(path)[:-4])
                ui.say(name[:NAME_LENGTH], 'teal:LOADING')
                subprocess.call(['bash', paths.KIT + '/play.sh', path])
            if pressed:
                return


def run(rotation):
    _, seconds, which, sound, black_after = attract.load()
    games = attract.games(which) or attract.games(attract.ALL)
    if not games:
        return
    # These are games, so they are as loud as games.
    volume.set_mixer(volume.load())
    Show(rotation, games, seconds, sound, black_after).run()
