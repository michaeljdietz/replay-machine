#!/usr/bin/env python3
"""Makes the menu's list of games every time the cabinet starts, and the emulator settings that go with it.

cab_sync.py = only if something changed since the last time
cab_sync.py force = always

Only games whose zip is here are listed. Running it again never does any harm.
"""
import glob
import hashlib
import os
import re
import sys
import xml.etree.ElementTree as ElementTree

import controls
import files
import gamesettings
import library
import menulist
import paths

STATE = paths.MENU + '/state'
FAVORITES = paths.MENU + '/favorites.txt'
# Game names or titles, one on each line: these are not in the menu.
HIDDEN = paths.SHARE + '/cab-hide.txt'
# Experimental games that the owner found to be fine.
APPROVED = paths.SHARE + '/cab-approved.txt'
APPROVED_HEAD = '# Games moved out of Experimental. Delete a line to send a game back there.\n'

# For tests: lists every game, whether its zip is here or not.
LIST_ALL = os.environ.get('CAB_FAKE')

# If one of these changes, the menu is made again.
SOURCES = (
    paths.SETTINGS, HIDDEN, APPROVED, controls.FILE, library.FILE,
    paths.KIT + '/version', paths.KIT + '/games.json', paths.KIT + '/known.json',
    os.path.abspath(__file__), menulist.__file__, gamesettings.__file__,
)


def _state():
    """A fingerprint of everything the menu is made from."""
    digest = hashlib.md5()
    for zip_and_size in sorted(entry.name + str(entry.stat().st_size)
                               for entry in os.scandir(paths.ROMS) if entry.name.endswith('.zip')):
        digest.update(zip_and_size.encode())
    for path in SOURCES:
        digest.update(files.read_bytes(path) if os.path.exists(path) else b'-')
    for folder, _, names in sorted(os.walk(library.OWN)):
        for name in sorted(names):
            path = folder + '/' + name
            digest.update((path + str(os.stat(path).st_mtime_ns)).encode())
    # Favorites picked since then.
    with open(menulist.GAMELIST, encoding='utf-8') as file:
        favorites = ''.join(game for game in file.read().split('</game>') if '<favorite>true' in game)
    for path in sorted(re.findall(r'<path>([^<]*)</path>', favorites)):
        digest.update(path.encode())
    return digest.hexdigest()


def _is_unchanged():
    try:
        with open(STATE) as file:
            return file.read() == _state()
    except (OSError, UnicodeDecodeError):
        return False


def _read_names(path):
    """The lines of a list, without comments."""
    return {line.split('#')[0].strip() for line in files.read_text(path).split('\n')} - {''}


def _is_here(game):
    return LIST_ALL or os.path.exists('%s/%s.zip' % (paths.ROMS, game['r']))


def _games_to_show(games, choices):
    """The games the owner didn't hide, whether they are here or not."""
    hidden = {name.lower() for name in _read_names(HIDDEN)}
    games = library.tune(library.pick(games, paths.ROMS, LIST_ALL), choices)
    return [game for game in games
            if not game.get('hid') and game['r'] not in hidden and game['n'].lower() not in hidden]


def _marks_in_menu():
    """What the favorite button did since the last time.

    ({game: [is it marked, once for each place in the menu]}, set of approved games)
    """
    marks = {}
    approved = set()
    for path in glob.glob(menulist.GAMELIST):
        try:
            entries = ElementTree.parse(path).getroot().findall('game')
        except (OSError, ValueError, ElementTree.ParseError) as error:
            print('gamelist not readable:', error)
            continue
        for entry in entries:
            place = entry.findtext('path') or ''
            game = os.path.basename(place)[:-4]
            marked = entry.findtext('favorite') == 'true'
            if '-other/' in place:
                # Within Experimental the button means: this one plays fine.
                if marked:
                    approved.add(game)
            elif not ('-fav/' in place and marked):
                # A mark within Favorites may be left over: the button marks the game in its other categories too.
                marks.setdefault(game, []).append(marked)
    return marks, approved


def _update_favorites(marks):
    """A game is in many categories, and the button changes only one of them: whatever differs from before counts."""
    before = set(files.read_text(FAVORITES).split())
    favorites = set(before)
    for game, marked in marks.items():
        if game in before and not all(marked):
            favorites.discard(game)
        elif game not in before and any(marked):
            favorites.add(game)
    os.makedirs(menulist.FOLDER, exist_ok=True)
    files.write_text(FAVORITES, '\n'.join(sorted(favorites)) + '\n')
    return favorites


def _update_approved(new):
    approved = _read_names(APPROVED) | new
    files.write_text(APPROVED, APPROVED_HEAD + ''.join(game + '\n' for game in sorted(approved)))
    return approved


def main():
    start_list = library.base()
    if not LIST_ALL and 'force' not in sys.argv and _is_unchanged():
        print('Menu unchanged')
        return
    choices = library.load()
    shown = _games_to_show(start_list['games'], choices)
    marks, newly_approved = _marks_in_menu()
    favorites = _update_favorites(marks)
    approved = _update_approved(newly_approved)

    # "q" says what is wrong with a game on this screen.
    doubtful = [game for game in shown if game.get('q') and game['r'] not in approved]
    games = [game for game in shown if not (game.get('q') and game['r'] not in approved)]
    here = [game for game in games if _is_here(game)]
    experimental = [game for game in doubtful if _is_here(game)]

    menulist.make(here, experimental, favorites, choices, start_list['cats'])
    gamesettings.make(games + experimental)

    print(sum(1 for game in here + experimental if game.get('e')), 'games on the 2022 emulator')
    print(len(here), 'of', len(games), 'games found;', len(favorites), 'favorites')
    if not LIST_ALL:
        files.write_text(STATE, _state())


if __name__ == '__main__':
    main()
