"""Files from the phone: games, pictures, music and updates.

Nothing in them is trusted. The name is made clean, the size is limited, and a file only gets its place when all of it
has arrived and it is what it should be.
"""
import collections
import os
import re
import shutil
import sys
import zipfile

import library
import library_changes
from paths import ROMS, SHARE
from png import SIGNATURE as PNG_SIGNATURE
from web_common import log
from web_library import PICTURE_NAME

SCREENSHOTS = os.environ.get('CAB_SHOTS', SHARE + '/burn-in')

Kind = collections.namedtuple('Kind', 'folder endings most_megabytes')
KINDS = {
    'music': Kind(library.OWN + '/music', ('.mp3', '.m4a', '.ogg', '.wav'), 30),
    'games': Kind(ROMS, ('.zip',), 700),
    'pictures': Kind(SCREENSHOTS, ('.png',), 12),
    'update': Kind(SHARE, ('.zip',), 200),
}
LONGEST_NAME = 100
KEEP_FREE = 1 << 30  # bytes on the card
PIECE = 1 << 18
MENU_WAIT = 8  # seconds until the menu starts again: there may be another game


class Refused(Exception):
    """The message is what the phone gets to read."""


def screenshots():
    """The names of the pictures for the burn-in repair, the newest first."""
    try:
        names = [name for name in os.listdir(SCREENSHOTS) if name.lower().endswith('.png')]
        return sorted(names, key=lambda name: -os.path.getmtime(SCREENSHOTS + '/' + name))
    except OSError:
        return []


def receive(kind_name, name, size, read, catalog):
    """Takes one file. read(n) = the next bytes of it, at most n. Returns the answer for the phone."""
    kind = KINDS[kind_name]
    name = _clean_name(kind_name, name)
    if size > kind.most_megabytes << 20:
        raise Refused('Too big: %d MB at most.' % kind.most_megabytes)
    os.makedirs(kind.folder, exist_ok=True)
    if shutil.disk_usage(kind.folder).free < size + KEEP_FREE:
        raise Refused('The card is nearly full.')
    part = '%s/.phone-%s.part' % (kind.folder, os.urandom(4).hex())
    try:
        _save(part, size, read)
        if kind_name == 'pictures':
            _check_picture(part)
        elif kind_name == 'music':
            _check_sound(part)
            catalog.remove_music(name.rsplit('.', 1)[0])
        else:
            contents = _check_zip(part)
            if kind_name == 'update':
                name = _update_name(part, contents)
        os.chmod(part, 0o644)
        os.replace(part, kind.folder + '/' + name)
        if kind_name == 'games':
            return _new_game(name[:-len('.zip')], catalog)
    except OSError as error:
        log('not saved:', error)
        raise Refused('It could not be saved.') from error
    finally:
        if os.path.exists(part):
            os.remove(part)
    return {'ok': True, 'note': {
        'music': 'Saved',
        'update': 'The cab puts it in by itself when nobody is playing.',
        'pictures': 'Settings > Display > Screen burn shows it.'}[kind_name]}


def _clean_name(kind_name, name):
    """The file name without any folder and without strange characters."""
    endings = KINDS[kind_name].endings
    name = os.path.basename(name.replace('\\', '/'))
    name = re.sub(r'[^\w .()-]', '', name).strip(' .')
    if kind_name == 'games':
        name = name.lower().replace(' ', '')
    if kind_name == 'music':
        name = name.lower()
        if not PICTURE_NAME.match(name.rsplit('.', 1)[0]):
            raise Refused('What?')
    if not name.lower().endswith(endings) or len(name) > LONGEST_NAME or name.startswith('.'):
        raise Refused('Only %s files go here.' % ', '.join(endings))
    return name


def _save(path, size, read):
    with open(path, 'wb') as file:
        left = size
        while left:
            data = read(min(left, PIECE))
            if not data:
                raise Refused('It stopped halfway. Try again.')
            file.write(data)
            left -= len(data)
        file.flush()
        os.fsync(file.fileno())


def _start_of(path, count):
    with open(path, 'rb') as file:
        return file.read(count)


def _check_picture(path):
    if _start_of(path, len(PNG_SIGNATURE)) != PNG_SIGNATURE:
        raise Refused('This is not a PNG picture.')


def _check_sound(path):
    start = _start_of(path, 12)
    is_bare_mp3 = len(start) > 1 and start[0] == 0xff and start[1] >> 5 == 7
    if not (start[:3] == b'ID3' or is_bare_mp3 or start[4:8] == b'ftyp' or start[:4] in (b'OggS', b'RIFF')):
        raise Refused('This is not a sound file the cab can play.')


def _check_zip(path):
    """Returns the names of the files in it."""
    try:
        with zipfile.ZipFile(path) as archive:
            damaged = archive.testzip()
            names = archive.namelist()
    except Exception as error:  # zipfile raises many kinds, and every one means the same here
        print('Phone page: damaged zip:', repr(error), file=sys.stderr)
        raise Refused('This zip is damaged.') from error
    if damaged:
        raise Refused('This zip is damaged.')
    return names


def _update_name(path, contents):
    """Each version has its own file name, so several can come one after the other."""
    version_file = next((name for name in contents if name.endswith('cab-update/version') or name == 'version'), None)
    if version_file is None:
        raise Refused('This is not an update for the cab.')
    with zipfile.ZipFile(path) as archive:
        words = archive.read(version_file).decode('ascii', 'ignore').split()
    if len(words) > 2 and re.match(r'^\d+\.\d+\.\d+$', words[2]):
        return 'cab-update-%s.zip' % words[2]
    return 'cab-update.zip'


def _new_game(rom, catalog):
    """A game that isn't on the cabinet's list, but that the emulator knows, goes into the menu by itself.

    Not if it is part of a game that is there.
    """
    catalog.games_changed(MENU_WAIT)
    games = library.base()['games']
    for game in games:
        if rom in (game['r'], game.get('f'), game.get('z')):
            return {'note': game['n'], 'ok': True}
    unlisted = library.unlisted_games()
    parents = unlisted.pop('', {})
    facts = unlisted.get(rom)
    if not facts:
        return {'note': 'Kept, but the emulator does not know a game with this file name.', 'ok': True}
    import meta  # hardly ever needed, and the settings program loads this file too: it has to start fast
    meta.need([rom])  # what is known about it stays with the cabinet
    for game in games:
        if _is_related(rom, facts[library.KNOWN_PARENT], game, parents):
            note = 'Kept. It belongs to %s: files it needs, or another version of it.' % game['n']
            return {'note': note, 'ok': True}
    with catalog.lock:
        library_changes.change_game(rom, {'show': 1})
    return {'note': facts[library.KNOWN_TITLE] + ', new in the menu', 'x': rom, 'ok': True}


def _is_related(rom, parent, game, parents):
    """Is it the parent of one of the game's versions, a clone of one, or a clone of the same parent?"""
    for version in (game['r'], game.get('f'), game.get('z')):
        if version and (parents.get(version) == rom or parent in (version, parents.get(version, '-'))):
            return True
    return False
