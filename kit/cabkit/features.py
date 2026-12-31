"""What can be set for one game, and its other versions.

For MAME 2003-Plus switches.zip has every game's list, read out of the emulator itself: what the little switches did on
the board (lives, difficulty, speed ...). Every other RetroArch emulator is asked with bin/coreopts what it can set for
the game.
"""
import html
import json
import os
import re
import shlex
import shutil
import subprocess
import zipfile
from collections import namedtuple

import emulators
import paths

SWITCHES = paths.KIT + '/switches.zip'
# CAB_ASK: words to put in front, such as an emulator of the Pi's processor on another computer.
ASK_EMULATOR = shlex.split(os.environ.get('CAB_ASK', '')) + [paths.KIT + '/bin/coreopts']
ASK_SECONDS = 45

# Options that games.json decides for a game ("opt"), so nobody gets asked.
FIXED_OPTIONS = ('nesvert_view_flip',)

# An emulator's options that are not switches of the board get places from here on.
FIRST_PLACE_OF_OPTIONS = 1000

# place: number of the input, option: the emulator's name for it (None = a switch of the board),
# choices: [[value, words]], standard: one of these values.
Feature = namedtuple('Feature', 'place name cheat standard choices option')
Feature.__new__.__defaults__ = (None,)

# inputs: everything on the board as [kind, mask, value, key ...], versions: names of its other versions,
# fingerprints: the files it needs, core: RetroArch's name of the emulator (None = MAME 2003-Plus).
GameFeatures = namedtuple('GameFeatures', 'title features inputs versions fingerprints core')

# How the game plays comes first, then what makes it easier, then coins and the cabinet, then the emulator's own.
CABINET = re.compile(
    r'coin|credit|free ?play|price|cabinet|flip|monitor|video|service|test|freeze|chute|upright|controls?$|comm|\$|'
    r'demo ?sound|stop mode|language|country|territory|region|debug', re.I)
PLAYING, EASIER, MACHINE, EMULATOR = range(4)


def of_board(game):
    """The switches of a game for MAME 2003-Plus, or None if it isn't on the list."""
    try:
        with zipfile.ZipFile(SWITCHES) as archive:
            names = set(archive.namelist())
            name = game
            if game + '@22' in names and emulators.runs_on_2022(game):
                name = game + '@22'
            if name not in names:
                return None
            data = json.loads(archive.read(name).decode())
    except (OSError, ValueError, zipfile.BadZipFile):
        return None
    switches = [Feature(*switch) for switch in data['s']]
    return GameFeatures(data['d'], switches, data['e'], data.get('v') or [], data['c'], None)


def _ask(path, core_file):
    """What the emulator says about a game, or None."""
    saves = paths.SHM + '/cab-opts'
    os.makedirs(saves, exist_ok=True)
    try:
        answer = subprocess.run(
            ASK_EMULATOR + [core_file, path, paths.BIOS], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=ASK_SECONDS, env=dict(os.environ, OPT_SAVES=saves))
        return json.loads(answer.stdout.decode('utf-8', 'replace'))
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    finally:
        shutil.rmtree(saves, ignore_errors=True)


def of_emulator(path, core_file, saved_options):
    """The same as of_board for any other emulator, or None if it doesn't answer.

    saved_options: what the owner saved, {version: {"std": {option: standard}}}. The emulator may have written the
    owner's choice into its file, so what was the standard back then counts, not what is set now.
    """
    answer = _ask(path, core_file)
    if answer is None:
        return None
    game = os.path.basename(path)[:-4]
    core = answer['core']
    usual = (saved_options.get(game) or {}).get('std') or emulators.current_options(core, game)
    found = []
    for option, name, standard, choices in answer['options']:
        if len(choices) < 2 or not option or option in FIXED_OPTIONS:
            continue
        place = len(found)
        if 'dipswitch' in option.lower():
            name = re.sub(r'^\s*\[[^\]]*\]\s*', '', name)
        else:
            place += FIRST_PLACE_OF_OPTIONS
        values = [value for value, _ in choices]
        standard = next((value for value in (usual.get(option), standard) if value in values), values[0])
        found.append(Feature(place, name, 'cheat' in name.lower(), standard, choices, option))
    return GameFeatures(None, found, [], [], [], core)


def _group(feature):
    if feature.option and feature.place >= FIRST_PLACE_OF_OPTIONS:
        return EMULATOR
    if CABINET.search(feature.name):
        return MACHINE
    return EASIER if feature.cheat else PLAYING


def in_order(features):
    """The features as the screen shows them."""
    return sorted(features, key=lambda feature: (_group(feature), feature.place))


def _fingerprints(path):
    """The checksums of all files in a zip."""
    try:
        with zipfile.ZipFile(path) as archive:
            return {'%08x' % entry.CRC for entry in archive.infolist()}
    except (OSError, zipfile.BadZipFile):
        return set()


def versions_of_board(path, game):
    """[(name, title)] of the other versions of a game whose files are all here, for MAME 2003-Plus."""
    board = of_board(game)
    if not board or not board.versions or emulators.runs_on_2022(game):
        return []
    folder = os.path.dirname(os.path.realpath(path))
    here = _fingerprints(path)
    found = []
    for name in board.versions:
        other = of_board(name)
        if not other or not other.fingerprints:
            continue
        needed = set(other.fingerprints)
        if needed != set(board.fingerprints) and needed <= here | _fingerprints('%s/%s.zip' % (folder, name)):
            found.append((name, other.title))
    return found


def _game_lists(core_file):
    """The game lists that FinalBurn Neo has next to it, as text."""
    folder = os.path.join(os.path.dirname(core_file), 'dats')
    if not os.path.isdir(folder):
        return
    for name in sorted(os.listdir(folder)):
        if 'arcade' in name.lower() or 'neogeo only' in name.lower():
            with open(folder + '/' + name, encoding='utf-8', errors='replace') as file:
                yield file.read()


def versions_of_emulator(path, game, core_file):
    """The same as versions_of_board for FinalBurn Neo."""
    folder = os.path.dirname(path)
    here = _fingerprints(path)
    found = []
    for text in _game_lists(core_file):
        for entry in re.findall(r'<game [^>]*?cloneof="%s".*?</game>' % re.escape(game), text, re.S):
            name = re.search(r'name="([^"]+)"', entry)[1]
            needed = {crc.lower().zfill(8) for crc in re.findall(r'<rom [^>]*?crc="([0-9a-fA-F]+)"', entry)}
            title = re.search(r'<description>(.*?)</description>', entry)
            if needed and needed <= here | _fingerprints('%s/%s.zip' % (folder, name)):
                found.append((name, html.unescape(title[1]) if title else name))
    return found
