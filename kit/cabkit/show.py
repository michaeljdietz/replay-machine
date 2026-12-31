#!/usr/bin/env python3
"""Upright messages on the cabinet's screen.

show.py ROTATE "LINE" "red:LINE" ...   the first line is the big one, a color can stand in front of a line, and
                                       {fav} becomes a picture of the button with that job
"""
import sys

import colors
import files
import framebuffer
import glyphs
import paths

WIDTH, HEIGHT = 240, 320
COL = colors.WORDS
STRIPES_TOP = 96
TEXT_TOP = 126
# How wide a line can get before it is written smaller.
ROOM = 224
USUAL_BRIGHTNESS = .7


def level():
    """How bright everything is drawn, 0.4 to 1: the same as the games (Settings > Display).

    Bright signals smear on some monitors.
    """
    percent = files.read_numbers(paths.SHARE + '/cab-picture.txt', 1)
    return max(40, min(100, percent[0])) / 100 if percent else USUAL_BRIGHTNESS


def _paint(pixels, picture, top, scale, color):
    """a picture from glyphs.py, in the middle and `scale` times as big"""
    left = (WIDTH - len(picture[0]) * scale) // 2
    for y, row in enumerate(picture):
        for x, dot in enumerate(row):
            if not dot:
                continue
            dots = [color if dot == glyphs.INK else tuple(dot)] * scale
            for line in range(top + y * scale, top + (y + 1) * scale):
                at = line * WIDTH + left + x * scale
                if at >= 0 and at + scale <= WIDTH * HEIGHT:
                    pixels[at:at + scale] = dots


def _split_color(line, usual):
    """'red:LINE' as (color, 'LINE')"""
    name, colon, text = line.partition(':')
    return (COL[name], text) if colon and name in COL else (usual, line)


def draw(rotation, lines):
    """a whole screen with these lines"""
    pixels = [colors.BACKGROUND] * (WIDTH * HEIGHT)
    for i, color in enumerate(colors.STRIPES):
        top = STRIPES_TOP + 3 * i
        pixels[top * WIDTH:(top + 3) * WIDTH] = [color] * (3 * WIDTH)
    top = TEXT_TOP
    for i, line in enumerate(lines):
        color, text = _split_color(line, COL['white' if i else 'orange'])
        if '{' in text:
            import controls  # only here: most messages of the start-up script have no buttons in them
            picture = glyphs.rich(text, controls.load())
            width = len(picture[0])
            scale = 3 if width < 40 else max(1, min(2, ROOM // width))
            gap = 6
        else:
            picture = glyphs.words(text.upper())
            scale = max(1, min(2 if i else 4, ROOM // max(1, len(picture[0]))))
            gap = 10
        _paint(pixels, picture, top, scale, color)
        top += len(picture) * scale + gap
    push(rotation, pixels)


def push(rotation, pixels, raw=False):
    """Puts a picture of WIDTH x HEIGHT colors on the screen. raw = as bright as it is, not as bright as the games."""
    screen = framebuffer.Geometry()
    brightness = 1 if raw else level()

    def encoded(color):
        if brightness != 1:
            color = [int(value * brightness + .5) for value in color]
        return screen.encode(color)

    dots = {color: encoded(color) for color in set(pixels)}
    if screen.width % HEIGHT == 0:
        times = screen.width // HEIGHT
        dots = {color: dot * times for color, dot in dots.items()}

        def line_of(column):
            return b''.join(map(dots.__getitem__, column))
    else:
        repeats = [(y + 1) * screen.width // HEIGHT - y * screen.width // HEIGHT for y in range(HEIGHT)]

        def line_of(column):
            return b''.join([dots[color] * times for color, times in zip(column, repeats)])

    memory = bytearray(screen.stride * screen.height)
    last = line = None
    for y in range(screen.height):
        # The tube lies on its side, so one of its lines is one column of the picture.
        x = y * WIDTH // screen.height
        column = pixels[x::WIDTH][::-1] if rotation == 1 else pixels[WIDTH - 1 - x::WIDTH]
        if column != last:
            line = line_of(column)
            last = column
        memory[y * screen.stride:y * screen.stride + len(line)] = line
    # All of it at once: line by line one could watch it being drawn from one side to the other.
    with open(paths.FRAMEBUFFER, 'r+b') as file:
        file.write(memory)


def main():
    try:
        draw(3 if sys.argv[1] == '3' else 1, sys.argv[2:])
    except (OSError, ValueError) as error:  # no screen, or one of a kind that nobody has seen yet
        print('show:', error, file=sys.stderr)


if __name__ == '__main__':
    main()
