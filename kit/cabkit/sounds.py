#!/usr/bin/env python3
"""The menu's sounds.

Kept in cab-sounds.txt: how loud moving is (0-10), how loud choosing is (0-10), and while the stick is held one tick (0)
or one for every game (1). Updates don't change it.

sounds.py   writes them, as loud as they are set, to where the menu looks. A sound at 0 has no file there, so nothing
            plays
"""
import array
import os
import subprocess
import wave

import files
import paths

FILE = paths.SHARE + '/cab-sounds.txt'
FOLDER = paths.MENU_SOUNDS
EVERY_FILE = FOLDER + '/every'
LOUDEST = 10
USUAL = 6
# This makes the usual loudness about as loud as a game.
SCALE = .55


def load():
    """how loud moving is, how loud choosing is, a sound for every game"""
    numbers = files.read_numbers(FILE, 3)
    if len(numbers) < 3:
        return USUAL, USUAL, 0
    move, select, every = numbers
    return max(0, min(LOUDEST, move)), max(0, min(LOUDEST, select)), int(bool(every))


def _remove(path):
    if os.path.exists(path):
        os.remove(path)


def _path(name):
    return '%s/%s.wav' % (FOLDER, name)


def _write_sound(name, loudness):
    path = _path(name)
    if not loudness:
        _remove(path)
        return
    with wave.open('%s/snd/%s.wav' % (paths.KIT, name)) as sound:
        parameters = sound.getparams()
        samples = array.array('h', sound.readframes(sound.getnframes()))
    with wave.open(path + '.new', 'wb') as sound:
        sound.setparams(parameters)
        sound.writeframes(array.array('h', (int(v * loudness / USUAL * SCALE) for v in samples)).tobytes())
    os.replace(path + '.new', path)


def make():
    move, select, every = load()
    try:
        os.makedirs(FOLDER, exist_ok=True)
        for name, loudness in (('move', move), ('open', select), ('back', select), ('start', select)):
            _write_sound(name, loudness)
        if every:
            files.write_text(EVERY_FILE, '1')
        else:
            _remove(EVERY_FILE)
    except (OSError, EOFError, ValueError, wave.Error) as error:
        print('menu sounds not made:', error)


def save(move, select, every):
    try:
        files.write_numbers(FILE, move, select, every)
    except OSError as error:
        print('menu sounds not saved:', error)
    make()


def play(name):
    """'move', 'open', 'back' or 'start'"""
    if os.path.exists(_path(name)):
        subprocess.Popen(['aplay', '-q', _path(name)], stderr=subprocess.DEVNULL)


if __name__ == '__main__':
    make()
