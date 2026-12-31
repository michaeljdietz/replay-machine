"""The pictures of the favorites menu: the kit's small ones, resized once and then kept, ready for the screen.

The kinds: 'tile' = screenshot above logo, 'name' = only the logo, 'shot' = only the screenshot, 'side' = the
screenshot, dimmed.
"""
import os
import sys
import zlib

import colors
import files
import library
import paths
import png
import scaling

KEEP = paths.MENU + '/simple'
# Part of the names of the kept files. Another number when the pictures are drawn in another way: that makes all of them
# new.
DRAWING = 6
MOST_IN_MEMORY = 150

# Tiles and names come twice, the second time for when they are not selected: this much of their own color is left then.
WITH_LOGO = ('tile', 'name')
DIMMED = 45


def _read_shot(path):
    """(lines with one byte per dot, colors)"""
    head, lines = png.indexed(files.read_bytes(path))
    return lines, head.palette


def _read_logo(path):
    """(lines, colors on black, how much of what is behind it shows through for each of them as a gray)"""
    head, lines = png.indexed(files.read_bytes(path))
    alpha = head.alpha.ljust(256, b'\xff')
    lines = scaling.cropped(lines, alpha) or lines
    on_black = [tuple([value * alpha[i] // 255 for value in color]) for i, color in enumerate(head.palette)]
    return lines, on_black, [(255 - value,) * 3 for value in alpha]


def _resized(lines, palette, width, height, shape=None):
    """Columns of (r, g, b) colors. With a shape (width / height) whatever doesn't fit it is cut off on both sides."""
    old_width, old_height = len(lines[0]), len(lines)
    left = top = 0
    used_width, used_height = old_width, old_height
    if shape is not None:
        if shape > old_width / old_height:
            used_height = old_width / shape
            top = (old_height - used_height) / 2
        else:
            used_width = old_height * shape
            left = (old_width - used_width) / 2
    down = scaling.weights(height, top, used_height)
    done = {}

    def column(x):
        """one old column in its new height, not rounded yet"""
        if x not in done:
            dots = [palette[line[x]] for line in lines]
            done[x] = [tuple([sum([dots[y][c] * share for y, share in near]) for c in (0, 1, 2)]) for near in down]
        return done[x]

    result = []
    for near in scaling.weights(width, left, used_width):
        parts = [(column(x), share) for x, share in near]
        result.append([tuple([int(sum([part[y][c] * share for part, share in parts]) + .5) for c in (0, 1, 2)])
                       for y in range(height)])
    return result


def _fitting(lines, width, height):
    """the biggest size of this picture that fits, not stretched"""
    scale = min(width / len(lines[0]), height / len(lines))
    return max(1, round(len(lines[0]) * scale)), max(1, round(len(lines) * scale))


def _mixed(color, back, percent):
    return tuple([(a * percent + b * (100 - percent)) // 100 for a, b in zip(color, back)])


def _art(kind, name, read):
    try:
        return read(library.art(kind, name))
    except scaling.DAMAGED as error:
        print('simple mode picture:', error, file=sys.stderr)
        return None


class _Drawing:
    """One picture before it is written in the way the screen wants it.

    fine: dots down for each dot across. On the tube they are finer in that direction.
    """

    def __init__(self, name, kind, width, height, fine):
        self.width, self.height, self.fine = width, height, fine
        self.kind = kind
        self.shot, self.logo, self.veil = [], [], []
        self.shot_top = self.logo_top = 0
        shot = _art('shot', name, _read_shot) if kind != 'name' else None
        logo = _art('tile', name, _read_logo) if kind in WITH_LOGO else None
        if kind == 'tile':
            gap = max(5, height // 11)
            logo_height = round((height - 8 - gap) * .32)
            shot_height = height - 8 - gap - logo_height
            if shot:
                self._add_shot(shot, min(width - 10, round(shot_height * 1.25)), shot_height, 4)
            if logo:
                space = (4 + shot_height + gap, logo_height) if shot else (0, height)
                self._add_logo(logo, width - 10, logo_height, *space)
        elif shot:
            self._add_shot(shot, width, height, 0)
        elif logo:
            self._add_logo(logo, width - 8, height - 6, 0, height)

    def _add_shot(self, shot, width, height, top):
        self.shot = _resized(*shot, width, height * self.fine, width / height)
        self.shot_top = top

    def _add_logo(self, logo, most_width, most_height, space_top, space_height):
        """as big as allowed, in the middle of the space"""
        lines, on_black, veil = logo
        width, height = _fitting(lines, most_width, most_height)
        self.logo = _resized(lines, on_black, width, height * self.fine)
        self.veil = _resized(lines, veil, width, height * self.fine)
        self.logo_top = space_top + (space_height - height) // 2

    def _put(self, picture, columns, top):
        """in the middle"""
        for x, column in enumerate(picture, (self.width - len(picture)) // 2):
            columns[x][top * self.fine:top * self.fine + len(column)] = column

    def columns(self, selected):
        back = colors.SELECTED_TILE if selected and self.kind in WITH_LOGO else colors.BACKGROUND
        columns = [[back] * (self.height * self.fine) for _ in range(self.width)]
        shot = self.shot
        if not selected or self.kind == 'side':
            dimmed = {color: _mixed(color, back, DIMMED) for color in {color for column in shot for color in column}}
            shot = [[dimmed[color] for color in column] for column in shot]
        self._put(shot, columns, self.shot_top)
        if self.logo:
            logo = [[tuple([min(255, value + behind * through[0] // 255) for value, behind in zip(color, back)])
                     for color, through in zip(*pair)] for pair in zip(self.logo, self.veil)]
            self._put(logo, columns, self.logo_top)
        return columns


class GamePictures:
    """Makes the pictures for one screen, and keeps them on the card and the latest in memory."""

    def __init__(self, screen):
        self._screen = screen
        self._memory = {}

    def get(self, name, kind, width, height):
        """The picture of a game in one size, as columns for Canvas.blit(): (selected, not selected)."""
        key = self._key(name, kind, width, height)
        if key not in self._memory:
            if len(self._memory) > MOST_IN_MEMORY:
                self._memory.clear()
            self._memory[key] = self._load(key, name, kind, width, height)
        return self._memory[key]

    def _key(self, name, kind, width, height):
        """the name of the file it is kept in: a new one for everything that makes it look different"""
        screen = self._screen
        key = '%s-%s-%dx%d-%d%d%d-%d' % (name, kind, width, height, screen.scale, screen.bytes_per_dot,
                                         round(screen.brightness * 100), DRAWING)
        for path in (library.art('shot', name), library.art('tile', name)):
            if path.startswith(library.OWN):
                key += '-%d' % os.path.getmtime(path)
        return key

    def _load(self, key, name, kind, width, height):
        size = height * self._screen.step
        count = 2 * width if kind in WITH_LOGO else width
        path = KEEP + '/' + key
        try:
            data = zlib.decompress(files.read_bytes(path))
        except (OSError, zlib.error):
            data = b''
        if len(data) != size * count:
            data = self._draw(name, kind, width, height)
            try:
                os.makedirs(KEEP, exist_ok=True)
                files.write_bytes(path, zlib.compress(data, 1))
            except OSError:
                # The card is full. Then it is drawn again the next time.
                pass
        strips = [data[i * size:(i + 1) * size] for i in range(count)]
        return strips[:width], strips[-width:]

    def _draw(self, name, kind, width, height):
        fine = 2 if self._screen.scale > 1 else 1
        drawing = _Drawing(name, kind, width, height, fine)
        columns = drawing.columns(True)
        if kind in WITH_LOGO:
            columns += drawing.columns(False)
        data = b''.join([self._encoded(column, height * self._screen.scale) for column in columns])
        self._screen.forget_colors()
        return data

    def _encoded(self, column, size):
        """a column of colors, stretched to `size` dots of the screen's memory"""
        encode = self._screen.encode
        times, rest = divmod(size, len(column))
        if rest:
            return b''.join([encode(column[i * len(column) // size]) for i in range(size)])
        return b''.join([encode(color) * times for color in column])
