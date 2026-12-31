"""Drawing the upright pages of the cabinet: words, button hints, frames and windows.

A picture is a flat list of (red, green, blue) dots, line after line, 240 wide and 320 high.
draw() puts it on the screen.
"""
import json
import sys

import controls
import glyphs
import hints
import paths
import show

WIDTH, HEIGHT = 240, 320
COLORS = show.COL
BACKGROUND = (27, 15, 30)
FIELD = (46, 28, 52)                # where something is typed, and the inside of a window
SELECTED = (70, 40, 78)             # behind the line that is picked
FAINT = (160, 138, 144)             # words that only explain
STRIPES = ((54, (255, 90, 42)), (56, (255, 197, 49)), (58, (37, 183, 176)))
BAR = ((42, 37, 45), (84, 77, 88))  # the bar beside a long list: all of it, and the part on the screen

RIGHT_MARGIN = 12
WINDOW_LEFT, WINDOW_RIGHT = 12, 228

# Which side the tube lies on: 3 or 1, the first argument of every program with a screen.
ROT = 3 if len(sys.argv) < 2 or sys.argv[1] == '3' else 1

with open(paths.font_file(), encoding='utf-8') as _file:
    FONT = json.load(_file)         # letter: [width, eight rows of bits, the lowest bit is on the left]

# In a password nobody should take 0 for O or | for l.
UNMISTAKABLE = {'0': [0, 6, 13, 9, 11, 6, 0, 0], '|': [1] * 8}

_shown = None                       # the picture on the screen, for the windows on top of it


def blank():
    return [BACKGROUND] * (WIDTH * HEIGHT)


def fill(picture, left, top, right, bottom, color):
    """A plain rectangle. right and bottom are the first dots that are not part of it."""
    line = [color] * (right - left)
    for y in range(top, bottom):
        picture[y * WIDTH + left:y * WIDTH + right] = line


def glyph(letter):
    return FONT.get(letter, FONT['?'])


def text_width(words):
    """How wide small letters are, exactly as given: capitals have a width of their own."""
    return sum(glyph(letter)[0] for letter in words)


def printable(name):
    """A network name (bytes) with a question mark for every letter the font doesn't have."""
    return ''.join(letter if letter in FONT else '?' for letter in name.decode('utf-8', 'replace'))


def text(picture, words, x, y, size, color, upper=True):
    """One line of words. x = None: in the middle, x below 0: at the right edge."""
    if upper:
        words = words.upper()
    width = text_width(words) * size
    if x is None:
        x = (WIDTH - width) // 2
    elif x < 0:
        x = WIDTH - RIGHT_MARGIN - width
    dot = [color] * size
    for letter in words:
        letter_width, rows = glyph(letter)
        if not upper:
            rows = UNMISTAKABLE.get(letter, rows)
        columns = [(1 << column, x + column * size) for column in range(letter_width)
                   if 0 <= x + column * size <= WIDTH - size]
        for number, row in enumerate(rows):
            for bit, left in columns:
                if row & bit:
                    start = (y + number * size) * WIDTH + left
                    for offset in range(start, start + size * WIDTH, WIDTH):
                        picture[offset:offset + size] = dot
        x += letter_width * size


def rich(picture, words, x, y, color):
    """One line of small words with pictures of buttons in it, such as 'PRESS {fav}'.

    y = its middle, x = None: in the middle.
    """
    rows = glyphs.rich(words, controls.load())
    if x is None:
        x = (WIDTH - len(rows[0])) // 2
    for number, row in enumerate(rows):
        start = (y - 7 + number) * WIDTH + x
        for column, dot in enumerate(row):
            if dot and 0 <= x + column < WIDTH:
                picture[start + column] = color if dot == 'ink' else tuple(dot)


def rich_width(words):
    return len(glyphs.rich(words, controls.load())[0])


def label(picture, words, x, y, color, button_shift=4):
    """One line of small words, with or without pictures of buttons.

    Pictures are higher than words: their middle is button_shift below y.
    """
    if '{' in words:
        rich(picture, words, x, y + button_shift, color)
    else:
        text(picture, words, x, y, 1, color)


def hint(picture, items, color=None, top=None, bottom=None, wide=216):
    """What the buttons do, see hints.py: [(control, words), ...]. Returns the line it starts on."""
    block = hints.lay(items, controls.load(), wide)
    return hints.put(picture, WIDTH, block, color or controls.INK, None, top, bottom)


def scrollbar(picture, x, y, high, total, first, seen):
    """How much of a long list is on the screen, and where: a quiet bar on its right side."""
    if total <= seen:
        return
    size = max(12, round(high * seen / total))
    start = y + round((high - size) * min(1, first / (total - seen)))
    fill(picture, x, y, x + 5, y + high, BAR[0])
    fill(picture, x, start, x + 5, min(start + size, y + high), BAR[1])


def box(picture, top, bottom):
    """The bar behind the line that is picked."""
    fill(picture, 6, top, WIDTH - 6, bottom, SELECTED)


def frame(title, size, items, note):
    """An empty page: its title, what the buttons do and, above that, a line of news. Returns the picture."""
    picture = blank()
    text(picture, title, None, 22, size, COLORS['orange'])
    for y, color in STRIPES:
        fill(picture, 0, y, WIDTH, y + 2, color)
    y = hint(picture, items, bottom=309)        # a second line of hints grows upwards
    if note:
        label(picture, note, None, y - 16, COLORS['yellow'], button_shift=3)
    return picture


def window(high, title):
    """A window in the middle, over whatever is on the screen, which gets dark. Returns (picture, its first line)."""
    behind = _shown or blank()
    dark = {color: tuple(part * 3 // 10 for part in color) for color in set(behind)}
    picture = [dark[color] for color in behind]
    top = (HEIGHT - high) // 2
    fill(picture, WINDOW_LEFT, top, WINDOW_RIGHT, top + high, COLORS['orange'])
    fill(picture, WINDOW_LEFT + 2, top + 2, WINDOW_RIGHT - 2, top + high - 2, FIELD)
    label(picture, title, None, top + 16, COLORS['white'])
    return picture, top


def draw(picture, raw=False):
    """Puts a page on the screen. Windows open on top of it. raw = in full brightness."""
    global _shown
    _shown = picture
    show.push(ROT, picture, raw)


def draw_window(picture):
    """Puts a window on the screen. The page below stays the one that the next window opens on."""
    show.push(ROT, picture)


def say(*lines):
    """A message on an otherwise empty screen, the first line big. See show.py."""
    show.draw(ROT, list(lines))
