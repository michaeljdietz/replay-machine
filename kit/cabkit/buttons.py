#!/usr/bin/env python3
"""Learns which wire each button is on.

buttons.py ask ROTATE FILE       asks for the three colored buttons, one after the other, and writes FILE
buttons.py apply FILE OUT.conf   makes the settings of the button driver from it
buttons.py held                  exit code 0 = 1P Start is being held right now: the owner wants to be asked again

FILE holds four names: the three colored buttons and 1P Start, as the key each one sends with the usual wiring. A dash
means that button has no wire of its own.
"""
import contextlib
import os
import re
import select
import sys
import termios
import time
import tty

import controls
import show
from paths import KIT

USUAL_WIRING = KIT + '/pikeyd165.conf'

STICK_KEYS = {'A': 'UP', 'B': 'DOWN', 'C': 'RIGHT', 'D': 'LEFT'}  # the last letter of what an arrow key types
STICK = set(STICK_KEYS.values())
NOT_COLORED = STICK | set('1256')  # stick, Start and coin
TYPED = re.compile(r'\x1b[\[O]([ABCD])|([A-Za-z0-9])')
NONE = '-'

FIRST_SECONDS, OTHER_SECONDS = 600, 40
TOGETHER_SECONDS = .7  # what comes this soon after a button belongs to it
HELD_SECONDS, HELD_REPEATS = 1.2, 5


def _usual_wires():
    """{key: number of its wire}"""
    with open(USUAL_WIRING) as file:
        return {line[1]: int(line[2]) for line in re.finditer(r'^KEY_(\w+)\s+(\d+)\s*$', file.read(), re.M)}


# ---- the console: the driver types a letter for each button

def _keys_in(typed):
    return [STICK_KEYS[key[1]] if key[1] else key[2].upper() for key in TYPED.finditer(typed)]


@contextlib.contextmanager
def _every_letter(begin=termios.TCSAFLUSH, end=termios.TCSAFLUSH):
    """Letters arrive right away, not only after Enter. begin, end = what happens to those that nobody has read yet."""
    console = sys.stdin.fileno()
    before = termios.tcgetattr(console)
    tty.setcbreak(console, begin)
    try:
        yield console
    finally:
        termios.tcsetattr(console, end, before)


def _read(console, seconds):
    """What is typed in the next moment, '' if nothing"""
    if not select.select([console], [], [], seconds)[0]:
        return ''
    return os.read(console, 64).decode('ascii', 'ignore')


# ---- ask

def _wait_for_button(console, wires, taken, seconds):
    """Waits for a button that is not the stick, Start, coin or one that is set already.

    Returns its key (None = none came) and everything that came with it.
    """
    end = time.time() + seconds
    repeated = None
    while time.time() < end:
        typed = _read(console, .15)
        if not typed:
            continue
        together = time.time() + TOGETHER_SECONDS
        while time.time() < together:
            typed += _read(console, .1)
        seen = [key for key in dict.fromkeys(_keys_in(typed)) if key in wires]
        new = [key for key in seen if key not in NOT_COLORED and key not in taken]
        if new:
            return new[0], seen
        repeated = next((key for key in seen if key in taken), repeated)
    return None, [repeated] if repeated else []


def _problem(key, seen, taken):
    """What is wrong with this button, or None"""
    stick = STICK & set(seen)
    if stick:
        return 'SAME WIRE AS STICK ' + stick.pop()
    if key:
        return None
    return 'SAME WIRE AS {%d}' % taken.index(seen[0]) if seen else 'NOTHING CAME THROUGH'


def ask(rotate, path):
    """The exit code: 1 = nobody is looking at this screen, so ask again the next time"""
    wires = _usual_wires()
    colors = [color.upper() for color in controls.load()['colors']]
    found, problems = [], []
    with _every_letter(end=termios.TCSADRAIN) as console:
        for i, color in enumerate(colors):
            icon = '{%d}' % i
            show.draw(rotate, ['SETUP', 'white:PRESS AND LET GO', icon, 'teal:%d OF 3' % (i + 1)])
            time.sleep(.5)
            termios.tcflush(console, termios.TCIFLUSH)
            key, seen = _wait_for_button(console, wires, found, OTHER_SECONDS if i else FIRST_SECONDS)
            print('buttons:', color, 'sends', ' '.join(seen) or 'nothing')
            if not key and i == 0:
                return 1
            found.append(key or NONE)
            problem = _problem(key, seen, found)
            if problem:
                problems.append((icon, problem))
                show.draw(rotate, ['CHECK', icon, 'white:' + problem])
                time.sleep(3)
            else:
                show.draw(rotate, ['OK', icon])
            time.sleep(.8)
        with open(path, 'w') as file:
            file.write(' '.join(found + ['1']) + '\n')
        for icon, problem in problems:
            words = re.sub(r'\{(\d)\}', lambda number: colors[int(number[1])], '%s: %s' % (icon, problem))
            print('buttons: PROBLEM', words)
        if problems:
            show.draw(rotate, ['WIRING'] + ['white:' + line for icon, problem in problems for line in (icon, problem)])
            time.sleep(10)
    return 0


# ---- held

def held():
    """The exit code: 0 = 1P Start, and nothing else, is being held while the cabinet loads.

    1P Start with 2P Start doesn't count, that switches between two boards.
    """
    typed = ''
    first = None
    with _every_letter(begin=termios.TCSANOW) as console:
        end = time.time() + HELD_SECONDS
        while time.time() < end:
            typed += _read(console, .1)
            if first is None and '1' in _keys_in(typed):
                first = time.time()
                end = max(end, first + HELD_SECONDS)
    keys = _keys_in(typed)
    return 0 if keys.count('1') >= HELD_REPEATS and set(keys) == {'1'} else 1  # a held key repeats, a tap doesn't


# ---- apply

def _rewire(wires, sent):
    """The wires, when these keys (the first ones of controls.MENU_LETTERS, and 1) are really on the wires of those in `sent`.

    sent = {key: the key that its button sends with the usual wiring}. Every other key keeps its wire, or gets one that
    is left over.
    """
    new = {key: wires[usual] for key, usual in sent.items()}
    free = [wire for wire in wires.values() if wire not in new.values()]
    others = [key for key in wires if key not in new]
    for key in others:
        if wires[key] in free:
            new[key] = wires[key]
            free.remove(wires[key])
    for key in others:
        if key not in new:
            new[key] = free.pop(0)
    return {key: new[key] for key in wires}


def _is_complete(found, wires):
    return len(found) == 4 and all(key == NONE or key in wires for key in found)


def apply(path, driver_settings):
    """Writes the settings of the button driver. The exit code: None = all is well"""
    jobs = controls.load()
    wires = _usual_wires()
    found = []
    if os.path.exists(path):
        with open(path) as file:
            found = file.read().split()
    leave_game = wires[controls.MENU_LETTERS[jobs['exit']]]
    if _is_complete(found, wires):
        working = [key for key in found[:3] if key != NONE]
        sent = dict(zip(controls.MENU_LETTERS, working))  # the buttons that work take the first jobs
        if found[3] != NONE:
            sent['1'] = found[3]
        wires = _rewire(wires, sent)
        leave_game = wires[controls.MENU_LETTERS[jobs['exit']]] if len(working) > jobs['exit'] else wires['DOWN']
    if len(set(wires.values())) != len(wires):
        sys.exit('buttons: two keys on one wire in ' + path)

    lines = ['# written by buttons.py'] + ['KEY_%s %d' % wire for wire in wires.items()]
    # Two wires in a line = both together: 1P Start with a button leaves the game, with the stick it inserts a coin.
    lines.append('KEY_ESC %d %d' % (leave_game, wires['1']))
    if jobs['coin'] != 'N':
        stick = 'UP' if jobs['coin'] == 'U' or leave_game == wires['DOWN'] else 'DOWN'
        lines.append('KEY_5 %d %d' % (wires[stick], wires['1']))
    with open(driver_settings, 'w') as file:
        file.write('\n'.join(lines) + '\n')


def main():
    what, values = sys.argv[1], sys.argv[2:]
    if what == 'held':
        code = held()
    elif what == 'ask':
        code = ask(3 if values[0] == '3' else 1, values[1])
    else:
        code = apply(values[0], values[1])
    sys.exit(code)


if __name__ == '__main__':
    main()
