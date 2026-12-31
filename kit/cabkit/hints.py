"""The button hints, the same on every screen: what does what, such as [('play', 'OPEN'), ('S+settings', 'SETTINGS')].

A control is a job ('play', 'back', 'fav', 'exit' ...), a button (0, 1, 2), 'S' (1P Start), a way to push the stick
('U' 'D' 'L' 'R' 'UD' 'LR' 'ALL'), several of them held together ('S+settings'), or None for words alone.

lay() makes one picture of them (see glyphs.py), put() copies it to a screen that is still in memory.
"""
import glyphs

# The room between two hints: as much as fits. Only if not even the smallest does, they go on more lines.
GAPS = (22, 18, 14, 11, 9)
GAP_ON_SEVERAL_LINES = 14
LINE_GAP = 4


def held(control, jobs):
    """the picture of a control, or of several held together"""
    names = control.split('+') if isinstance(control, str) else [control]
    pictures = []
    for name in names:
        if pictures:
            pictures.append(glyphs.PLUS)
        pictures.append(glyphs.icon(name, jobs))
    return glyphs.beside(pictures, [glyphs.HELD_GAP] * len(pictures))


def _hint(control, words, jobs):
    parts = []
    if control is not None:
        parts.append(held(control, jobs))
    if words:
        parts.append(glyphs.words(words.upper()))
    return glyphs.beside(parts, [glyphs.WORD_GAP])


def _splits(items):
    """every way to put the items on two or more lines without changing their order"""
    for cuts in range(1, 2 ** (len(items) - 1)):
        lines = [[items[0]]]
        for i, item in enumerate(items[1:]):
            if cuts >> i & 1:
                lines.append([])
            lines[-1].append(item)
        yield lines


def _arrange(hints, wide):
    """(lines of hints, the gap between two of them)"""
    def width(line, gap):
        return sum(len(hint[0]) for hint in line) + gap * (len(line) - 1)

    def badness(lines):
        """the fewest lines that fit, and those as even as they get"""
        widest = max(width(line, GAP_ON_SEVERAL_LINES) for line in lines)
        return widest > wide, len(lines), widest

    for gap in GAPS:
        if width(hints, gap) <= wide:
            return [hints], gap
    return min(_splits(hints), key=badness, default=[hints]), GAP_ON_SEVERAL_LINES


def lay(items, jobs, wide=216):
    """The picture of all hints: as many lines as it takes, every line in the middle."""
    if not items:
        return []
    lines, gap = _arrange([_hint(control, words, jobs) for control, words in items], wide)
    lines = [glyphs.beside(line, [gap] * len(line)) for line in lines]
    widest = max(len(line[0]) for line in lines)
    block = []
    for line in lines:
        if block:
            block += [[None] * widest] * LINE_GAP
        left = (widest - len(line[0])) // 2
        right = widest - len(line[0]) - left
        block += [[None] * left + row + [None] * right for row in line]
    return block


def put(pixels, width, block, ink, x=None, top=None, bottom=None):
    """Copies a picture to a screen `width` dots wide, in the middle unless x says otherwise.

    It starts at line `top` or ends above line `bottom`. Returns the line it starts at.
    """
    if not block:
        return bottom if top is None else top
    if x is None:
        x = (width - len(block[0])) // 2
    if top is None:
        top = bottom - len(block)
    for y, row in enumerate(block, top):
        if not 0 <= y * width < len(pixels):
            continue
        for column, dot in enumerate(row, x):
            if dot and 0 <= column < width:
                pixels[y * width + column] = ink if dot == glyphs.INK else tuple(dot)
    return top
