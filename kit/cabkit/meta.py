#!/usr/bin/env python3
"""What the games are called, who made them, when, and how they are played.

None of it comes with the program. It is fetched from the emulator project's own public lists as soon as there is a game
the cabinet doesn't know yet (at start-up, or when one is uploaded on the phone page). What belongs to that game is
stored in cab-meta.json in the share.

known.json holds the lists, made small. Each game is
[title, year, maker, [makers], genre, players, category, upright, ways, speed, buttons, control, parent].

meta.py fetch = get the lists now
"""
import gzip
import html
import http.client
import os
import re
import sys
import time
import urllib.request
import zlib

import files
import paths

INDEX = paths.KIT + '/known.json'
STORE = paths.SHARE + '/cab-meta.json'
# Its date says when the lists were last asked for.
TRIED = paths.KIT + '/known.tried'
RETRY_AFTER = 600
FEWEST_GAMES = 1000

URL = os.environ.get(
    'CAB_METAURL', 'https://raw.githubusercontent.com/libretro/mame2003-plus-libretro/master/metadata/')
# Some installations have the lists already.
INSTALLED = '/opt/retropie/libretrocores/lr-mame2003-plus/metadata/'

GZIP_MAGIC = b'\x1f\x8b'

# Genre in the emulator's lists -> category of the menu. "Fighter / 2D" counts before "Fighter".
GENRE_CATEGORIES = {
    'Arcade': 'skill',
    'Ball & Paddle': 'skill',
    'Casino': 'skill',
    'Climbing': 'ladder',
    'Driving': 'race',
    'Electromechanical': 'skill',
    'Fighter': 'brawl',
    'Maze': 'maze',
    'Medal Game': 'skill',
    'Misc.': 'skill',
    'MultiGame': 'ladder',
    'Multiplay': 'skill',
    'Music Game': 'skill',
    'Platform': 'ladder',
    'Puzzle': 'skill',
    'Quiz': 'skill',
    'Shooter': 'vshoot',
    'Slot Machine': 'skill',
    'Sports': 'game',
    'System': 'skill',
    'Tabletop': 'skill',
    'Utilities': 'skill',
    'Whac-A-Mole': 'skill',
    'Fighter / 2D': 'hack',
    'Fighter / Field': 'skill',
    'Fighter / Misc.': 'hack',
    'Fighter / Multiplay': 'main',
    'Fighter / Versus': 'main',
    'Fighter / Versus Co-op': 'main',
    'Fighter / Vertical': 'hack',
    'Maze / Blocks': 'skill',
    'Maze / Cross': 'skill',
    'Maze / Escape': 'skill',
    'Maze / Fighter': 'skill',
    'Maze / Integrate': 'skill',
    'Maze / Surround': 'skill',
    'Platform / Fighter': 'brawl',
    'Platform / Fighter Scrolling': 'hack',
    'Platform / Run, Jump & Scrolling': 'run',
    'Platform / Shooter Scrolling': 'side',
    'Shooter / 1st Person': 'side',
    'Shooter / 3rd Person': 'side',
    'Shooter / Command': 'fixed',
    'Shooter / Driving (chase view)': 'rail',
    'Shooter / Driving 1st Person': 'rail',
    'Shooter / Driving Diagonal': 'rail',
    'Shooter / Driving Horizontal': 'sshoot',
    'Shooter / Field': 'omni',
    'Shooter / Flying': 'sshoot',
    'Shooter / Flying (chase view)': 'rail',
    'Shooter / Flying 1st Person': 'rail',
    'Shooter / Flying Diagonal': 'rail',
    'Shooter / Flying Horizontal': 'sshoot',
    'Shooter / Gallery': 'fixed',
    'Shooter / Misc.': 'omni',
    'Shooter / Misc. Horizontal': 'sshoot',
    'Shooter / Motorbike': 'race',
    'Shooter / Versus': 'sshoot',
    'Shooter / Walking': 'side',
    'Sports / Boxing': 'main',
    'Sports / Horse Racing': 'race',
    'Sports / Swimming': 'skill',
    'Sports / Wrestling': 'main',
}

# Name in the menu, and how to find it in a credit.
MAKERS = (
    ('Data East', 'data east'),
    ('Konami', 'konami'),
    ('Taito', 'taito'),
    ('Sega', 'sega'),
    ('Namco', 'namco'),
    ('Capcom', 'capcom'),
    ('SNK', 'snk|nazca|saurus|yumekobo'),
    ('Irem', 'irem|tamtex'),
    ('Midway', 'midway'),
    ('Nintendo', 'nintendo'),
    ('Jaleco', 'jaleco'),
    ('Universal', 'universal'),
    ('Atari', r'\batari'),
    ('Stern', 'stern'),
    ('Toaplan', 'toaplan'),
    ('Williams', 'williams'),
    ('Nichibutsu', 'nichibutsu'),
    ('UPL', r'\bupl'),
    ('Psikyo', 'psikyo'),
    ('Video System', 'video system|v-system'),
    ('Tecmo', 'tecmo|tehkan'),
    ('Technos', r'technos\b'),
    ('Seibu Kaihatsu', 'seibu'),
    ('Alpha Denshi', r'alpha denshi|\badk\b'),
    ('Centuri', r'centuri\b'),
    ('Orca', 'orca'),
    ('Romstar', 'romstar'),
    ('Kaneko', 'kaneko'),
    ('Fabtek', 'fabtek'),
    ('Visco', 'visco'),
    ('Cinematronics', 'cinematronics|leland'),
    ('Exidy', 'exidy'),
    ('NMK', r'\bnmk'),
    ('Banpresto', 'banpresto'),
    ('Cave', r'\bcave'),
    ('Atlus', 'atlus'),
    ('Raizing', 'raizing|eighting'),
    ('Sunsoft', 'sunsoft|sun electronics'),
    ('Coreland', 'coreland'),
    ('Gremlin', 'gremlin'),
    ('Rock-Ola', 'rock-ola'),
    ('Mitchell', 'mitchell'),
    ('Seta', r'\bseta'),
    ('Century', 'century elec'),
    ('Game Plan', 'game ?plan'),
)


def _makers(credit):
    """The companies in a credit such as "Alpha (Beta license)", by the names the menu uses."""
    found = [name for name, pattern in MAKERS if re.search(pattern, credit.lower())]
    if found:
        return found
    first = re.split(r'\s*[/+(]', credit.strip('['))[0]
    return [re.sub(r'[\[\]?]', '', first).strip()[:24] or credit[:24]]


def _download(name):
    """One of the lists as text."""
    if os.path.exists(INSTALLED + name):
        with open(INSTALLED + name, encoding='utf-8', errors='replace') as file:
            return file.read()
    request = urllib.request.Request(URL + name, headers={'User-Agent': 'ReplayMachine', 'Accept-Encoding': 'gzip'})
    with urllib.request.urlopen(request, timeout=20) as reply:
        data = reply.read()
    if data[:2] == GZIP_MAGIC:
        data = gzip.decompress(data)
    return data.decode('utf-8', 'replace')


def _read_genres(catver):
    """{game: genre} from the [Category] part of catver.ini"""
    genres = {}
    section = ''
    for line in catver.split('\n'):
        if line.startswith('['):
            section = line.strip().lower()
        elif '=' in line and 'category' in section:
            game, genre = line.split('=', 1)
            genres[game.strip()] = re.sub(r'\s*\*.*', '', genre.strip())
    return genres


def _element(tag, xml):
    """The text of <tag>, or nothing."""
    match = re.search('<%s>([^<]*)</%s>' % (tag, tag), xml)
    return html.unescape(match[1]) if match else ''


def _attribute(tag, name, xml):
    """An attribute of <tag ...>, or nothing."""
    match = re.search('<%s [^>]*?%s="([^"]*)"' % (tag, name), xml)
    return match[1] if match else ''


def _ways(control):
    """How many directions the joystick has."""
    if '4way' in control:
        return 4
    return 2 if '2way' in control else 8


def _entry(game, attributes, xml, genres):
    """One game of the index (see the top of this file), or None if it can't be played."""
    if ('runnable="no"' in attributes or not _attribute('video', 'width', xml)
            or _attribute('driver', 'status', xml) == 'preliminary'):
        return None
    title = re.sub(r'\s*\(.*', '', _element('description', xml))
    title = re.sub(r'^(.*), The$', r'The \1', title).strip()
    credit = re.sub(r'\s*\(.*', '', _element('manufacturer', xml)).strip()
    year = _element('year', xml)
    clone_of = re.search(r'cloneof="([^"]+)"', attributes)
    parent = clone_of[1] if clone_of else ''
    genre = genres.get(game) or genres.get(parent) or ''
    category = GENRE_CATEGORIES.get(genre) or GENRE_CATEGORIES.get(genre.split(' / ')[0], 'skill')
    control = _attribute('input', 'control', xml)
    return [
        title[:48],
        int(year) if year.isdigit() else 0,
        credit[:24],
        _makers(credit),
        genre,
        int(_attribute('input', 'players', xml) or 1),
        category,
        int(_attribute('video', 'orientation', xml) == 'vertical'),
        _ways(control),
        round(float(_attribute('video', 'refresh', xml) or 60), 2),
        int(_attribute('input', 'buttons', xml) or 0),
        control,
        parent,
    ]


def build(catver, xml):
    """The index {game: entry} from the emulator project's two lists."""
    genres = _read_genres(catver)
    index = {}
    for match in re.finditer(r'<game name="([^"]+)"([^>]*)>(.*?)</game>', xml, re.S):
        entry = _entry(match[1], match[2], match[3], genres)
        if entry:
            index[match[1]] = entry
    return index


def _write(path, data):
    files.write_json(path, data, separators=(',', ':'), ensure_ascii=False)


def fetch():
    """Gets the lists and makes the index. True = it is here now"""
    try:
        index = build(_download('catver.ini'), _download('mame2003-plus.xml'))
        if len(index) < FEWEST_GAMES:
            raise ValueError('only %d games in it' % len(index))
        _write(INDEX, index)
    except (OSError, ValueError, EOFError, zlib.error, http.client.HTTPException) as error:
        print('meta: lists not fetched:', repr(error)[:150], file=sys.stderr)
        return False
    print('meta: %d games known' % len(index), file=sys.stderr)
    return True


def _tried_lately():
    try:
        return 0 <= time.time() - os.path.getmtime(TRIED) < RETRY_AFTER
    except OSError:
        return False


def _remember_try():
    try:
        with open(TRIED, 'w'):
            pass
    except OSError as error:
        print('meta: try not remembered:', error, file=sys.stderr)


def need(names):
    """What is known about the games of this cabinet, {game: entry}, with these games added.

    The lists are only fetched if one of the games is new and there is no index yet, and after a failure not again
    for ten minutes: without the internet every start would wait for them.
    """
    stored = files.read_json(STORE, {})
    new = [name for name in names if name not in stored]
    if not new:
        return stored
    if not os.path.exists(INDEX):
        if _tried_lately():
            return stored
        _remember_try()
        if not fetch():
            return stored
    index = files.read_json(INDEX, {})
    found = {name: index[name] for name in new if name in index}
    if found:
        stored.update(found)
        _write(STORE, stored)
    return stored


def main():
    if sys.argv[1:] == ['fetch']:
        sys.exit(not fetch())


if __name__ == '__main__':
    main()
