#!/usr/bin/env python3
"""The features of one game: what its little switches did on the board, and its other versions that are here.

gameset.py page ROTATE FILE = the screen for it
gameset.py start FILE = called before a game starts: puts the wanted features into the emulator's own file for that
                        game and prints the file to start
gameset.py end = tidies up after the game

What the owner saves is in cab-games.json:
{game: {"v": version for MAME, "w": version for another emulator,
        "s": {version: {feature: value}},                 only what differs from the standard
        "o": {version: {"core": .., "std": .., "set": ..}}}}      other emulators only: every value written out
"""
import copy
import os
import re
import sys
import time

import emulators
import features
import files
import mameconfig
import paths

STORE = paths.SHARE + '/cab-games.json'
# Features for the next start only, and what has to be tidied up after it.
ONCE = paths.SHM + '/cab-once'
VERSION = paths.SHM + '/cab-version'
# The path in here is the game that the menu starts next.
PLAY_NEXT = paths.SHM + '/cab-play'

MAME_CORE = 'MAME 2003-Plus'
NEO_CORE = 'FinalBurn Neo'

# Longest texts that fit on the screen.
NAME_LENGTH = 26
VALUE_LENGTH = 18
VERSION_LENGTH = 22
CHOICE_LENGTH = 33

SETTLE_SECONDS = .5
MESSAGE_SECONDS = 2.5


def _read_table(path):
    data = files.read_json(path)
    return data if isinstance(data, dict) else {}


def _game_name(path):
    return os.path.basename(path)[:-4]


def _zip_of(path, version):
    """Where the zip of another version of the game would be."""
    return '%s/%s.zip' % (os.path.dirname(path), version)


# ---- around a game

def _wanted(game):
    """What the owner wants for this start: picked just for once, or saved. None = nothing"""
    once = _read_table(ONCE)
    stored = _read_table(STORE)
    wanted = stored.get(game)
    if once:
        os.remove(ONCE)
    if once.get('game') != game:
        return wanted
    if wanted is None:
        # The emulator writes down what it was started with. Saved like this, the standard comes back the next time.
        standard = {version: dict(options, set=options['std']) for version, options in (once.get('o') or {}).items()}
        stored[game] = {'o': standard}
        files.write_json(STORE, stored)
    return once


def _prepare_version(path, version, cores, emulator=None):
    """Makes another version of a game ready to start, and writes down what end() has to take away. Its path

    emulator: its name in RetroPie, if the version has to run on the same one as the game.
    """
    game = _game_name(path)
    zip_path = _zip_of(path, version)
    made = []
    if not os.path.exists(zip_path):
        # The files of the version are in the zip of the game.
        os.symlink(os.path.basename(path), zip_path)
        made.append(zip_path)
    for core in cores:
        settings = emulators.config_path(core, game, 'cfg')
        link = emulators.config_path(core, version, 'cfg')
        if os.path.exists(settings) and not os.path.exists(link):
            os.symlink(settings, link)
            made.append(link)
    line = None
    if emulator and emulators.find(zip_path)[0] != emulator:
        # RetroPie picks the emulator by the name of the zip.
        line = emulators.choice_line(version, emulator)
        with open(emulators.CHOICES, 'a', encoding='utf-8') as file:
            file.write(line)
    # runcommand-onstart.sh reads this: "game" and "version" have to come first, in this order.
    files.write_json(VERSION, {'game': game, 'version': version, 'made': made, 'line': line})
    return zip_path


def _start_on_mame(path, wanted):
    game = _game_name(path)
    version = wanted.get('v') or game
    if version != game:
        if version in dict(features.versions_of_board(path, game)):
            path = _prepare_version(path, version, [MAME_CORE])
        else:
            version = game
    board = features.of_board(version)
    if board and board.features:
        chosen = (wanted.get('s') or {}).get(version, {})
        values = {feature.place: chosen.get(feature.name, feature.standard) for feature in board.features}
        mameconfig.write(path, version, board.inputs, values)
    return path


def _start_on_other(path, wanted, emulator, core_file):
    game = _game_name(path)
    version = wanted.get('w') or game
    options = wanted.get('o') or {}
    if version != game:
        if version in dict(features.versions_of_emulator(path, game, core_file)):
            cores = {saved['core'] for saved in options.values()} | {NEO_CORE}
            path = _prepare_version(path, version, sorted(cores), emulator)
        else:
            version = game
    if options.get(version):
        emulators.change_options(options[version]['core'], version, options[version]['set'])
    return path


def start(path):
    """Puts the features in place. The path of the zip to start"""
    path = os.path.realpath(path)
    wanted = _wanted(_game_name(path))
    if wanted is None:
        return path
    emulator, core_file = emulators.find(path)
    if emulators.is_mame(core_file):
        return _start_on_mame(path, wanted)
    return _start_on_other(path, wanted, emulator, core_file)


def end():
    """Takes away what was only there for a version of a game."""
    prepared = _read_table(VERSION)
    for link in prepared.get('made', []):
        if os.path.islink(link):
            os.remove(link)
    if prepared.get('line'):
        with open(emulators.CHOICES, encoding='utf-8') as file:
            choices = file.read()
        files.write_text(emulators.CHOICES, choices.replace(prepared['line'], ''))
    if prepared:
        os.remove(VERSION)


# ---- the screen

class PlayNow(Exception):
    """Leaves the screen to start the game."""


def _line(words, length=None):
    """Words as the screen shows them."""
    return ' '.join(words.split()).upper()[:length]


class GameScreen:
    """The rows for one game. ui is the module that draws them, or its stand-in for the phone page."""

    def __init__(self, ui, path):
        self.ui = ui
        self.path = path
        self.game = _game_name(path)
        self.core_file = emulators.find(path)[1]
        self.on_mame = emulators.is_mame(self.core_file)
        # Each kind of emulator knows other versions, so each has its own choice.
        self.version_key = 'v' if self.on_mame else 'w'
        self.saved = _read_table(STORE).get(self.game) or {}
        self.now = copy.deepcopy(self.saved)
        self.now.setdefault('s', {})
        self.features = None
        self.versions = []
        if self.on_mame:
            self.features = features.of_board(self.game)
            self.versions = features.versions_of_board(path, self.game)
        elif self.core_file:
            self.features = features.of_emulator(path, self.core_file, self.saved.get('o') or {})
            self.versions = features.versions_of_emulator(path, self.game, self.core_file)
        self.lists = {self.game: self.features}
        self.title = self._title()

    def _title(self):
        # Only this screen needs it, and "gameset.py start" runs before every game.
        import simple
        name = self.game + '.zip'
        titles = (title for title, path in simple.games().values() if os.path.basename(path) == name)
        return next(titles, self.game).upper()

    def is_empty(self):
        return not self.features or not (self.features.features or self.versions)

    def _version(self):
        return self.now.get(self.version_key) or self.game

    def _features_of(self, version):
        if version not in self.lists:
            self.lists[version] = features.of_board(version) if self.on_mame else self._ask_about(version)
        return self.lists[version]

    def _ask_about(self, version):
        """The emulator only knows a version by the name of its zip."""
        zip_path = _zip_of(self.path, version)
        is_new = not os.path.exists(zip_path)
        if is_new:
            os.symlink(os.path.basename(self.path), zip_path)
        self.ui.say('ONE MOMENT')
        try:
            return features.of_emulator(zip_path, self.core_file, self.saved.get('o') or {})
        finally:
            if is_new:
                os.remove(zip_path)

    def _to_save(self):
        """The choices as they are stored.

        For other emulators that is every value, because the emulator keeps the ones it was started with last.
        """
        choices = copy.deepcopy(self.now)
        if self.on_mame:
            return choices
        for version, known in self.lists.items():
            if not known or not known.features:
                continue
            chosen = choices['s'].get(version, {})
            choices.setdefault('o', {})[version] = {
                'core': known.core,
                'std': {feature.option: feature.standard for feature in known.features},
                'set': {feature.option: chosen.get(feature.option, feature.standard) for feature in known.features},
            }
        return choices

    def _same(self, one, other):
        """Do two sets of choices mean the same?"""
        def meaning(choices):
            changed = {version: values for version, values in (choices.get('s') or {}).items() if values}
            return choices.get('v') or self.game, choices.get('w') or self.game, changed
        return meaning(one) == meaning(other)

    def play(self, _keys):
        files.write_json(ONCE, dict(self._to_save(), game=self.game))
        raise PlayNow

    def save(self, _keys):
        stored = _read_table(STORE)
        stored[self.game] = self._to_save()
        files.write_json(STORE, stored)
        self.saved = copy.deepcopy(stored[self.game])
        return 'SAVED. IT ALWAYS STARTS LIKE THIS NOW'

    def reset(self, _keys):
        self.now = {'s': {}}
        return 'THE STANDARD. SAVE IT TO KEEP IT'

    def extra(self):
        """What the third button does."""
        return None if self._same(self.now, self.saved) else ('SAVE AS DEFAULT', self.save)

    def _version_row(self, version):
        titles = [(self.game, self.features.title or self.title)] + self.versions
        words = 'STANDARD'
        if version != self.game:
            # The version that was saved may be gone.
            words = _line(dict(titles).get(version, version))
            in_brackets = re.search(r'\((.*)\)', words)
            if in_brackets:
                words = in_brackets[1]

        def pick(name):
            self.now[self.version_key] = name if name != self.game else None

        choices = [(name, _line(title, CHOICE_LENGTH)) for name, title in titles]
        return 'VERSION', words[:VERSION_LENGTH], self.ui.pick('VERSION', choices, version, pick)

    def _feature_row(self, feature, chosen):
        key = feature.option or feature.name
        choices = [(value, _line(words, CHOICE_LENGTH)) for value, words in feature.choices]
        now = chosen.get(key, feature.standard)

        def pick(value):
            if value == feature.standard:
                chosen.pop(key, None)
            else:
                chosen[key] = value

        words = next((words for value, words in choices if value == now), '?')
        action = self.ui.pick(_line(feature.name, CHOICE_LENGTH), choices, now, pick)
        return _line(feature.name, NAME_LENGTH), words[:VALUE_LENGTH], action

    def rows(self):
        version = self._version()
        known = self._features_of(version)
        chosen = self.now['s'].setdefault(version, {})
        rows = [('PLAY', '', self.play, None, 'PLAY')]
        if self.versions:
            rows.append(self._version_row(version))
        if known:
            rows += [self._feature_row(feature, chosen) for feature in features.in_order(known.features)]
        reset = None if self._same(self.now, {}) else self.reset
        return rows + [('BACK TO STANDARD', '', reset, None, 'RESET')]


def page(ui, keys, path):
    """The screen for one game. True = play now, words = why there is nothing to show"""
    ui.say('ONE MOMENT')
    screen = GameScreen(ui, os.path.realpath(path))
    if screen.is_empty():
        return 'NOTHING TO SET FOR THIS GAME'
    try:
        ui.page(keys, screen.title, screen.rows, screen.extra)
    except PlayNow:
        return True
    return False


# ---- the program

def _print_start(path):
    try:
        path_to_start = start(path)
    except Exception as error:  # whatever is wrong with the features, the game has to start
        print('game features not set:', repr(error), file=sys.stderr)
        path_to_start = os.path.realpath(path)
    print(path_to_start)


def _show_page(rotate, path):
    # ui reads the rotation from the first argument when it is loaded.
    sys.argv = [sys.argv[0], rotate]
    # Loading these takes a while, and "gameset.py start" runs before every game.
    import lock
    import ui
    import volume

    keys = volume.Keys(0)
    until = time.time() + SETTLE_SECONDS
    while time.time() < until:
        # The buttons that opened this screen don't count here.
        keys.read(.1)
    if lock.load()['settings'] and not ui.gate(keys):
        return
    result = page(ui, keys, path)
    if isinstance(result, str):
        ui.say('CONFIGURE A GAME', result)
        time.sleep(MESSAGE_SECONDS)
    elif result:
        files.write_text(PLAY_NEXT, path + '\n')


def main():
    command = sys.argv[1]
    if command == 'start':
        _print_start(sys.argv[2])
    elif command == 'end':
        end()
    else:
        _show_page(sys.argv[2], sys.argv[3])


if __name__ == '__main__':
    main()
