"""Takes the picture of a screen apart into pieces that can be kept or dropped: words, drawings, the walls of a maze.

A piece is a dictionary, saved in cab-burn-own.json just like this, which is why its keys stay short:
RUNS   its dots, as [(line, from, to, share)]: dots `from` up to `to` of this line are burned in, by `share` %
COLOR  the color most of its dots have
KEEP   1 = part of the fix, 0 = dropped
LOSS   how much light the tube has lost there, in %
NAME   what it is called, only in the built-in fix
DIGIT  1 = one digit that was changed by hand
"""
RUNS, COLOR, KEEP, LOSS, NAME, DIGIT = 'r', 'c', 'keep', 's', 'n', 'd'

FULL = 100                                              # share of a dot that was always lit
MOST_LOSS = 24                                          # the deepest wear that can be evened out

WORD_GAP = 5                                            # dots between two letters or words that belong together
WORD_HEIGHT = 9
MAZE_SIZE = 64                                          # bigger than this in both directions is a maze
WALL_SIZE = 17                                          # drawings up to this size (ghosts, lives, fruit) are no walls
WALL_GAP = 18
FIGURE_SIZE, FIGURE_DOTS = 24, 25                       # what touches a wall and may still be a figure
TINY_SIZE, TINY_GAP = 4, 10
CRUMB_DOTS = 12                                         # smaller pieces are dirt, or belong to another one
FEWEST_DOTS_OF_A_COLOR = 6
MOST_PARTS = 90                                         # more than this can't be gone through one by one
ANY_DIGIT = 10                                          # a place where the digits changed all the time


def box_of(piece):
    """(left, top, right, bottom), right and bottom just outside"""
    runs = piece[RUNS]
    return min(run[1] for run in runs), min(run[0] for run in runs), max(run[2] for run in runs), \
        max(run[0] for run in runs) + 1


def _size_of(piece):
    left, top, right, bottom = box_of(piece)
    return right - left, bottom - top


def _count_dots(runs):
    return sum(run[2] - run[1] for run in runs)


def group(runs, reach):
    """Runs that touch, or are at most `reach` dots apart on the same line, belong together. A list for each group"""
    parent = list(range(len(runs)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    lines = {}
    for i, run in enumerate(runs):
        lines.setdefault(run[0], []).append(i)
    for y, line in lines.items():
        line.sort(key=lambda i: runs[i][1])
        for i, following in zip(line, line[1:]):
            if runs[following][1] - runs[i][2] <= reach:
                parent[root(i)] = root(following)
        for i in line:
            for below in lines.get(y + 1, ()):
                if runs[below][1] <= runs[i][2] and runs[i][1] <= runs[below][2]:
                    parent[root(i)] = root(below)
    groups = {}
    for i, run in enumerate(runs):
        groups.setdefault(root(i), []).append(run)
    return sorted(groups.values())


def _runs_of(picture):
    runs = []
    for y, line in enumerate(picture):
        x = 0
        while x < len(line):
            start = x
            while x < len(line) and line[x]:
                x += 1
            if x > start:
                runs.append((y, start, x, FULL))
            else:
                x += 1
    return runs


def color_name(color):
    """The kind of color, roughly. Pieces of one kind can be changed together"""
    red, green, blue = color
    most, least = max(color), min(color)
    if least > most * .8:
        return 'white'
    if red == most and least > most * .5:
        return 'pink'
    if least > most * .55:
        return 'white'
    if red == most and green < most * .45:
        return 'red'
    if red >= most * .8 and green >= most * .45:
        return 'yellow'
    if green == most and blue < most * .7:
        return 'green'
    if blue == most and green < most * .6:
        return 'blue'
    return 'cyan'


def _likely_loss(color):
    """How deep a color wears, as on a tube that was measured: white 16, blue 9, red 1 to 4."""
    red, green, blue = color
    return max(1, min(MOST_LOSS, round(red / 255 * 3 + green / 255 * 4 + blue / 255 * 9)))


def _new_piece(picture, runs, keep=1):
    count = {}
    for y, start, end, _ in runs:
        for color in picture[y][start:end]:
            count[color] = count.get(color, 0) + 1
    color = max(count, key=count.get)
    return {RUNS: runs, COLOR: color, KEEP: keep, LOSS: _likely_loss(color)}


def _by_color(picture, runs, fewest):
    """The runs sorted by kind of color. Kinds with fewer than `fewest` dots go with the biggest one"""
    kinds = {}
    for y, start, end, _ in runs:
        line, x = picture[y], start
        while x < end:
            first, kind = x, color_name(line[x])
            while x < end and color_name(line[x]) == kind:
                x += 1
            kinds.setdefault(kind, []).append((y, first, x, FULL))
    biggest = max(kinds, key=lambda kind: _count_dots(kinds[kind]))
    for kind in [kind for kind in kinds if kind != biggest and _count_dots(kinds[kind]) < fewest]:
        kinds[biggest] = sorted(kinds[biggest] + kinds.pop(kind))
    return list(kinds.values())


def _free_from_walls(picture, runs):
    """The walls of a maze, last, and before them the figures that happen to touch them."""
    colors = sorted(_by_color(picture, runs, FIGURE_DOTS), key=_count_dots)
    walls = colors.pop()
    figures = []
    for part in [part for color in colors for part in group(color, 0)]:
        left, top, right, bottom = box_of({RUNS: part})
        if _count_dots(part) < FIGURE_DOTS or right - left > FIGURE_SIZE or bottom - top > FIGURE_SIZE:
            walls += part
            continue
        # eyes and the like can have the color of the walls
        inside = [run for run in walls if top <= run[0] < bottom and run[1] >= left - 1 and run[2] <= right + 1]
        walls = [run for run in walls if run not in inside]
        figures.append(_new_piece(picture, sorted(part + inside)))
    return figures + [_new_piece(picture, sorted(walls))]


def _are_near(box, other, reach):
    return (other[0] - box[2] <= reach and box[0] - other[2] <= reach
            and other[1] - box[3] <= reach and box[1] - other[3] <= reach)


def _join_near(pieces, reach, any_color=False):
    """Pieces of one kind of color that are close to each other become one."""
    left = [(piece, box_of(piece)) for piece in pieces]
    joined = []
    while left:
        piece, box = left.pop()
        kind = color_name(piece[COLOR])
        parts, boxes = [piece], [box]
        while boxes:
            box = boxes.pop()
            others = []
            for other, other_box in left:
                if (any_color or color_name(other[COLOR]) == kind) and _are_near(box, other_box, reach):
                    parts.append(other)
                    boxes.append(other_box)
                else:
                    others.append((other, other_box))
            left = others
        if len(parts) > 1:
            piece = dict(max(parts, key=lambda part: len(part[RUNS])))
            piece[RUNS] = sorted(run for part in parts for run in part[RUNS])
        joined.append(piece)
    return joined


def _is_bar(piece):
    """A solid flat bar is a wall, not a word."""
    width, height = _size_of(piece)
    return width > 2 * height and len(piece[RUNS]) <= height * 1.3


def _is_wall(piece):
    return max(_size_of(piece)) > WALL_SIZE


def _sweep_up(pieces):
    """Crumbs go to the smallest piece they lie on, or away."""
    big = [piece for piece in pieces if _count_dots(piece[RUNS]) >= CRUMB_DOTS]
    for crumb in pieces:
        if _count_dots(crumb[RUNS]) >= CRUMB_DOTS:
            continue
        left, top, right, bottom = box_of(crumb)
        around = []
        for piece in big:
            box = box_of(piece)
            if box[0] - 2 <= left and right <= box[2] + 2 and box[1] - 2 <= top and bottom <= box[3] + 2:
                around.append(piece)
        if around:
            home = min(around, key=lambda piece: _count_dots(piece[RUNS]))
            home[RUNS] = sorted(home[RUNS] + crumb[RUNS])
    return big


def find_pieces(picture):
    """Words by themselves, drawings by themselves, a field of tiny dots together, and the walls of a maze together."""
    words, drawings, tiny = [], [], []
    for runs in group(_runs_of(picture), WORD_GAP):
        width, height = _size_of({RUNS: runs})
        if width > MAZE_SIZE and height > MAZE_SIZE:
            drawings += _free_from_walls(picture, runs)
        elif width <= TINY_SIZE and height <= TINY_SIZE:
            tiny.append(_new_piece(picture, runs))
        elif height <= WORD_HEIGHT:
            words.append(_new_piece(picture, runs))
        else:
            drawings.append(_new_piece(picture, runs))
    walls = [piece for piece in drawings if _is_wall(piece)] + [piece for piece in words if _is_bar(piece)]
    pieces = ([piece for piece in words if not _is_bar(piece)] + _join_near(walls, WALL_GAP)
              + [piece for piece in drawings if not _is_wall(piece)] + _join_near(tiny, TINY_GAP, any_color=True))

    def reading_order(piece):
        left, top, _, _ = box_of(piece)
        return top // 10, left

    return sorted(_sweep_up(pieces), key=reading_order)


def _split_letters(runs, width):
    """By the game's own grid of letters, even if they touch."""
    letters = {}
    for y, start, end, _ in runs:
        while start < end:
            column = start // width
            stop = min(end, (column + 1) * width)
            letters.setdefault(column, []).append((y, start, stop, FULL))
            start = stop
    return [letters[column] for column in sorted(letters)]


def split_piece(picture, piece, info=None):
    """Smaller pieces: letters, then separate parts, then colors. One piece = it can't be split"""
    runs = [tuple(run[:4]) for run in piece[RUNS]]
    if any(run[3] != FULL for run in runs):
        return [piece]
    parts = [runs]
    if _size_of(piece)[1] <= WORD_HEIGHT and info and info.get('cell'):
        parts = _split_letters(runs, info['cell'][0])
    if len(parts) == 1:
        parts = group(runs, 0)
    if len(parts) == 1 or len(parts) > MOST_PARTS:
        parts = _by_color(picture, runs, FEWEST_DOTS_OF_A_COLOR)
    if len(parts) == 1:
        return [piece]
    return [_new_piece(picture, part, piece[KEEP]) for part in parts]


def digit_place(piece, info):
    """The corner of this piece in the grid of letters, if it is one letter or digit. None if not"""
    if not info or not info.get('digits'):
        return None
    width, height = info['cell']
    left, top, right, bottom = box_of(piece)
    column, row = left // width, top // height
    if column != (right - 1) // width or row != (bottom - 1) // height or bottom - top < 5:
        return None
    return column * width, row * height


def digit_runs(info, digit, corner):
    """The runs of a digit in the game's own lettering at this place. ANY_DIGIT: a mix of all of them"""
    shapes = info['digits']
    width, height = info['cell']
    left, top = corner
    runs = []
    for y in range(height):
        if digit == ANY_DIGIT:
            shares = [sum(FULL for shape in shapes.values() if shape[y][x] == '#') // len(shapes) for x in range(width)]
        else:
            shares = [FULL * (shapes[str(digit)][y][x] == '#') for x in range(width)]
        x = 0
        while x < width:
            start = x
            while x < width and shares[x] == shares[start]:
                x += 1
            if shares[start]:
                runs.append((top + y, left + start, left + x, shares[start]))
    return runs


def _dots_of(piece):
    return {(run[0], x) for run in piece[RUNS] for x in range(run[1], run[2])}


def is_among(piece, others):
    """Is this already one of the pieces of another screen?"""
    dots = _dots_of(piece)
    left, top, _, _ = box_of(piece)
    for other in others:
        other_left, other_top, _, _ = box_of(other)
        if abs(other_left - left) < 3 and abs(other_top - top) < 3:
            other_dots = _dots_of(other)
            if len(dots & other_dots) > .85 * max(len(dots), len(other_dots)):
                return True
    return False
