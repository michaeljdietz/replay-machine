"""Everything that shows which button does what and has to be drawn again when a button gets another job:
the menu's hints, the menu's own key list, and the pictures around the games.
"""
import os
import re
import shutil
import sys

import colors
import controls
import files
import glyphs
import hints
import lock
import paths
import png

# ---- the hints in the menu: narrow strips that the menu's theme puts at the top or the bottom
HINT_WIDTH, HINT_HEIGHT, HINT_ROOM = 240, 16, 232
MENU_HINTS = {
    'next': [('play', 'NEXT')],
    'done': [('play', 'DONE')],
    'open': [('play', 'OPEN'), ('S+settings', 'SETTINGS'), ('S+show', 'GROUP')],
    'openback': [('play', 'OPEN'), ('back', 'BACK')],
    'play': [('play', 'PLAY'), ('back', 'BACK'), ('fav', 'FAVORITE'), ('S+setup', 'SETUP'), ('S+sort', 'SORT')],
    'fine': [('play', 'PLAY'), ('back', 'BACK'), ('fav', 'PLAYS FINE')],
}
# The theme's names for three of the menu's keys, and the jobs of the buttons that send them.
MENU_KEY_JOBS = (('a', 'play'), ('b', 'back'), ('y', 'fav'))


def _solid(color):
    """a color as four bytes, not see-through"""
    return bytes(color) + b'\xff'


def _useful(control, jobs, favorites_locked):
    """Does this control do anything on this cabinet?"""
    if control == 'fav':
        return not favorites_locked
    return not (control.startswith('S+') and jobs[control[2:]] == controls.NONE)


def _one_line(items, jobs):
    """The hints on one line. If they don't fit, the first to go is the way back, which everybody finds."""
    while True:
        block = hints.lay(items, jobs, HINT_ROOM)
        if len(block) <= glyphs.LINE_HEIGHT:
            return block
        without_back = [item for item in items if item[0] != 'back']
        items = without_back if len(without_back) < len(items) else items[:-1]


def draw_menu_hints(jobs):
    favorites_locked = lock.load()['fav'] == lock.SHUT
    for name, items in MENU_HINTS.items():
        block = _one_line([item for item in items if _useful(item[0], jobs, favorites_locked)], jobs)
        left = (HINT_WIDTH - len(block[0])) // 2
        pixels = bytearray(HINT_WIDTH * HINT_HEIGHT * 4)
        for y, row in enumerate(block):
            for x, dot in enumerate(row, left):
                if dot:
                    at = (y * HINT_WIDTH + x) * 4
                    pixels[at:at + 4] = _solid(controls.INK if dot == glyphs.INK else dot)
        files.write_bytes('%s/theme/art/hint-%s.png' % (paths.KIT, name),
                          png.encode(HINT_WIDTH, HINT_HEIGHT, pixels, png.RGBA))


def set_menu_keys(jobs):
    """Writes the menu's own key list."""
    with open(paths.KIT + '/es_input.cfg') as file:
        text = file.read()
    for name, job in MENU_KEY_JOBS:
        text = re.sub(r'(name="%s" type="key" id=")\d+' % name, r'\g<1>%d' % controls.MENU_KEYS[jobs[job]], text)
    if os.path.isdir(paths.EMULATIONSTATION):
        files.write_text(paths.EMULATIONSTATION + '/es_input.cfg', text)


# ---- the bars above and below a game that lies on its side. What each button does in a game is in labels.json.
WIDTH, HEIGHT = 240, 320
GAME_BOTTOM = 257
BAR_HEIGHT = HEIGHT - GAME_BOTTOM
BIG_BUTTON = 13
MARGIN = 12

# The owner's own pictures: GAME.png in the network folder.
OWN_FRAMES = paths.SHARE + '/frames'
# For each game the look it was last drawn with, and the kit's picture if the owner has an own one.
SIGNATURES = paths.KIT + '/framesig'


class Bar:
    """What stands under a game: rows of colors, upright."""

    def __init__(self):
        self.rows = [[colors.BACKGROUND] * WIDTH for _ in range(BAR_HEIGHT)]

    def put(self, picture, left, top):
        for y, row in enumerate(picture, top):
            for x, dot in enumerate(row, left):
                if dot and 0 <= x < WIDTH and 0 <= y < BAR_HEIGHT:
                    self.rows[y][x] = controls.INK if dot == glyphs.INK else dot


def _wrapped(text, room):
    """the text on lines of at most `room` dots"""
    lines = []
    for word in text.split():
        if lines and glyphs.width(lines[-1] + ' ' + word) < room:
            lines[-1] += ' ' + word
        else:
            lines.append(word)
    return lines


def draw_bar(labels, jobs):
    """The buttons with what they do in this game, and below a line how to leave it."""
    bar = Bar()
    count = len(labels)
    room = WIDTH - 2 * MARGIN
    for i, (button, text) in enumerate(labels):
        middle = MARGIN + room * (2 * i + 1) // (2 * count)
        bar.put(glyphs.disc(controls.COLORS[jobs['colors'][button]], BIG_BUTTON), middle - BIG_BUTTON // 2, 5)
        for j, line in enumerate(_wrapped(text, room // count - 4)[:2]):
            bar.put(glyphs.words(line), middle - glyphs.width(line) // 2, 21 + j * glyphs.LETTER_HEIGHT)
    bar.rows[39][16:224] = [colors.LINE] * 208
    items = [('S+exit', 'EXIT')]
    if jobs['coin'] != controls.NONE:
        items.append(('S+coin', 'COIN'))
    block = hints.lay(items, jobs, 208)
    bar.put(block, WIDTH // 2 - len(block[0]) // 2, 43)
    return bar.rows


def _read_frame(path):
    """One of the kit's pictures: 320 x 240, on its side. Rows of four bytes for each dot."""
    head, lines = png.indexed(files.read_bytes(path))
    if (head.width, head.height) != (HEIGHT, WIDTH):
        raise png.Unsupported('not a frame: ' + path)
    alpha = head.alpha.ljust(len(head.palette), b'\xff')
    dots = [bytes(color) + alpha[i:i + 1] for i, color in enumerate(head.palette)]
    return [[dots[value] for value in line] for line in lines]


def _write_frame(path, rows):
    """With a palette if possible, so that it can be read and drawn on again."""
    dots = [dot for row in rows for dot in row]
    palette = list(dict.fromkeys(dots))
    if len(palette) <= 256:
        numbers = {dot: i for i, dot in enumerate(palette)}
        data = png.encode(HEIGHT, WIDTH, bytes(map(numbers.__getitem__, dots)), png.PALETTE,
                          palette=b''.join(dot[:3] for dot in palette), alpha=b''.join(dot[3:] for dot in palette))
    else:
        data = png.encode(HEIGHT, WIDTH, b''.join(dots), png.RGBA)
    files.write_bytes(path, data)


def draw_frame(source, target, labels, jobs, own=None, rotation=3):
    """The kit's picture with fresh buttons. Or the owner's own, upright, with the window for the game left open."""
    rows = _read_frame(source)
    # The picture lies on its side, so one of its rows is one column of what the player sees.
    columns = rows[::-1] if rotation == 3 else rows
    first, step = (0, 1) if rotation == 3 else (HEIGHT - 1, -1)
    if own:
        import burnin_pictures  # slow to load, and few cabinets have pictures of their own
        picture = burnin_pictures.read_picture(own, size=(WIDTH, HEIGHT))
        for x, column in enumerate(columns):
            for y in range(HEIGHT):
                at = first + step * y
                if column[at][3] > 40:
                    column[at] = _solid(picture[y][x])
    else:
        bar = draw_bar(labels, jobs)
        for x, column in enumerate(columns):
            for y in range(BAR_HEIGHT):
                column[first + step * (GAME_BOTTOM + y)] = _solid(bar[y][x])
    _write_frame(target, rows)


def _signature(jobs, own):
    """What decides how the picture around a game looks. Kept in a file: an update must not change how it is written."""
    changed = int(os.path.getmtime(own)) if own else None
    return '%s %s %s %s' % (' '.join(jobs['colors']), jobs['exit'], jobs['coin'], changed)


def _own_frame(game):
    for ending in ('png', 'PNG'):
        path = '%s/%s.%s' % (OWN_FRAMES, game, ending)
        if os.path.exists(path):
            return path
    return None


def _refresh_frame(game, path, labels, jobs, rotation):
    """Draws the picture around one game again if its look has changed. True = drawn"""
    own = _own_frame(game)
    signature = _signature(jobs, own)
    signature_file = '%s/%s' % (SIGNATURES, game)
    if signature == files.read_text(signature_file, _signature(controls.FIRST, None)) or not os.path.exists(path):
        return False
    original = signature_file + '.png'
    if own and not os.path.exists(original):
        # The kit's picture, for when the owner takes the own one away again.
        shutil.copy(path, original)
    source = original if os.path.exists(original) else path
    try:
        draw_frame(source, path, labels, jobs, own, rotation)
    except Exception as error:  # anything can be in the owner's file
        if not own:
            raise
        print('own frame not used:', own, error, file=sys.stderr)
        draw_frame(source, path, labels, jobs, None, rotation)
    files.write_text(signature_file, signature)
    return True


def draw_frames(jobs, rotation=3):
    """The pictures around all games whose look has changed. Returns how many. Takes a minute or two on the cabinet."""
    all_labels = files.read_json(paths.KIT + '/labels.json')
    if all_labels is None:
        return 0
    folder = paths.KIT + ('/ov3' if rotation == 3 else '/ov1')
    os.makedirs(SIGNATURES, exist_ok=True)
    count = 0
    for game, labels in sorted(all_labels.items()):
        try:
            count += _refresh_frame(game, '%s/%s.png' % (folder, game), labels, jobs, rotation)
        except Exception as error:  # one damaged picture must not keep the others from being drawn
            print('frame not made:', game, error, file=sys.stderr)
    return count
