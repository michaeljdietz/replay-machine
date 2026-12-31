#!/usr/bin/env python3
"""An optional PIN for the settings and for changing favorites, and a lock that keeps the favorites as they are.

All of it is off until somebody turns it on. The file is kept outside the network folder, and updates don't change it.
Forgot the PIN? Make a folder cab-forget-pin in the network folder `all` and switch the cabinet off and on.
This keeps small hands out, it is not a safe.

lock.py check 1234   is this the PIN? Leaves a sign in memory if so, and stops with code 1 if not
lock.py forget       takes the PIN away
"""
import hashlib
import json
import os
import sys

import files
import paths

FILE = paths.PIN_FILE
UNLOCKED = paths.SHM + '/cab-unlocked'
# Who may change something: anyone, anyone with the PIN, nobody.
FREE, ASK, SHUT = 0, 1, 2


def _is_pin(value):
    return isinstance(value, list) and len(value) == 2 and all(isinstance(part, str) for part in value)


def load():
    """pin: [salt, hash] or None, settings: FREE or ASK, fav: FREE, ASK or SHUT"""
    lock = {'pin': None, 'settings': FREE, 'fav': FREE}
    saved = files.read_json(FILE)
    if isinstance(saved, dict):
        if _is_pin(saved.get('pin')):
            lock['pin'] = saved['pin']
        if saved.get('fav') in (FREE, ASK, SHUT):
            lock['fav'] = saved['fav']
        if saved.get('settings') in (FREE, ASK):
            lock['settings'] = saved['settings']
    if not lock['pin']:
        # Nothing can ask for a PIN that isn't there.
        lock['settings'] = FREE
        if lock['fav'] == ASK:
            lock['fav'] = FREE
    return lock


def save(lock):
    """Unlike the other settings it is on the card when this returns: half a file would open the lock."""
    temporary = FILE + '.new'
    with open(temporary, 'w') as file:
        json.dump(lock, file)
        file.flush()
        os.fsync(file.fileno())
    os.replace(temporary, FILE)


def _hash(salt, pin):
    return hashlib.sha256((salt + pin).encode()).hexdigest()


def put(pin):
    """A new PIN, or None for no PIN. The first one also locks the settings, because that is what it is for."""
    lock = load()
    if pin is None:
        lock['pin'] = None
    else:
        if not lock['pin']:
            lock['settings'] = ASK
        salt = os.urandom(8).hex()
        lock['pin'] = [salt, _hash(salt, pin)]
    save(lock)
    return load()


def right(pin):
    saved = load()['pin']
    return bool(saved) and _hash(saved[0], pin) == saved[1]


def main():
    command = sys.argv[1:2]
    if command == ['forget']:
        put(None)
        print('PIN taken away')
    elif command == ['check']:
        if not right(sys.argv[2]):
            sys.exit(1)
        with open(UNLOCKED, 'w'):
            pass


if __name__ == '__main__':
    main()
