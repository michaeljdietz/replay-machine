"""Which emulator runs a game, and the files that RetroPie and RetroArch keep for it."""
import os
import re
import shlex

import files
import paths

MAME_2022 = 'lr-mame2003-plus-2022'

# The games that don't use the standard emulator: lines like  arcade_GAME = "EMULATOR"
CHOICES = paths.SHARE + '/emulators.cfg'
# RetroArch's own settings and the options of all emulators.
RETROARCH = paths.SHARE + '/retroarch.cfg'
ALL_OPTIONS = paths.SHARE + '/retroarch-core-options.cfg'

_OURS = re.compile(r'mame2003[_-]plus')


def _choices(game):
    """The emulators picked for a game. The first one counts."""
    line = re.compile(r'(?m)^arcade_%s\s*=\s*"([^"]+)"' % re.escape(game))
    return [name for path in (CHOICES, paths.EMULATORS) for name in line.findall(files.read_text(path))]


def runs_on_2022(game):
    """Does this game run on the emulator from 2022?"""
    return MAME_2022 in _choices(game)


def find(path):
    """(name in RetroPie, emulator file) of the emulator that would run this game.

    Its own choice comes first, then the standard for the folder. The file is '' if it isn't a RetroArch emulator, and
    both are None if nothing is known.
    """
    commands = {}
    for line in files.read_text(paths.EMULATORS).split('\n'):
        match = re.match(r'\s*([\w.+-]+)\s*=\s*"(.*)"', line)
        if match:
            commands[match[1]] = match[2]
    game = os.path.basename(path)[:-4]
    name = next(iter(_choices(choice_name(game))), None)
    if name not in commands:
        name = commands.get('default')
    try:
        words = shlex.split(commands[name])
    except (KeyError, ValueError):
        return None, None
    return name, words[words.index('-L') + 1] if '-L' in words[:-1] else ''


def is_mame(core_file):
    """MAME 2003-Plus, whose switches this program knows itself. Also when nothing is known: it is the standard."""
    return core_file is None or _OURS.search(os.path.basename(core_file)) is not None


def choice_name(game):
    """The name of a game as RetroPie writes it into its lists."""
    return re.sub(r'[^\w-]', '', game)


def choice_line(game, emulator):
    return 'arcade_%s = "%s"\n' % (choice_name(game), emulator)


def config_path(core, game, ending):
    """RetroArch's own file for one game: ending cfg = settings, opt = options of the emulator"""
    return '%s/%s/%s.%s' % (paths.RETROARCH_CONFIGS, core, game, ending)


def read_options(path):
    """{name: value} of a file with lines like  name = "value"."""
    try:
        with open(path, encoding='utf-8', errors='replace') as file:
            return dict(re.findall(r'(?m)^\s*([^\s=#]\S*)\s*=\s*"(.*)"', file.read()))
    except OSError:
        return {}


def current_options(core, game):
    """What is set for this game already, or for all games."""
    own = read_options(config_path(core, game, 'opt'))
    return own or read_options(read_options(RETROARCH).get('core_options_path') or ALL_OPTIONS)


def change_options(core, game, changes):
    """Changes some options of one game. What else is in its file stays."""
    path = config_path(core, game, 'opt')
    options = read_options(path)
    options.update(changes)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    files.write_text(path, ''.join('%s = "%s"\n' % option for option in sorted(options.items())))
