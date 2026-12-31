#!/usr/bin/env python3
"""The settings screen: settings.py ROTATE, or settings.py ROTATE serve for the phone page (settings_phone.py)

Every page has its own module, settings_*.py, with a function that returns its lines, see ui.Row.
"""
import os
import shutil
import subprocess
import sys
import termios
import time
import traceback
import tty
from contextlib import contextmanager

import files
import lock
import paths
import settings_attract
import settings_controls
import settings_display
import settings_lock
import settings_menu
import settings_network
import settings_phone
import settings_sound
import settings_updates
import ui
import volume

PAGES = [
    ('SOUND', settings_sound.rows),
    ('DISPLAY', settings_display.rows),
    ('CONTROLS', settings_controls.rows),
    ('NETWORK', settings_network.rows),
    ('GAME MENU', settings_menu.rows),
    ('ATTRACT MODE', settings_attract.attract_rows),
    ('SCREENSAVER', settings_attract.screensaver_rows),
    ('UPDATES', settings_updates.rows),
    ('PIN AND LOCKS', settings_lock.rows),
]
RESTART, TURN_OFF, LEAVE = 'RESTART', 'TURN OFF', 'BACK TO GAMES'


def version():
    """The file holds build number, time and version. People see the version."""
    words = files.read_text(paths.KIT + '/version').split()
    if len(words) > 2:
        return words[2]
    return words[0] if words else '?'


class FrontPage(ui.Screen):
    """The list of pages."""
    repeats = (ui.UP, ui.DOWN)

    def __init__(self, keys):
        super().__init__(keys)
        self.at = 0
        self.lines = PAGES + [(RESTART, None), (TURN_OFF, None), (LEAVE, None)]
        self.about = 'VERSION %s   %s GB FREE' % (version(), round(shutil.disk_usage('/').free / 1e9))

    def draw(self):
        items = [('play', 'OPEN' if self.lines[self.at][1] else 'CHOOSE'), ('back', 'BACK'), (None, self.about)]
        picture = ui.frame('SETTINGS', 3, items, None)
        for number, (name, _) in enumerate(self.lines):
            y = 69 + number * 18
            if number == self.at:
                ui.box(picture, y - 3, y + 15)
            ui.text(picture, name, 14, y - 1, 2, ui.COLORS['yellow' if number == self.at else 'white'])
        ui.draw(picture)

    def handle(self, key):
        name, rows = self.lines[self.at]
        if key in (ui.UP, ui.DOWN):
            self.at = (self.at + (1 if key == ui.DOWN else -1)) % len(self.lines)
        elif key == ui.YELLOW:
            self.close()
        elif key in (ui.RED, ui.START):
            if name == LEAVE:
                self.close()
            elif rows:
                if ui.page(self.keys, name, rows):
                    self.close()        # nobody is there
            elif ui.choose(self.keys, name + ' THE CAB?', ['YES', 'NO']) == 0:
                switch_off(restart=name == RESTART)
                self.close()
            self.resume()


def switch_off(restart):
    os.sync()
    if restart:
        ui.say('RESTARTING')
    else:
        ui.say('GOODBYE', 'WAIT 15 SECONDS', 'THEN SWITCH OFF')
    subprocess.call(['sudo', 'reboot' if restart else 'poweroff'])
    time.sleep(60)


def show_settings():
    keys = volume.Keys(0)
    front = FrontPage(keys)
    asks_pin = lock.load()['settings']
    if not asks_pin:
        front.update()
    end = time.time() + .6
    while time.time() < end:            # the push that opened this screen
        keys.read(.1)
    if asks_pin:
        if not ui.gate(keys):
            return
        front.touched = time.time()
    front.run()


@contextmanager
def quiet_console():
    """The buttons also type letters. They must not show, and the menu must not get them afterwards."""
    try:
        console = sys.stdin.fileno()
        before = termios.tcgetattr(console)
        tty.setcbreak(console)
    except (OSError, ValueError, termios.error):
        yield                           # not started from a console
        return
    try:
        yield
    finally:
        termios.tcflush(console, termios.TCIFLUSH)
        termios.tcsetattr(console, termios.TCSANOW, before)


def main():
    if sys.argv[2:3] == ['serve']:
        settings_phone.serve(PAGES, version())
        return
    with quiet_console():
        try:
            show_settings()
        except Exception as error:      # say it on the screen instead of just going back to the games
            traceback.print_exc()
            ui.say('SETTINGS PROBLEM', type(error).__name__.upper()[:28], str(error).upper()[:28],
                   'teal:THE REST IS IN CAB-LOG.TXT')
            time.sleep(8)


if __name__ == '__main__':
    main()
