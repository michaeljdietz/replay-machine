"""The logos in the menu's grid, at exactly the dots they are shown at.

The cabinet's own come ready-made (art/small). This makes the same from a logo of the owner: WIDTH dots across, each
stored STRETCH times so that the shape is right, and STRETCH dots down for each line of the screen.
"""
import os
import sys

import files
import lettering
import library
import paths
import png
import scaling

WIDTH, HEIGHT = 66, 88
STRETCH = 4
MOST_DOTS = 400000
GAMMA = 2.2
KEEP = paths.MENU + '/small'

# Mixed with the background a logo gets a dark, soft edge. So what is mostly see-through goes, and the rest gets solid.
EDGE_START, EDGE_LENGTH = .18, .5


def _read(path):
    """Rows of (red, green, blue, solid), without the empty edges.

    The colors are amounts of light, not the numbers in the file: only those can be averaged. They are already
    multiplied by how solid the dot is.
    """
    head, lines = png.indexed(files.read_bytes(path), MOST_DOTS)
    alpha = head.alpha.ljust(256, b'\xff')
    lines = scaling.cropped(lines, alpha)
    if not lines:
        raise ValueError('empty picture ' + path)
    light = [(value / 255.) ** GAMMA for value in range(256)]
    dots = [tuple([light[value] * alpha[i] / 255 for value in color]) + (alpha[i] / 255.,)
            for i, color in enumerate(head.palette)]
    return [[dots[value] for value in line] for line in lines]


def _stored(dot):
    """the average of some dots as the four bytes of the file"""
    solid = min(1., max(0., (dot[3] - EDGE_START) / EDGE_LENGTH))
    color = [min(255, int((light / max(dot[3], .001)) ** (1 / GAMMA) * 255 + .5)) for light in dot[:3]]
    return bytes(color + [int(solid * 255 + .5)])


def make(source, target):
    picture = _read(source)
    old_height, old_width = len(picture), len(picture[0])
    scale = min(WIDTH / old_width, HEIGHT / STRETCH / old_height)
    width = max(1, round(old_width * scale))
    height = max(1, round(old_height * scale * STRETCH))
    across = scaling.weights(width, 0, old_width)
    down = scaling.weights(height, 0, old_height)
    narrow = [[tuple([sum([row[x][c] * share for x, share in near]) for c in range(4)]) for near in across]
              for row in picture]

    left, top = (WIDTH - width) // 2, (HEIGHT - height) // 2
    nothing = bytes(4 * STRETCH)
    pixels = bytearray()
    for y in range(HEIGHT):
        if not top <= y < top + height:
            pixels += nothing * WIDTH
            continue
        near = down[y - top]
        pixels += nothing * left
        for x in range(width):
            dot = [sum([narrow[j][x][c] * share for j, share in near]) for c in range(4)]
            pixels += _stored(dot) * STRETCH
        pixels += nothing * (WIDTH - width - left)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    files.write_bytes(target, png.encode(WIDTH * STRETCH, HEIGHT, pixels, png.RGBA))


def _own(path, name):
    """The small one of the owner's logo, made if it isn't there yet. The logo itself if that doesn't work."""
    try:
        target = '%s/%s.%d.png' % (KEEP, name, os.path.getmtime(path))
        if not os.path.exists(target):
            make(path, target)
            for other in os.listdir(KEEP):
                if other.rsplit('.', 2)[0] == name and KEEP + '/' + other != target:
                    os.unlink(KEEP + '/' + other)
        return target
    except scaling.DAMAGED as error:
        print('logo', name, 'not made smaller:', repr(error), file=sys.stderr)
        return path


def _is_own(path):
    return path.startswith(library.OWN)


def logo(name, title):
    """A game's picture for the grid: the cabinet's own, one made from the owner's logo, or its title in letters."""
    path = library.art('tile', name)
    if _is_own(path):
        return _own(path, name)
    ready = '%s/art/small/%s.png' % (paths.KIT, name)
    if os.path.exists(ready):
        return ready
    if path != lettering.picture(name):
        return path
    try:
        lettering.make(name, title)
    except OSError as error:                # the card is full
        print('logo', name, 'not drawn:', error, file=sys.stderr)
    return lettering.in_grid(name)


def cat(path):
    """the same for the lettering of a category"""
    name = os.path.basename(path)[:-4]
    if _is_own(path):
        return _own(path, 'cat.' + name)
    ready = '%s/art/cat/small/%s.png' % (paths.KIT, name)
    return ready if path.startswith(paths.KIT + '/art/cat/') and os.path.exists(ready) else path
