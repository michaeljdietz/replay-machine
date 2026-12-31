#!/usr/bin/env python3
"""Attract mode: when nobody touches the cabinet it shows clips of its games.

attract.py ROTATE   runs it (attract_show.py), 3 or 1 is the side the monitor lies on

Kept in cab-attract.txt: starts after (minutes, 0 = off), seconds for each game, which games (ALL, HITS, FAVORITES,
OWN_LIST), sound (0 off, 1 quiet, 2 full), minutes until the screen goes black (0 = never). Updates don't change it.
"""
import os
import signal
import sys

import clips
import files
import paths
import saver
import simple
from console import Console

FILE = paths.SHARE + '/cab-attract.txt'
LIST_FILE = paths.SHARE + '/cab-attract-list.txt'
FLAG = paths.ATTRACT_FLAG
# There when the clips don't play on this cabinet: no more tries until the next restart.
BROKEN_FLAG = FLAG + '-broken'

# What the settings offer, in minutes and in seconds.
START, SECS = [1, 2, 3, 5, 10, 20, 0], [10, 15, 20, 30]
ALL, HITS, FAVORITES, OWN_LIST = range(4)
OFF, QUIET, FULL = range(3)


def load():
    """[starts after, seconds for each game, which games, sound, black after]"""
    numbers = files.read_numbers(FILE, 5)
    if len(numbers) < 5:
        return [0, 20, HITS, QUIET, 30]
    start, seconds, which, sound, _ = numbers
    start = start if start in START else 0
    black = saver.menu()
    return [start,
            seconds if seconds in SECS else 20,
            which if which in (ALL, HITS, FAVORITES, OWN_LIST) else HITS,
            sound if sound in (OFF, QUIET, FULL) else QUIET,
            max(1, black - start) if black else 0]


def save(settings):
    try:
        files.write_numbers(FILE, *settings)
    except OSError as error:
        print('attract mode not saved:', error, file=sys.stderr)


def mine():
    """the picture names of the games on the owner's list"""
    return set(files.read_text(LIST_FILE).split())


def keep(names):
    try:
        files.write_text(LIST_FILE, '\n'.join(sorted(names)) + '\n')
    except OSError as error:
        print('attract list not saved:', error, file=sys.stderr)


def games(which=None):
    """{picture name: (name, path)} of the games to show that have a clip"""
    which = load()[2] if which is None else which
    found = simple.games()
    if which != ALL:
        if which == HITS:
            wanted = simple.folder('hits')
        elif which == FAVORITES:
            wanted = {picture for _, _, picture, _ in simple.favorites()}
        else:
            wanted = mine()
        found = {picture: game for picture, game in found.items() if picture in wanted}
    return {picture: game for picture, game in found.items() if os.path.exists(clips.path(picture))}


def ready():
    """Is it turned on, does it work here, and is there something to show?"""
    return load()[0] and not os.path.exists(BROKEN_FLAG) and bool(games() or games(ALL))


def main():
    import attract_show  # volume.py needs this module, and attract_show needs volume.py
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    console = Console()
    console.quiet()
    try:
        attract_show.run(1 if sys.argv[1:] == ['1'] else 3)
    finally:
        console.close()


if __name__ == '__main__':
    main()
