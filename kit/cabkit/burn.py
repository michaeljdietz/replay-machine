#!/usr/bin/env python3
"""Evens out a burned-in screen: everything around the worn spots gets a touch darker.

The pattern says how much light every spot of the tube has lost: 240 lines of 1280 dots, one byte each, the way the
tube lies. cab-burn-own.z is the one made on this cabinet (burnin.py). Without it, burn.z counts, if one came with
the kit.

cab-burn2.txt: how far the pattern is moved right and down, and its strength, 5 = as measured.
cab-picture.txt: how bright the games are, in %. Some monitors show everything above about 60% as white, and white
words vanish on light backgrounds.

burn.py ROTATE = write the picture that the games lay over their own
"""
import os
import sys
import zlib

import files
import framebuffer
import paths
import png

WIDTH, HEIGHT = 1280, 240                    # the tube lies on its side
UPRIGHT_WIDTH, UPRIGHT_HEIGHT = 240, 320     # the picture as people see it
DOTS_PER_DOT = WIDTH // UPRIGHT_HEIGHT       # dots of the tube for one upright dot
LOSS_PER_STEP = .24 / 255                    # how much light a spot lost, for each step of the pattern

SETTINGS = paths.SHARE + '/cab-burn2.txt'
MOST_SHIFT, MOST_STRENGTH, USUAL_STRENGTH = 30, 10, 5
BRIGHTNESS = paths.SHARE + '/cab-picture.txt'
LEAST_BRIGHTNESS, MOST_BRIGHTNESS, USUAL_BRIGHTNESS = 40, 100, 70

OWN_PATTERN = paths.SHARE + '/cab-burn-own.z'
KIT_PATTERN = paths.KIT + '/burn.z'
OVERLAY = b'''overlays = 1
overlay0_overlay = "cab-burn.png"
overlay0_full_screen = true
overlay0_normalized = true
overlay0_descs = 0
'''
LIGHT_SKY = (176, 180, 240)


def _between(low, value, high):
    return max(low, min(high, value))


def load_settings():
    """(dots to the right, dots down, strength)"""
    try:
        right, down, strength = [int(word) for word in files.read_text(SETTINGS).split()[:3]]
    except ValueError:
        return 0, 0, USUAL_STRENGTH
    return (_between(-MOST_SHIFT, right, MOST_SHIFT), _between(-MOST_SHIFT, down, MOST_SHIFT),
            _between(0, strength, MOST_STRENGTH))


def save_settings(right, down, strength):
    try:
        files.write_numbers(SETTINGS, right, down, strength)
    except OSError as error:
        print('burn-in not saved:', error)


def brightness():
    """How bright the games are, in %."""
    try:
        percent = int(files.read_text(BRIGHTNESS).split()[0])
    except (ValueError, IndexError):
        return USUAL_BRIGHTNESS
    return _between(LEAST_BRIGHTNESS, percent, MOST_BRIGHTNESS)


def set_brightness(percent):
    try:
        files.write_numbers(BRIGHTNESS, percent)
    except OSError as error:
        print('brightness not saved:', error)


def kit_pattern():
    """The pattern that came with the kit."""
    return zlib.decompress(files.read_bytes(KIT_PATTERN))


def _pattern():
    """The pattern to use. A damaged one doesn't count."""
    try:
        own = zlib.decompress(files.read_bytes(OWN_PATTERN))
        if len(own) == WIDTH * HEIGHT:
            return own
    except (OSError, zlib.error):
        pass
    return kit_pattern() if os.path.exists(KIT_PATTERN) else bytes(WIDTH * HEIGHT)


def _tube_lines(pattern, rotate, right=0, down=0):
    """The pattern, moved on the upright screen, as lines of the tube."""
    along = DOTS_PER_DOT * down
    lines = []
    for number in range(right, right + HEIGHT):
        line = pattern[number * WIDTH:(number + 1) * WIDTH] if 0 <= number < HEIGHT else bytes(WIDTH)
        if along > 0:
            line = bytes(along) + line[:WIDTH - along]
        elif along < 0:
            line = line[-along:] + bytes(-along)
        lines.append(line)
    return [line[::-1] for line in reversed(lines)] if rotate == 1 else lines


def _shades(strength):
    """How much darker a dot gets, for each value of the pattern."""
    lost = [value * LOSS_PER_STEP * strength / USUAL_STRENGTH for value in range(256)]
    light = min(brightness() / 100, 1 - lost[-1])       # worn spots get more light, the rest has to leave room for it
    return [1 - light / (1 - loss) for loss in lost]


def make_overlay(rotate):
    """Writes cab-burn.png, black and more or less transparent, and the file that tells RetroArch about it."""
    right, down, strength = load_settings()
    opacity = bytes(int(shade * 255 + .5) for shade in _shades(strength))
    pixels = bytearray(2 * WIDTH * HEIGHT)              # gray, which stays 0, and opacity
    pixels[1::2] = b''.join(_tube_lines(_pattern(), rotate, right, down)).translate(opacity)
    files.write_bytes(paths.SHARE + '/cab-burn.png', png.encode(WIDTH, HEIGHT, pixels, png.GRAY_ALPHA))
    files.write_bytes(paths.SHARE + '/cab-burn.cfg', OVERLAY)


def show_light_page(rotate, pattern, words):
    """A plain light screen with this pattern on it, straight to the display. words: {upright dot: color}"""
    screen = framebuffer.Geometry()
    size, width = screen.bytes_per_dot, screen.width
    sky = [screen.encode([int(value * (1 - shade) + .5) for value in LIGHT_SKY]) for shade in _shades(USUAL_STRENGTH)]
    channels = [bytes(color[i] for color in sky) for i in range(size)]
    lines = []
    for worn in _tube_lines(pattern, rotate):
        if width != WIDTH:
            worn = bytes(worn[x * WIDTH // width] for x in range(width))
        line = bytearray(size * width)
        for i, channel in enumerate(channels):
            line[i::size] = worn.translate(channel)
        lines.append(line)
    for position, color in words.items():
        along, across = divmod(position, UPRIGHT_WIDTH)
        if rotate == 1:
            along = UPRIGHT_HEIGHT - 1 - along
        else:
            across = UPRIGHT_WIDTH - 1 - across
        start, end = along * width // UPRIGHT_HEIGHT, (along + 1) * width // UPRIGHT_HEIGHT
        lines[across][start * size:end * size] = screen.encode(color) * (end - start)
    with open(framebuffer.DEVICE, 'r+b') as display:    # at once, so nobody sees it being drawn
        display.write(b''.join(bytes(line).ljust(screen.stride, b'\0') for line in lines[:screen.height]))


def main():
    make_overlay(1 if sys.argv[1:] == ['1'] else 3)


if __name__ == '__main__':
    main()
