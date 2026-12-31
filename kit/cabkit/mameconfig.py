"""The file in which MAME 2003-Plus keeps the inputs of one game: switches, sticks, keys.

It starts with MAGIC and the number of inputs. Then follows every input as the game has it, and after that every input
as it is now. An input: kind (4 bytes), then mask, value and number of keys (2 bytes each), then 4 bytes for each key.
"""
import os
import re
import struct
from collections import namedtuple

import emulators
import files
import paths

MAGIC = b'MAMECFG\x09'
HEAD = len(MAGIC) + 4
INPUT = struct.Struct('>IHHH')
VALUE_AT = 6                   # where the value is within an input
KEY_BYTES = 4
CODE_OF_KEY = 0x10000000       # marks a key as one of the emulator's own codes

Input = namedtuple('Input', 'position kind mask value')


def count(data):
    return struct.unpack('>I', data[len(MAGIC):HEAD])[0]


def read(data):
    """(inputs as the game has them, inputs as they are now). Raises struct.error if the file is damaged"""
    inputs = []
    position = HEAD
    number = count(data)
    for _ in range(2 * number):
        kind, mask, value, keys = INPUT.unpack(data[position:position + INPUT.size])
        inputs.append(Input(position, kind, mask, value))
        position += INPUT.size + KEY_BYTES * keys
    return inputs[:number], inputs[number:]


def set_value(data, position, value):
    """Changes the value of the input at that position. data is a bytearray"""
    data[position + VALUE_AT:position + VALUE_AT + 2] = struct.pack('>H', value)


def _pack(board, value):
    kind, mask, _, *keys = board
    codes = b''.join(struct.pack('>I', key | CODE_OF_KEY) for key in keys)
    return INPUT.pack(kind, mask, value & 0xffff, len(keys)) + codes


def create(board, values):
    """A new file. board = all inputs [kind, mask, value, key, key ...], values = {number of the input: new value}"""
    before = [_pack(entry, entry[2]) for entry in board]
    after = [_pack(entry, values.get(number, entry[2])) for number, entry in enumerate(board)]
    return b''.join([MAGIC, struct.pack('>I', len(board))] + before + after)


def update(data, board, values):
    """Sets the values and keeps what else is in the file: other inputs somebody changed, coin counters, volume.

    None if the file belongs to other inputs or is damaged.
    """
    try:
        if data[:len(MAGIC)] != MAGIC or count(data) != len(board):
            return None
        before, after = read(data)
        if any(tuple(there[1:]) != tuple(entry[:3]) for there, entry in zip(before, board)):
            return None
        changed = bytearray(data)
        for number, there in enumerate(after):
            if number in values:
                set_value(changed, there.position, values[number])
        return bytes(changed)
    except struct.error:
        return None


def _folders(path):
    """Where the emulator may keep its files for this folder of games.

    That depends on RetroArch's settings, so this gives all the places.
    """
    roots = [os.path.dirname(path)]
    for settings in (emulators.RETROARCH, os.path.dirname(paths.EMULATORS) + '/retroarch.cfg'):
        saves = re.findall(r'(?m)^\s*savefile_directory\s*=\s*"?([^"\n]+)"?', files.read_text(settings))
        roots += [os.path.expanduser(root) for root in saves if root.strip() not in ('', 'default')]
    return [root + own + '/mame2003-plus/cfg' for root in dict.fromkeys(roots) for own in ('', '/MAME 2003-Plus')]


def write(path, game, board, values):
    """Puts the values in place for a game whose zip is in the folder of path."""
    for folder in _folders(path):
        os.makedirs(folder, exist_ok=True)
        # With and without RetroArch's own way of setting keys.
        for name in (folder + '/%s.cfg' % game, folder + '/ra_%s.cfg' % game):
            data = None
            if os.path.exists(name):
                data = update(files.read_bytes(name), board, values)
            files.write_bytes(name, data or create(board, values))
