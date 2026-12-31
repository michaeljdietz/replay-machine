"""The pictures of screens that burned in: where they are, which way up they go, and reading them.

They come from the kit (burnin/GAME-N.png, with what is known about the game in burnin/GAME.json) and from the network
folder burn-in, where any .png can be put. A picture that was read is a list of lines of (r, g, b), None = a dark dot.
"""
import glob
import json
import os
import re
import struct
import zlib

import files
import paths
import png

GAME_WIDTH, GAME_HEIGHT = 224, 288                      # the dots of most upright games
TUBE_WIDTH, TUBE_HEIGHT = 240, 320                      # what an upright screen shows
DARK = 70                                               # a dot whose brightest color is below this doesn't burn in
COLOR_STEP = 36                                         # colors closer than this are taken for the same
MOST_DOTS = 12000000

KIT_PICTURES = paths.KIT + '/burnin'
OWN_PICTURES = paths.BURN_PICTURES
TURNED = paths.SHARE + '/cab-burn-turned.json'          # which way up the pictures in the network folder go
TURNS_OF_GAMES = KIT_PICTURES + '/turns.txt'            # how the boards of the games were built in

# what can go wrong with a picture that is missing or damaged
UNREADABLE = (OSError, ValueError, LookupError, struct.error, zlib.error)


def turns_to_stand(path, width, height):
    """How many quarter turns it takes until a picture stands up.

    Pictures taken in a game (GAME-261228-115310.png) lie the way its board was built.
    """
    taken = re.match(r'(.+)-\d{6}-\d{6}\.png$', os.path.basename(path))
    turns = files.read_json(TURNS_OF_GAMES) if taken else None
    if turns is not None:
        return turns.get(taken.group(1), 0)
    return 1 if width > height else 0


def _header(data):
    """What the picture says about itself, if it is a kind that can be read."""
    if not data.startswith(png.SIGNATURE):
        raise png.Unsupported('not a png')
    head = png.Header(data)
    packed = head.depth in (1, 2, 4) and head.color in (png.GRAY, png.PALETTE)
    if head.interlace or not (packed or head.depth in (8, 16)) or head.width * head.height > MOST_DOTS:
        raise png.Unsupported('this kind of png')
    return head


def _unpacked(line, head):
    """One byte per dot, from a line that has several dots in a byte."""
    depth = head.depth
    most = (1 << depth) - 1
    dots = [line[x * depth // 8] >> 8 - depth - x * depth % 8 & most for x in range(head.width)]
    return dots if head.color == png.PALETTE else [value * 255 // most for value in dots]


def _dot_reader(head):
    """A function that gives the color at one place of a line."""
    channel = head.depth // 8                           # with 16 bits, the first byte is enough

    def gray(line, place):
        return (line[place],) * 3

    def color(line, place):
        return line[place], line[place + channel], line[place + 2 * channel]

    def from_palette(line, place):
        return head.palette[line[place]]

    return {png.GRAY: gray, png.GRAY_ALPHA: gray, png.PALETTE: from_palette}.get(head.color, color)


def _middles(dots, size):
    """The dots that a picture `size` dots long takes from one that has `dots`."""
    return [(2 * i + 1) * dots // (2 * size) for i in range(size)]


def read_picture(path, turned=0, size=None):
    """Any ordinary .png as lines of (r, g, b), as big as a game or of another (width, height).

    A picture that lies on its side, straight from an upright game, is stood up. turned: quarter turns more
    """
    width, height = size or (GAME_WIDTH, GAME_HEIGHT)
    head = _header(files.read_bytes(path))
    turns = (turned + turns_to_stand(path, head.width, head.height)) % 4
    on_side = turns % 2
    lines_at = _middles(head.height, width if on_side else height)
    dots_at = _middles(head.width, height if on_side else width)
    if turns in (1, 2):
        lines_at = [head.height - 1 - y for y in lines_at]
    if turns in (2, 3):
        dots_at = [head.width - 1 - x for x in dots_at]
    wanted = set(lines_at)
    lines = {y: _unpacked(line, head) if head.depth < 8 else line
             for y, line in enumerate(png.unfiltered_lines(head)) if y in wanted}
    step = png.CHANNELS[head.color] * max(1, head.depth // 8)
    places = [x * step for x in dots_at]
    dot = _dot_reader(head)
    if on_side:
        return [[dot(lines[y], place) for y in lines_at] for place in places]
    return [[dot(lines[y], place) for place in places] for y in lines_at]


def read_game_picture(path, turned=0):
    """A picture at the game's own size, dark dots off, and nearly equal colors made equal."""
    def simplified(color):
        if max(color) < DARK:
            return None
        return tuple([min(255, (value + COLOR_STEP // 2) // COLOR_STEP * COLOR_STEP) for value in color])

    return [[simplified(color) for color in line] for line in read_picture(path, turned)]


def _all_turns():
    turns = files.read_json(TURNED)
    return turns if isinstance(turns, dict) else {}


def is_own(path):
    """Is this one of the pictures in the network folder?"""
    return path.startswith(OWN_PICTURES)


def turns_of(path):
    """How many quarter turns somebody gave this picture."""
    turns = _all_turns().get(os.path.basename(path), 0)
    return turns if isinstance(turns, int) else 0


def set_turns(path, turns):
    all_turns = _all_turns()
    all_turns[os.path.basename(path)] = turns % 4
    files.write_json(TURNED, all_turns)


def first_place(path, turned=0):
    """Where a picture goes at first: [left, top, width, height] on an upright screen.

    It gets the size the game has there, in the middle. A wide game fills the width, 4:3.
    """
    width, height = png.size(files.read_bytes(path))
    if ((width > height) + turned) % 2:
        width, height = height, width
    if width > height:
        width, height = TUBE_WIDTH, TUBE_WIDTH * 3 // 4
    scale = min(1, TUBE_WIDTH / width, TUBE_HEIGHT / height)
    width, height = width * scale, height * scale
    return [round((TUBE_WIDTH - width) / 2, 1), round((TUBE_HEIGHT - height) / 2, 1),
            round(width, 1), round(height, 1)]


def available():
    """[(name, path, info)]: the pictures in the network folder, the newest first, then those of the kit.

    info is what the kit knows about the game, None for the owner's pictures: `game`, its name, `place`, where its
    picture is on the screen, `cell`, the size of its letters, and `digits`, what they look like.
    """
    own = sorted(glob.glob(OWN_PICTURES + '/*.png') + glob.glob(OWN_PICTURES + '/*.PNG'),
                 key=os.path.getmtime, reverse=True)
    pictures = [(os.path.basename(path)[:-len('.png')], path, None) for path in own]
    for info_path in sorted(glob.glob(KIT_PICTURES + '/*.json')):
        try:
            with open(info_path, encoding='utf-8') as file:
                info = json.load(file)
        except ValueError:
            continue
        pictures += [(info['game'], path, info) for path in sorted(glob.glob(info_path[:-len('.json')] + '-*.png'))]
    return pictures
