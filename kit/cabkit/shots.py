"""Pictures of games from the internet, for the burn-in setup.

They come from the server RetroArch gets its thumbnails from. It has two for each game, the title screen and one while
playing, at the game's own size. The lists of names are kept for 30 days, pictures go to the network folder burn-in.
"""
import http.client
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import zlib

import files
import png
from paths import BURN_PICTURES, PICTURE_LISTS

HOST = os.environ.get('CAB_SHOTHOST', 'https://thumbnails.libretro.com')
TIMEOUT = 25
MOST_BYTES = 8 << 20
LIST_SECONDS = 30 * 86400
LONGEST_NAME = 40

# what people read, and the folder on the server
SYSTEMS = [
    ('ARCADE: MAME', 'MAME'),
    ('ARCADE: FBNEO', 'FBNeo - Arcade Games'),
    ('NEO GEO', 'SNK - Neo Geo'),
    ('ATOMISWAVE', 'Atomiswave'),
    ('NAOMI', 'Sega - Naomi'),
    ('ATARI 2600', 'Atari - 2600'),
    ('ATARI 7800', 'Atari - 7800'),
    ('COLECOVISION', 'Coleco - ColecoVision'),
    ('INTELLIVISION', 'Mattel - Intellivision'),
    ('VECTREX', 'GCE - Vectrex'),
    ('COMMODORE 64', 'Commodore - 64'),
    ('NES', 'Nintendo - Nintendo Entertainment System'),
    ('SUPER NES', 'Nintendo - Super Nintendo Entertainment System'),
    ('MASTER SYSTEM', 'Sega - Master System - Mark III'),
    ('GENESIS', 'Sega - Mega Drive - Genesis'),
    ('TURBOGRAFX 16', 'NEC - PC Engine - TurboGrafx 16'),
]
KINDS = (('TITLE', 'Named_Titles'), ('GAME', 'Named_Snaps'))

UNUSUAL = re.compile(r'bootleg|hack|prototype|beta|pirate|homebrew|aftermarket')
FOREIGN = re.compile(r'japan|korea|asia|china|taiwan|brazil|spain|italy|france|germany')
AMERICAN = re.compile(r'\bus\b|usa|midway|world|atari')


class Offline(Exception):
    """The server doesn't answer, or not with what was asked for."""


def get(path):
    """What the server has at this path."""
    request = urllib.request.Request(HOST + '/' + urllib.parse.quote(path), headers={'User-Agent': 'arcade-cab'})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as reply:
            return reply.read(MOST_BYTES)
    except (OSError, http.client.HTTPException, ValueError) as error:
        print('screenshots:', path, error, file=sys.stderr)
        raise Offline(str(error)) from error


def _kept_names(path):
    """The names in a list on this cabinet, None if it is missing or damaged."""
    try:
        return zlib.decompress(files.read_bytes(path)).decode().split('\n')
    except (OSError, zlib.error, ValueError):
        return None


def _is_recent(path):
    try:
        return time.time() - os.path.getmtime(path) < LIST_SECONDS
    except OSError:
        return False


def _names(system, folder):
    """The names of all pictures in a folder of the server."""
    path = '%s/%s-%s.z' % (PICTURE_LISTS, re.sub(r'\W+', '', system), folder)
    kept = _kept_names(path)
    if kept is not None and _is_recent(path):
        return kept
    try:
        page = get('%s/%s/' % (system, folder)).decode('utf-8', 'replace')
    except Offline:
        if kept is None:
            raise
        return kept                                     # an old list is better than none
    names = [urllib.parse.unquote(link)[:-len('.png')] for link in re.findall(r'href="([^"/]+\.png)"', page)]
    if names:
        try:
            os.makedirs(PICTURE_LISTS, exist_ok=True)
            files.write_bytes(path, zlib.compress('\n'.join(names).encode()))
        except OSError as error:
            print('screenshots: list not kept:', error, file=sys.stderr)
    return names


def _simplified(text):
    return re.sub(r'[^a-z0-9]', '', text.lower())


def _rank(version):
    """Sorts the versions of a game, the words in brackets behind its name: the most usual one first."""
    version = version.lower()
    oddness = 4 * bool(UNUSUAL.search(version)) + 2 * bool(FOREIGN.search(version)) - bool(AMERICAN.search(version))
    return oddness, len(version), version


def find(system, words, most=12):
    """[(name, kind, path)], the likeliest game first, and of its many versions only the most usual one"""
    wanted = [_simplified(word) for word in words.split() if _simplified(word)]
    if not wanted:
        return []
    best = {}                                           # (simplified name, kind): (rank, name, path)
    for kind, folder in KINDS:
        for full_name in _names(system, folder):
            name = re.split(r'\s*[\(\[]', full_name)[0]
            game = _simplified(name)
            if not all(word in game for word in wanted):
                continue
            rank = _rank(full_name[len(name):])
            if (game, kind) not in best or rank < best[game, kind][0]:
                best[game, kind] = rank, name, '%s/%s/%s.png' % (system, folder, full_name)
    whole = ''.join(wanted)
    games = sorted({game for game, _ in best},
                   key=lambda game: (game != whole, not game.startswith(whole), len(game), game))
    return [(best[game, kind][1], kind, best[game, kind][2])
            for game in games[:most] for kind, _ in KINDS if (game, kind) in best]


def fetch(name, kind, path):
    """Gets one picture into the folder burn-in, unless it is there already. Its file"""
    file = '%s/%s %s.png' % (BURN_PICTURES, re.sub(r'[^\w .-]', '', name).strip()[:LONGEST_NAME] or 'GAME', kind)
    if not os.path.exists(file):
        data = get(path)
        if not data.startswith(png.SIGNATURE):
            raise Offline('not a picture')
        os.makedirs(BURN_PICTURES, exist_ok=True)
        files.write_bytes(file, data)
    return file
