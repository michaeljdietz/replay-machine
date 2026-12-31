"""The settings on the phone page: the very same lists the cabinet shows.

They come from a program of its own (settings.py serve): one question a line, one answer a line.
"""
import json
import subprocess
import sys
import threading
import time

import files
import volume
from paths import KIT, SHM

QUIET = 120  # seconds without a question until the program is stopped
AFTER_SETTING = 6  # seconds until the menu starts again: there may be another change
# The menu reads these pages only when it starts.
MENU_PAGES = {'SOUND', 'DISPLAY', 'CONTROLS', 'GAME MENU', 'SCREENSAVER', 'PIN AND LOCKS'}


class SettingsProgram:
    """Started when somebody asks, gone after two quiet minutes. Also starts the menu again after a change."""

    def __init__(self, rotation):
        """rotation: which way the monitor lies, as the settings program wants it"""
        self._rotation = rotation
        self._program = None
        self._last_question = 0
        self._lock = threading.Lock()  # one question at a time
        self._restart_at = 0
        self._new_games = False
        self._watching = False
        self._watch_lock = threading.Lock()

    def ask(self, **question):
        with self._lock:
            self._last_question = time.monotonic()
            line = self._ask_program(question) or self._ask_program(question)
        if not line:
            return {'ok': False, 'note': 'The settings do not answer.'}
        answer = json.loads(line.decode())
        if question.get('do') == 'set' and answer['ok'] and question['page'] in MENU_PAGES:
            self.restart_menu(AFTER_SETTING)
        self._watch()
        return answer

    def _ask_program(self, question):
        """One line, or nothing. Then the program is stopped, and the next question starts a new one."""
        if self._program is None or self._program.poll() is not None:
            self._program = subprocess.Popen(
                [sys.executable or 'python3', KIT + '/settings.py', self._rotation, 'serve'],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, start_new_session=True)
        try:
            self._program.stdin.write(json.dumps(question).encode() + b'\n')
            self._program.stdin.flush()
            line = self._program.stdout.readline()
        except OSError:
            line = b''
        if not line:
            self._stop()
        return line

    def _stop(self):
        if self._program:
            self._program.kill()
            self._program.wait()
            self._program = None

    def restart_menu(self, wait, new_games=False):
        """The menu starts again a moment after the last change, but not in the middle of a game."""
        self._restart_at = time.monotonic() + wait
        self._new_games = self._new_games or new_games
        self._watch()

    def _watch(self):
        with self._watch_lock:
            if not self._watching:
                self._watching = True
                threading.Thread(target=self._keep_watch, daemon=True).start()

    def _keep_watch(self):
        """Runs as long as there is a program to stop or a menu to start again."""
        while True:
            time.sleep(1)
            if self._program and time.monotonic() - self._last_question > QUIET:
                with self._lock:
                    self._stop()
            if self._restart_at and time.monotonic() > self._restart_at and not volume.playing() and _menu_runs():
                self._restart_now()
            with self._watch_lock:
                if not self._program and not self._restart_at:
                    self._watching = False
                    return

    def _restart_now(self):
        self._restart_at = 0
        files.write_text(SHM + '/cab-again', 'games\n' if self._new_games else 'menu\n')
        self._new_games = False
        subprocess.call(['pkill', '-TERM', '-f', volume.MENU])


def _menu_runs():
    return subprocess.call(['pgrep', '-f', volume.MENU], stdout=subprocess.DEVNULL) == 0
