"""A logo for every game that comes without one: its title in the small letters.

Two files for each: one like the logos of the owner, for the favorites menu and the phone page, and one with exactly
the dots of the menu's grid (small.py).
"""
import os
import zlib

import files
import glyphs
import paths
import png

FOLDER = paths.MENU + '/lettering'
WIDTH, HEIGHT = 66, 22                  # as in small.py, but not stretched
STRETCH = 4
LINE = 7                                # from one line to the next
MOST_LINES = 3
SHADOW = (24, 10, 30)
INKS = ((255, 197, 49), (240, 90, 80), (90, 190, 255), (120, 220, 120), (255, 140, 200), (245, 240, 230))
CLEAR, INK, DARK = 0, 1, 2


def _split(title):
    """The words of a title in as few lines as possible. What doesn't fit is cut off."""
    lines = ['']
    for word in title.split():
        longer = (lines[-1] + ' ' + word).strip()
        if glyphs.width(longer) < WIDTH:
            lines[-1] = longer
        elif lines[-1]:
            lines.append(word)
        else:
            lines[-1] = word
    lines = lines[:MOST_LINES]
    for i, line in enumerate(lines):
        while glyphs.width(line) >= WIDTH:
            line = line[:-1]
        lines[i] = line
    return lines


def draw(title):
    """HEIGHT rows of WIDTH dots: CLEAR, INK or DARK"""
    lines = _split(title.upper())
    times = 2 if len(lines) == 1 and glyphs.width(lines[0]) * 2 < WIDTH else 1
    rows = [[CLEAR] * WIDTH for _ in range(HEIGHT)]
    top = (HEIGHT - (LINE * len(lines) - 1) * times) // 2
    for number, line in enumerate(lines):
        letters = glyphs.words(line)
        left = (WIDTH - glyphs.width(line) * times) // 2
        for y, row in enumerate(letters[1:LINE + 1]):       # the first row of a letter is always empty
            for x, dot in enumerate(row):
                if dot:
                    for i in range(times * times):
                        rows[top + (number * LINE + y) * times + i // times][left + x * times + i % times] = INK
    for y in range(HEIGHT - 1, 0, -1):
        for x in range(WIDTH - 1, 0, -1):
            if rows[y][x] == CLEAR and rows[y - 1][x - 1] == INK:
                rows[y][x] = DARK
    return rows


def picture(name):
    return '%s/%s.png' % (FOLDER, name)


def in_grid(name):
    return '%s/small/%s.png' % (FOLDER, name)


def make(name, title):
    """Draws both files, if they aren't there yet or the game has another title now."""
    target, grid = picture(name), in_grid(name)
    note = '%s/%s.txt' % (FOLDER, name)
    if files.read_text(note) == title and os.path.exists(target) and os.path.exists(grid):
        return
    os.makedirs(FOLDER + '/small', exist_ok=True)
    rows = draw(title)
    ink = INKS[zlib.crc32(title.encode('utf-8')) % len(INKS)]
    dots = b''.join(bytes([dot for dot in row for _ in range(2)]) * 2 for row in rows)
    files.write_bytes(target, png.encode(WIDTH * 2, HEIGHT * 2, dots, png.PALETTE,
                                         palette=bytes((0, 0, 0) + ink + SHADOW), alpha=bytes((0, 255, 255))))
    colors = {CLEAR: bytes(4), INK: bytes(ink + (255,)), DARK: bytes(SHADOW + (255,))}
    dots = b''.join(b''.join([colors[dot] * STRETCH for dot in row]) * STRETCH for row in rows)
    files.write_bytes(grid, png.encode(WIDTH * STRETCH, HEIGHT * STRETCH, dots, png.RGBA))
    files.write_text(note, title)
