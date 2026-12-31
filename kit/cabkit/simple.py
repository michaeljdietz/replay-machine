#!/usr/bin/env python3
"""The favorites menu: only the favorites, as tiles, as a wall of logos, or one large picture at a time.

simple.py ROTATE   runs it (favorites_menu.py), 3 or 1 is the side the monitor lies on
simple.py start    decides which menu the cabinet starts with

Kept in cab-simple.txt: starts with this menu (0/1), look (TILES, CAROUSEL, WALL_OF_LOGOS), most tiles on a screen, most
logos on a screen. Updates don't change it. This file also reads the menu's game list for everybody who needs it.
"""
import os
import re
import sys
from html import unescape

import files
import paths
from canvas import Canvas, Screen  # noqa: F401  (other files still ask for simple.Canvas and simple.Screen)

FILE = paths.SHARE + '/cab-simple.txt'
# The game that was selected last, until the next restart.
SELECTED_FILE = paths.MENU_MODE + '-at'
GAME_FOLDER = paths.MENU + '/list/'
GAME_LIST = GAME_FOLDER + 'gamelist.xml'

TILES, CAROUSEL, WALL_OF_LOGOS = 0, 1, 2
# How many fit on a screen, as the settings offer them.
MOST = [4, 6, 9, 12]
LOGOS = [4, 6, 10, 18]
USUAL = (0, TILES, 9, 18)
GREATEST_HITS = 30


def load():
    """starts with the favorites menu (0/1), look, most tiles, most logos"""
    numbers = files.read_numbers(FILE, 4)
    if len(numbers) < 4:
        return USUAL
    start, look, tiles, logos = numbers
    return (int(bool(start)),
            look if look in (TILES, CAROUSEL, WALL_OF_LOGOS) else TILES,
            tiles if tiles in MOST else USUAL[2],
            logos if logos in LOGOS else USUAL[3])


def save(start, look, tiles, logos):
    try:
        files.write_numbers(FILE, start, look, tiles, logos)
    except OSError as error:
        print('simple mode not saved:', error, file=sys.stderr)


def mode(new=None):
    """Which menu runs, 'full' or 'simple', after changing it if there is a new one."""
    if new:
        files.write_text(paths.MENU_MODE, new)
    return files.read_text(paths.MENU_MODE, 'full').strip()


# ---- the menu's game list, as cab_sync.py wrote it and the menu changed it
def _entries():
    return re.findall(r'<game\b.*?</game>', files.read_text(GAME_LIST), re.S)


def _field(entry, tag):
    match = re.search('<%s>([^<]*)</%s>' % (tag, tag), entry)
    return unescape(match[1]) if match else ''


def _stem(path):
    """the name of a file, without its folder and its three letters at the end"""
    return os.path.basename(path)[:-4]


def _absolute(path):
    return path if path.startswith('/') else os.path.normpath(GAME_FOLDER + path)


def favorites():
    """[(rom, name, picture name, path)], most popular first.

    The same rule that cab_sync.py uses, so a game counts as soon as it is marked: a game is in the list once for each
    of its categories. For a new favorite one mark is enough, an old one stays only as long as no mark is taken away.
    """
    known = set(files.read_text(paths.MENU + '/favorites.txt').split())
    marks, first_entry = {}, {}
    for entry in _entries():
        path = _field(entry, 'path')
        if '-other/' in path or '-fav/' in path:
            continue
        rom = _stem(path)
        first_entry.setdefault(rom, entry)
        marks.setdefault(rom, []).append(_field(entry, 'favorite') == 'true')
    found = []
    for rom, entry in first_entry.items():
        if not (all(marks[rom]) if rom in known else any(marks[rom])):
            continue
        path = _absolute(_field(entry, 'path'))
        if os.path.exists(path):
            picture = _stem(_field(entry, 'marquee') or _field(entry, 'image')) or rom
            found.append((-float(_field(entry, 'rating') or 0), rom, _field(entry, 'name'), picture, path))
    return [game[1:] for game in sorted(found)]


def games():
    """{picture name: (name, path)} of every game in the menu"""
    found = {}
    for entry in _entries():
        path, picture = _field(entry, 'path'), _stem(_field(entry, 'marquee'))
        if picture and picture not in found and '-fav/' not in path:
            found[picture] = _field(entry, 'name'), _absolute(path)
    return {picture: game for picture, game in found.items() if os.path.exists(game[1])}


def folder(category):
    """the picture names of one category"""
    text = files.read_text(GAME_LIST)
    in_folder = r'<path>[^<]*-%s/[^<]*</path>.*?<marquee>([^<]*)</marquee>' % category
    names = {_stem(marquee) for marquee in re.findall(in_folder, text, re.S)}
    if not names and category == 'hits':
        # Taken out of the menu, but attract mode still wants the biggest ones.
        with_rating = r'<marquee>([^<]*)</marquee>(?:(?!</game>).)*?<rating>([^<]*)</rating>'
        ratings = {_stem(marquee): float(rating) for marquee, rating in re.findall(with_rating, text, re.S)}
        names = set(sorted(ratings, key=ratings.get)[-GREATEST_HITS:])
    return names


def main():
    if sys.argv[1] == 'start':
        mode('simple' if load()[0] else 'full')
        return None
    import favorites_menu  # only here: other programs use this file for the list of games alone
    return favorites_menu.main(3 if sys.argv[1] == '3' else 1)


if __name__ == '__main__':
    sys.exit(main())
