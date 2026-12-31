"""Letters and little pictures of the buttons, drawn side by side in one line.

A picture is a list of rows, a row is a list with one entry per dot: an (r, g, b) color, None where the background shows
through, or INK for whatever color the words around it have.
"""
import json
import re

import colors
import paths

INK = 'ink'
LINE_HEIGHT = 15
LETTER_HEIGHT = 8
BUTTON_SIZE = 11
WORD_GAP = 4
HELD_GAP = 2


def _load_font():
    """{letter: (width, 8 rows)}. The lowest bit of a row is its leftmost dot."""
    with open(paths.font_file()) as file:
        return json.load(file)


FONT = _load_font()


def _art(*rows):
    return [[INK if dot == '#' else None for dot in row] for row in rows]


def _turned(picture):
    """rows become columns"""
    return [list(column) for column in zip(*picture)]


def _mirrored(picture):
    return [row[::-1] for row in picture]


ARROW_HEAD = ('..#..', '.###.', '#.#.#')
ARROW_SHAFT = '..#..'
ARROW_UP = _art(*ARROW_HEAD, *[ARROW_SHAFT] * 8)
ARROW_UP_DOWN = _art(*ARROW_HEAD, *[ARROW_SHAFT] * 7, *ARROW_HEAD[::-1])


def _cross():
    """four arrows in one, as high as the line"""
    cross = [[None] * LINE_HEIGHT for _ in range(LINE_HEIGHT)]
    for y, row in enumerate(_art(*ARROW_HEAD, *[ARROW_SHAFT] * 9, *ARROW_HEAD[::-1])):
        for x, dot in enumerate(row):
            if dot:
                cross[y][x + 5] = cross[x + 5][y] = dot
    return cross


# The ways to push the stick.
ARROWS = {
    'U': ARROW_UP,
    'D': ARROW_UP[::-1],
    'L': _turned(ARROW_UP),
    'R': _mirrored(_turned(ARROW_UP)),
    'UD': ARROW_UP_DOWN,
    'LR': _turned(ARROW_UP_DOWN),
    'ALL': _cross(),
}

START_BUTTON = _art(
    '....#####....',
    '..##.....##..',
    '.#.........#.',
    '.#.........#.',
    '#..##..##...#',
    '#...#..#.#..#',
    '#...#..##...#',
    '#...#..#....#',
    '#...#..#....#',
    '.#.........#.',
    '.#.........#.',
    '..##.....##..',
    '....#####....')

# Stands between two buttons that are held together.
PLUS = [[(210, 190, 195) if dot else None for dot in row] for row in _art('.#.', '###', '.#.')]


def disc(color, size=BUTTON_SIZE):
    """a round button"""
    middle = (size - 1) / 2
    limit = (size / 2) ** 2 - .3
    return [[color if (x - middle) ** 2 + (y - middle) ** 2 <= limit else None for x in range(size)]
            for y in range(size)]


def width(text):
    """in dots, at the smallest size"""
    unknown = FONT['?']
    return sum(FONT.get(letter, unknown)[0] for letter in text)


def words(text):
    picture = [[None] * width(text) for _ in range(LETTER_HEIGHT)]
    x = 0
    for letter in text:
        letter_width, rows = FONT.get(letter, FONT['?'])
        for y, bits in enumerate(rows):
            for i in range(letter_width):
                if bits >> i & 1:
                    picture[y][x + i] = INK
        x += letter_width
    return picture


def icon(control, jobs):
    """The picture of one control.

    control: a key of ARROWS, 'S' (1P Start), '+', a button's color, a button (0, 1, 2) or a job from controls.py.
    jobs: which button has which job, from controls.load().
    """
    if control in ARROWS:
        return ARROWS[control]
    if control in jobs and jobs[control] == 'N':
        return words('OFF')
    if control in ('settings', 'switch', 'coin'):
        return ARROWS[jobs[control]]
    if control in colors.BUTTONS:
        return disc(colors.BUTTONS[control])
    if control == 'S':
        return START_BUTTON
    if control == '+':
        return PLUS
    button = int(control) if control in (0, 1, 2, '0', '1', '2') else jobs[control]
    return disc(colors.BUTTONS[jobs['colors'][button]])


def beside(pictures, gaps):
    """Pictures side by side, each in the middle of the line. gaps[i] is the room after picture i."""
    line = [[] for _ in range(LINE_HEIGHT)]
    for i, picture in enumerate(pictures):
        # Letters have an empty row at the bottom, so their middle is half a dot higher.
        height = len(picture) - (len(picture) == LETTER_HEIGHT)
        top = (LINE_HEIGHT - height) // 2
        nothing = [None] * len(picture[0])
        for y, row in enumerate(line):
            if i:
                row += [None] * gaps[i - 1]
            row += picture[y - top] if 0 <= y - top < len(picture) else nothing
    return line


def rich(text, jobs):
    """Words with pictures of buttons between them, such as 'PRESS {fav} ON A GAME' or 'HOLD {S}{+}{settings}'.

    Buttons are always shown and never named, because every cabinet has other colors.
    """
    parts = [part for part in re.findall(r'\{[^}]+\}|[^{}]+', text) if part.strip()]
    pictures = [icon(part[1:-1], jobs) if part[0] == '{' else words(part.strip().upper()) for part in parts]
    gaps = [HELD_GAP if '{+}' in pair else WORD_GAP for pair in zip(parts, parts[1:])]
    return beside(pictures, gaps)
