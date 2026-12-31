#!/usr/bin/env python3
"""What happens when nobody touches the cabinet: the screen goes black, a game closes, the cabinet turns itself off.

Kept in cab-saver.txt, in minutes since the last touch, 0 = never. Updates don't change it.

saver.py   puts the time until black into the menu's own settings file
"""
import re

import files
import paths

FILE = paths.SHARE + '/cab-saver.txt'
ATTRACT_FILE = paths.SHARE + '/cab-attract.txt'

# What the settings offer, in minutes.
MENU = [1, 3, 5, 10, 20, 30, 60, 120, 0]
GAME = [5, 10, 20, 30, 60, 120, 0]
OFF = [15, 30, 60, 120, 240, 480, 0]


def _attract_mode():
    """When attract mode starts, 0 = never, and how long it lasted when it still had a time of its own."""
    numbers = files.read_numbers(ATTRACT_FILE)
    if not numbers:
        return 0, 30
    return numbers[0], numbers[4] if len(numbers) > 4 else 30


def _allowed(numbers, position, choices, usual):
    return numbers[position] if len(numbers) > position and numbers[position] in choices else usual


def load():
    """minutes until: black in the menu, a game closes, power off"""
    numbers = files.read_numbers(FILE)
    black = _allowed(numbers, 0, MENU, 3)
    if len(numbers) < 3:
        # A file from before attract mode was part of the time until black.
        start, length = _attract_mode()
        if start:
            black = next((minutes for minutes in MENU if minutes >= start + length), 120) if length else 0
    return black, _allowed(numbers, 1, GAME, 20), _allowed(numbers, 2, OFF, 0)


def menu():
    """Minutes until the menu goes black. Not before attract mode has had its turn."""
    black, attract = load()[0], _attract_mode()[0]
    return max(black, attract + 1) if black and attract else black


def word(minutes):
    if not minutes:
        return 'NEVER'
    return '%d MIN' % minutes if minutes < 60 else '%d HR' % (minutes // 60)


def put():
    """tells the menu program"""
    entry = '<int name="ScreenSaverTime" value="%d" />' % (menu() * 60000)
    try:
        with open(paths.EMULATIONSTATION_SETTINGS) as file:
            old = file.read()
        new = re.sub(r'<int name="ScreenSaverTime"[^>]*/>', entry, old)
        if entry not in new:
            new = new.rstrip('\n') + '\n' + entry + '\n'
        if new != old:
            files.write_text(paths.EMULATIONSTATION_SETTINGS, new)
    except OSError as error:
        print('screen saver not set:', error)


def save(black, game, off=None):
    try:
        files.write_numbers(FILE, black, game, load()[2] if off is None else off)
    except OSError as error:
        print('screen saver not saved:', error)
    put()


if __name__ == '__main__':
    put()
