"""The layers of the burn-in fix, the pattern they make together, and the files both are kept in.

A layer is a screen that burned in: the built-in one, or a picture of any game. It is a dictionary, saved in
cab-burn-own.json just like this:
name    what the settings call it
file    the picture it was made from. BUILT_IN for the fix that came with the kit, '' if nobody knows any more
turned  how many quarter turns the picture needed (not in every layer)
on      1 or 0
place   [left, top, width, height] on the upright screen, 240 x 320. It can lie between two dots
pieces  see burnin_pieces.py

Where two layers darken the same spot the deeper one counts, they don't add up. While a pattern is being made it is a
list with the 240 lines of the tube, b'' = nothing on that line. The finished one is in cab-burn-own.z.
"""
import collections
import functools
import os
import sys
import zlib

import burn
import files
import paths
from burnin_pictures import GAME_HEIGHT, GAME_WIDTH
from burnin_pieces import COLOR, FULL, KEEP, LOSS, MOST_LOSS, NAME, RUNS, box_of

BUILT_IN = '*'
STORE = paths.SHARE + '/cab-burn-own.json'
SWITCHED_OFF = burn.OWN_PATTERN + '.off'                # how older versions kept a fix that was off

Part = collections.namedtuple('Part', 'name left top right bottom')


def _built_in_parts():
    """Name and place of the parts of a pattern that came with a kit made for one cabinet."""
    return [Part(*part) for part in files.read_json(paths.KIT + '/burnin/parts.json', [])]


PARTS = _built_in_parts()


@functools.lru_cache(maxsize=1)
def built_in_pattern():
    """The fix this kit came with, as lines of the tube."""
    pattern = burn.kit_pattern()
    return [pattern[start:start + burn.WIDTH] for start in range(0, len(pattern), burn.WIDTH)]


def built_in_line(x, top, bottom):
    """What the built-in pattern has in one column of the upright screen, between these two lines."""
    return built_in_pattern()[burn.HEIGHT - 1 - x][burn.DOTS_PER_DOT * top:burn.DOTS_PER_DOT * bottom]


@functools.lru_cache(maxsize=None)
def _loss_of(part):
    """How much light this part of the built-in pattern has lost, in %."""
    deepest = max(max(built_in_line(x, part.top, part.bottom)) for x in range(part.left, part.right))
    return deepest * MOST_LOSS / 255


def built_in_layer(right=0, down=0, strength=burn.USUAL_STRENGTH):
    pieces = []
    for part in PARTS:
        loss = _loss_of(part) * (strength or burn.USUAL_STRENGTH) / burn.USUAL_STRENGTH
        edges = [(y, part.left, part.right, FULL) for y in (part.top, part.bottom - 1)]     # enough for its box
        pieces.append({RUNS: edges, COLOR: (255, 255, 255), KEEP: 1,
                       LOSS: round(max(1., min(float(MOST_LOSS), loss)), 1), NAME: part.name})
    return {'name': 'BUILT IN', 'file': BUILT_IN, 'on': int(strength > 0),
            'place': [right, down, burn.UPRIGHT_WIDTH, burn.UPRIGHT_HEIGHT], 'pieces': pieces}


def is_built_in(layer):
    return layer['file'] == BUILT_IN


def kept(layer):
    """The pieces that weren't dropped."""
    return [piece for piece in layer['pieces'] if piece[KEEP]]


def box_on_screen(layer, piece):
    """(left, top, right, bottom) of a piece on the upright screen"""
    left, top, right, bottom = box_of(piece)
    x, y, width, height = layer['place']
    if is_built_in(layer):
        across, down = width / burn.UPRIGHT_WIDTH, height / burn.UPRIGHT_HEIGHT
    else:
        across, down = width / GAME_WIDTH, height / GAME_HEIGHT
    return round(x + left * across), round(y + top * down), round(x + right * across), round(y + bottom * down)


# ---- the pattern

def _built_in_lines(layer, factor):
    """The parts of the built-in pattern, each as strong and all as far from their old place as the layer says."""
    right = int(round(layer['place'][0]))
    down = int(round(layer['place'][1] * burn.DOTS_PER_DOT))
    lines = [b''] * burn.HEIGHT
    for part, piece in zip(PARTS, layer['pieces']):
        if not piece[LOSS] or not piece[KEEP]:
            continue
        scale = piece[LOSS] * factor / _loss_of(part)
        scaled = bytes([min(255, int(value * scale + .5)) for value in range(256)])
        for x in range(part.left, part.right):
            number = burn.HEIGHT - 1 - x - right
            worn = built_in_line(x, part.top, part.bottom).translate(scaled)
            if not 0 <= number < burn.HEIGHT or not any(worn):
                continue
            start = burn.DOTS_PER_DOT * part.top + down
            if start < 0:
                worn, start = worn[-start:], 0
            worn = worn[:burn.WIDTH - start]
            line = bytearray(lines[number] or bytes(burn.WIDTH))
            line[start:start + len(worn)] = worn
            lines[number] = bytes(line)
    return lines


def _worn_columns(pieces, factor):
    """{column of the game's picture: how worn each of its dots is}. Of two pieces on one dot the deeper one counts"""
    columns = {}
    for piece in pieces:
        if not piece[KEEP] or not piece[LOSS]:
            continue
        for y, start, end, share in piece[RUNS]:
            worn = min(255., piece[LOSS] * factor * share / 100 / MOST_LOSS * 255)
            for x in range(start, end):
                column = columns.get(x)
                if column is None:
                    column = columns[x] = [0] * GAME_HEIGHT
                if worn > column[y]:
                    column[y] = worn
    return columns


def _picture_lines(layer, factor):
    """The pieces of a game's picture, stretched to their place on the tube."""
    left, top, width, height = layer['place']
    columns = _worn_columns(layer['pieces'], factor)
    edges = [max(0, min(burn.WIDTH, round(burn.DOTS_PER_DOT * (top + y * height / GAME_HEIGHT))))
             for y in range(GAME_HEIGHT + 1)]
    lengths = [end - start for start, end in zip(edges, edges[1:])]
    lines = []
    for x in range(burn.HEIGHT - 1, -1, -1):
        # a line of the tube can lie between two dots of the game: it gets a part of both
        start, end = (x - left) * GAME_WIDTH / width, (x + 1 - left) * GAME_WIDTH / width
        parts = [(columns[i], (min(end, i + 1) - max(start, i)) / (end - start))
                 for i in range(int(start // 1), int(end // 1) + 1)
                 if i in columns and min(end, i + 1) > max(start, i)]
        if not parts:
            lines.append(b'')
            continue
        if len(parts) == 1:
            column, part = parts[0]
            worn = [int(value * part + .5) for value in column]
        else:
            worn = [int(sum(values) + .5) for values in zip(*[[value * part for value in column]
                                                              for column, part in parts])]
        line = bytes(edges[0]) + b''.join([bytes((value,)) * length for value, length in zip(worn, lengths)])
        lines.append(line.ljust(burn.WIDTH, b'\0') if any(line) else b'')
    return lines


def lines_of(layer, factor=1.):
    """One layer as lines of the tube, `factor` times as strong as it is."""
    return _built_in_lines(layer, factor) if is_built_in(layer) else _picture_lines(layer, factor)


def deeper(lines, others):
    """Two patterns on top of each other."""
    return [bytes(map(max, line, other)) if line and other else line or other for line, other in zip(lines, others)]


def together(layers, but=None):
    """All layers that are on, except this one."""
    lines = [b''] * burn.HEIGHT
    for layer in layers:
        if layer['on'] and layer is not but:
            lines = deeper(lines, lines_of(layer))
    return lines


def pattern_of(lines):
    """The way burn.py wants it: all lines in one, without gaps."""
    return b''.join(line or bytes(burn.WIDTH) for line in lines)


# ---- the files

def _restored(pieces):
    """JSON has no tuples."""
    return [dict(piece, **{RUNS: [tuple(run) for run in piece[RUNS]], COLOR: tuple(piece[COLOR])}) for piece in pieces]


def _saved_layers(stored):
    """What is in the file, without what doesn't fit this kit. None: start over"""
    layers = [dict(layer, on=int(bool(layer['on'])), place=[float(value) for value in layer['place']],
                   pieces=_restored(layer['pieces']))
              for layer in stored['layers'] if layer['pieces']]
    layers = [layer for layer in layers if not is_built_in(layer) or len(layer['pieces']) == len(PARTS)]
    return layers if not PARTS or any(is_built_in(layer) for layer in layers) else None


def _layers_from_pieces(stored):
    """Version 54 and older had one set of pieces, with the built-in fix under it or instead of it."""
    in_use = os.path.exists(burn.OWN_PATTERN)
    under = built_in_layer(0, 0, int(stored.get('base', 0))) if in_use else built_in_layer(*burn.load_settings())
    return [under, {'name': 'YOUR SCREENS', 'file': '', 'on': int(in_use),
                    'place': [float(value) for value in stored['place']], 'pieces': _restored(stored['pieces'])}]


def load_layers():
    """The layers of this cabinet."""
    stored = files.read_json(STORE)
    if not isinstance(stored, dict):
        stored = {}
    layers = None
    try:
        if 'layers' in stored:
            layers = _saved_layers(stored)
        elif stored.get('pieces'):
            layers = _layers_from_pieces(stored)
    except (KeyError, TypeError, ValueError, IndexError) as error:
        print('burn-in fix not read:', repr(error), file=sys.stderr)
    if layers is not None:
        return layers
    if not PARTS:
        return []                                       # nothing came with this kit: the owner adds the first screen
    if os.path.exists(burn.OWN_PATTERN):
        base = stored.get('base')
        return [built_in_layer(0, 0, base if isinstance(base, int) and base else burn.USUAL_STRENGTH)]
    right, down, strength = burn.load_settings()
    return [dict(built_in_layer(right, down, strength), on=1)]


def save_layers(layers):
    """False = it didn't work"""
    try:
        files.write_json(STORE, {'layers': layers})
        return True
    except OSError as error:
        print('burn-in fix not saved:', error, file=sys.stderr)
        return False


def finish(layers, on):
    """Makes the pattern that the games and menus use. False = it didn't work"""
    if not save_layers(layers):
        return False
    try:
        files.write_bytes(burn.OWN_PATTERN, zlib.compress(pattern_of(together(layers)), 6))
        burn.save_settings(0, 0, burn.USUAL_STRENGTH if on else 0)
        if os.path.exists(SWITCHED_OFF):
            os.remove(SWITCHED_OFF)
        return True
    except OSError as error:
        print('burn-in fix not saved:', error, file=sys.stderr)
        return False
