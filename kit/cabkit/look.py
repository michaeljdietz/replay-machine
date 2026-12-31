#!/usr/bin/env python3
"""Where the menu shows a game's details and the button hints, and how it moves through long lists.

Kept in cab-look.txt: details (0 top, 1 bottom), hints (0 top, 1 bottom), long lists (1 turn whole pages, 0 move row by
row). Updates don't change it.

look.py   puts it into the menu's theme, before the menu starts
"""
import os
import sys

import burn
import controls
import files
import lock
import paths

FILE = paths.SHARE + '/cab-look.txt'
THEME = paths.KIT + '/theme'
SIDES = ('top', 'bottom')


def load():
    """where the details are and where the hints are: 0 top, 1 bottom"""
    numbers = files.read_numbers(FILE, 2)
    if len(numbers) < 2:
        return 0, 1
    details, hints = numbers
    return int(bool(details)), int(bool(hints))


def pages():
    """1 = long lists turn whole pages, 0 = they move row by row"""
    numbers = files.read_numbers(FILE, 3)
    return int(len(numbers) < 3 or numbers[2] != 0)


def save(details, hints, turn_pages=None):
    try:
        files.write_numbers(FILE, details, hints, pages() if turn_pages is None else turn_pages)
    except OSError as error:
        print('menu look not saved:', error, file=sys.stderr)


def _write_menu_keys():
    """What 1P Start + something does, for the menu program itself."""
    jobs = controls.load()
    keys = ' '.join(str(jobs[job]) for job in ('settings', 'coin', 'setup', 'exit', 'sort', 'show'))
    files.write_text(THEME + '/keys.txt', keys + '\n')


def _write_theme():
    details, hints = load()
    name = '%s/details-%s_hints-%s' % (THEME, SIDES[details], SIDES[hints])
    with open(name + '.txt') as file:
        look = file.read()
    with open(name + '.xml', encoding='utf-8') as file:
        theme = file.read()
    if os.path.exists(THEME + '/art/own.ttf'):
        theme = theme.replace('./art/Tiny5.ttf', './art/own.ttf')
    files.write_text(THEME + '/theme.xml', theme)
    files.write_text(THEME + '/look.txt', '%s %d %d %d\n' % (look, burn.brightness(), lock.load()['fav'], pages()))


def main():
    try:
        # The menu's pictures too: an update brings the standard ones back.
        controls.pictures()
    except Exception as error:  # the menu has to start, whatever is wrong with its pictures
        print('button pictures not made:', error, file=sys.stderr)
    try:
        _write_menu_keys()
    except OSError as error:
        print('keys not set:', error, file=sys.stderr)
    try:
        _write_theme()
    except OSError as error:
        print('menu look not set:', error, file=sys.stderr)


if __name__ == '__main__':
    main()
