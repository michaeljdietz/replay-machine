"""Pages of the burn-in setup: dropping parts, lining up a layer, how strong its parts are. See also burnin_picker.py"""
import time

import burn
import colors
import controls
import glyphs
import hints
import simple
import ui
from burnin_layers import box_on_screen, deeper, is_built_in, kept, lines_of, pattern_of
from burnin_pictures import GAME_HEIGHT, GAME_WIDTH
from burnin_pieces import (ANY_DIGIT, COLOR, DIGIT, FULL, KEEP, LOSS, MOST_LOSS, NAME, RUNS, box_of, color_name,
                           digit_place, digit_runs, split_piece)

IDLE_SECONDS = 900                                      # nobody is there
READ_SECONDS = .3
HOLD_SECONDS = .6
HELD = 2                                                # what the driver sends while a button stays down
STICK = (ui.UP, ui.DOWN, ui.LEFT, ui.RIGHT)

BLACK = (0, 0, 0)
DIM = (160, 138, 144)
INK = (30, 20, 60)                                      # words on the light page
MARKED, PLAIN, VALUE, TITLE = ui.C['yellow'], ui.C['white'], ui.C['teal'], ui.C['orange']
STRIPES = ((255, 90, 42), (255, 197, 49), (37, 183, 176))


class Stage:
    """The screen, the buttons, and the pictures that were already looked at. All pages share it."""

    def __init__(self, keys):
        self.keys = keys
        self.screen = simple.Screen(ui.ROT)
        self.pictures = {}                              # path: (picture, thumbnail), or two times None

    def title(self, words):
        """An empty page with its title."""
        self.screen.rect(0, 0, ui.W, ui.H, colors.BACKGROUND)
        dots = [colors.BACKGROUND] * (ui.W * 40)
        ui.text(dots, words, None, 18, 2, TITLE)
        self.screen.paint(dots, 0, 36)
        for i, color in enumerate(STRIPES):
            self.screen.rect(0, 37 + i * 2, ui.W, 2, color)

    def hints(self, items, note=None):
        """What the buttons do, and a line of news. News need the place of all hints but BACK if those take two lines"""
        dots = [colors.BACKGROUND] * (ui.W * ui.H)
        if note:
            ui.text(dots, note, None, 280, 1, MARKED)
            if len(hints.lay(items, controls.load())) > glyphs.LINE_HEIGHT:
                items = [item for item in items if item[0] == 'back']
        ui.hint(dots, items, bottom=309)
        self.screen.paint(dots, 268, ui.H)

    def thumbnail(self, picture, width, height):
        """A little version of a picture, as columns: the brightest dot of each spot, so thin words stay readable."""
        def spans(size, dots):
            return [range(i * dots // size, max(i * dots // size + 1, (i + 1) * dots // size)) for i in range(size)]

        columns = []
        for across in spans(width, GAME_WIDTH):
            column = []
            for down in spans(height, GAME_HEIGHT):
                colors = [picture[y][x] for y in down for x in across if picture[y][x]]
                column.append(self.screen.encode(max(colors, key=sum) if colors else BLACK) * self.screen.scale)
            columns.append(b''.join(column))
        return columns


class Page:
    """A page with its own main loop. A subclass has draw(), handle(code) for a press, and calls close(answer).

    The answers: True = go on, None = one step back, False = nobody is there.
    """
    nobody = False                                      # the answer when nobody has touched anything for a long time
    one_press_at_a_time = False                         # forget the other presses that came together with one

    def __init__(self, stage):
        self.stage = stage
        self.answer = None
        self.closed = False
        self.changed = True
        self.touched = time.time()

    def touch(self):
        """Somebody is there."""
        self.touched = time.time()

    def close(self, answer):
        self.answer = answer
        self.closed = True

    def hold(self, code):
        """A button other than the stick stays down."""

    def run(self):
        while time.time() - self.touched < IDLE_SECONDS:
            if self.changed:
                self.draw()
                self.changed = False
            for code, state in self.stage.keys.read(READ_SECONDS):
                if not state:
                    continue
                self.touch()
                if state == HELD and code not in STICK:
                    self.hold(code)
                    continue
                self.changed = True
                self.handle(code)
                if self.closed:
                    return self.answer
                if self.one_press_at_a_time:
                    break
        return self.nobody


def nearest(pieces, at, code):
    """The number of the piece that is next in this direction."""
    def middle(piece):
        left, top, right, bottom = box_of(piece)
        return (left + right) / 2, (top + bottom) / 2

    x, y = middle(pieces[at])
    best = None
    for i, piece in enumerate(pieces):
        if i == at:
            continue
        across, down = middle(piece)
        across, down = across - x, down - y
        if code in (ui.LEFT, ui.RIGHT):
            ahead, aside, weight = across if code == ui.RIGHT else -across, abs(down), 2.5
        else:
            ahead, aside, weight = down if code == ui.DOWN else -down, abs(across), .7
        if ahead > 0 and aside <= 3 * ahead + 2:
            distance = ahead + weight * aside
            if best is None or distance < best[0]:
                best = distance, i
    if best:
        return best[1]
    return (at + (1 if code in (ui.RIGHT, ui.DOWN) else -1)) % len(pieces)


# ---- dropping parts

VIEW_TOP, VIEW_HEIGHT = 46, 216                         # the part of the picture that fits on the page
MARGIN = (ui.W - GAME_WIDTH) // 2
FRAME_GAP = 8                                           # from the frame around a piece to the edge of the view


class PiecesPage(Page):
    """Red keeps or drops a piece, blue splits it, or changes a digit. Works on the list of pieces itself"""

    def __init__(self, stage, picture, info, pieces, title):
        super().__init__(stage)
        self.picture, self.info, self.pieces, self.title = picture, info, pieces, title
        self.at = 0
        self.top = 0                                    # the first line of the picture that is on the page
        self.note = None
        self.pressed = 0                                # since when red is down
        self.digit = None                               # the digit that is being tried out
        self.corner = None                              # its place in the grid of letters
        self.before = None                              # the piece as it was
        self.canvas = simple.Canvas(stage.screen, GAME_HEIGHT)
        encode, zoom = stage.screen.encode, stage.screen.scale
        for x in range(GAME_WIDTH):
            self.canvas.columns[x + MARGIN][:] = b''.join([encode(line[x] or BLACK) * zoom for line in picture])
        for piece in pieces:
            self.paint(piece)

    def paint(self, piece, erase=False):
        """A piece on the canvas. Dropped ones are dark."""
        encode, zoom, columns = self.stage.screen.encode, self.stage.screen.scale, self.canvas.columns
        size = zoom * self.stage.screen.bytes_per_dot
        light = 0 if erase else 1 if piece[KEEP] else .3
        for y, start, end, share in piece[RUNS]:
            as_pictured = share == FULL and not piece.get(DIGIT)
            for x in range(start, end):
                color = as_pictured and self.picture[y][x] or piece[COLOR]
                dot = encode(tuple([int(value * light * share / FULL) for value in color]))
                columns[x + MARGIN][y * size:(y + 1) * size] = dot * zoom

    def draw(self):
        stage, screen = self.stage, self.stage.screen
        left, top, right, bottom = box_of(self.pieces[self.at])
        if not self.top + FRAME_GAP <= top <= bottom <= self.top + VIEW_HEIGHT - FRAME_GAP:
            self.top = (top + bottom - VIEW_HEIGHT) // 2
        self.top = max(0, min(GAME_HEIGHT - VIEW_HEIGHT, self.top))
        stage.title(self.title)
        size = screen.scale * screen.bytes_per_dot
        for column, whole in zip(screen.columns, self.canvas.columns):
            column[VIEW_TOP * size:(VIEW_TOP + VIEW_HEIGHT) * size] = \
                whole[self.top * size:(self.top + VIEW_HEIGHT) * size]
        frame_top = VIEW_TOP + max(-1, top - self.top - 1)
        frame_bottom = VIEW_TOP + min(VIEW_HEIGHT + 1, bottom - self.top + 1)
        screen.frame(MARGIN + left - 1, frame_top, right - left + 2, frame_bottom - frame_top,
                     MARKED if self.digit is None else VALUE, 2)
        stage.hints(self.hint_items(), self.note)
        screen.show()

    def hint_items(self):
        if self.digit is not None:
            digit = 'A MIX OF ALL' if self.digit == ANY_DIGIT else str(self.digit)
            return [('LR', 'DIGIT: ' + digit), ('play', 'DONE'), ('back', 'CANCEL')]
        piece = self.pieces[self.at]
        return [('play', 'DROP IT' if piece[KEEP] else 'KEEP IT'),
                ('fav', 'CHANGE THE DIGIT' if digit_place(piece, self.info) else 'SPLIT IT'),
                ('play', 'HOLD: ONLY THIS'), ('S', 'DONE'), ('back', 'CANCEL')]

    def hold(self, code):
        """Red for a moment: everything else goes."""
        if code == ui.RED and self.pressed and time.time() - self.pressed > HOLD_SECONDS and self.digit is None:
            self.pressed = 0
            self.changed = True
            for piece in self.pieces:
                piece[KEEP] = int(piece is self.pieces[self.at])
                self.paint(piece)

    def handle(self, code):
        if code == ui.RED:
            self.pressed = time.time()
        self.note = None
        if self.digit is not None:
            self.change_digit(code)
        elif code in STICK:
            self.at = nearest(self.pieces, self.at, code)
        elif code == ui.RED:
            piece = self.pieces[self.at]
            piece[KEEP] = 1 - piece[KEEP]
            self.paint(piece)
        elif code == ui.BLUE:
            self.split()
        elif code == ui.YELLOW:
            self.close(None)
        elif code == ui.START:
            self.close(True)

    def split(self):
        """Smaller pieces, or if it is one digit already: another digit"""
        piece = self.pieces[self.at]
        self.corner = digit_place(piece, self.info)
        if self.corner:
            self.before = dict(piece)
            piece[KEEP] = 1
            self.show_digit(0)
            return
        parts = split_piece(self.picture, piece, self.info)
        if len(parts) == 1:
            self.note = "THIS ONE CAN'T BE SPLIT"
        else:
            self.pieces[self.at:self.at + 1] = parts

    def show_digit(self, digit):
        self.digit = digit
        piece = self.pieces[self.at]
        self.paint(piece, erase=True)
        piece.update({RUNS: digit_runs(self.info, digit, self.corner), DIGIT: 1})
        self.paint(piece)

    def change_digit(self, code):
        if code in STICK:
            self.show_digit((self.digit + (1 if code in (ui.RIGHT, ui.UP) else -1)) % (ANY_DIGIT + 1))
        elif code in (ui.RED, ui.START):
            self.digit = None
        elif code == ui.YELLOW:
            self.paint(self.pieces[self.at], erase=True)
            self.pieces[self.at] = self.before
            self.paint(self.before)
            self.digit = None


# ---- the plain light page, where the fix can be compared with the real marks

def _rectangle(dots, box, color):
    """A thin frame on a picture as big as the screen. Parts of it may lie outside"""
    left, top, right, bottom = box
    outline = [(x, y) for x in range(left, right + 1) for y in (top, bottom)]
    outline += [(x, y) for y in range(top, bottom + 1) for x in (left, right)]
    for x, y in outline:
        if 0 <= x < ui.W and 0 <= y < ui.H:
            dots[y * ui.W + x] = color


class LightPage(Page):
    """A light page with the fix on it. others: the pattern of the other layers. This layer is changed itself"""
    nobody = True

    def __init__(self, stage, layer, others):
        super().__init__(stage)
        self.layer, self.others = layer, others

    def show(self, words, items, marked=None, factor=1.):
        """Words go where the fewest parts are. marked: a piece with a frame. factor: this layer that much deeper"""
        dots = [None] * (ui.W * ui.H)
        block = hints.lay(items, controls.load(), 200)
        height = 20 + 12 * len(words) + len(block)
        boxes = [box_on_screen(self.layer, piece) for piece in kept(self.layer)]

        def parts_below(y):
            return sum(1 for _, top, _, bottom in boxes if top < y + height and bottom > y - 4)

        y = min((60, 30, 110, 160, 210), key=parts_below)
        for i, line in enumerate(words):
            ui.text(dots, line, None, y + i * 12, 1, INK)
        hints.put(dots, ui.W, block, INK, None, y + 12 + 12 * len(words))
        if marked:
            left, top, right, bottom = box_on_screen(self.layer, marked)
            _rectangle(dots, (left - 3, top - 3, right + 2, bottom + 2), INK)
        pattern = pattern_of(deeper(self.others, lines_of(self.layer, factor)))
        burn.show_light_page(ui.ROT, pattern, {i: color for i, color in enumerate(dots) if color})


class PlacePage(LightPage):
    """Moving a layer onto the marks. True = keep it, None = put it back"""

    def __init__(self, stage, layer, others):
        super().__init__(stage, layer, others)
        self.place = layer['place']
        self.before = list(self.place)
        self.sizing = False
        self.fixed = is_built_in(layer)                 # this one has the right size, and moves by whole dots
        self.step = 1. if self.fixed else .5

    def draw(self):
        if self.sizing:
            words, items = 'SIZE %g X %g' % tuple(self.place[2:]), [('ALL', 'SIZE'), ('fav', 'MOVE INSTEAD')]
        else:
            words, items = 'PLACE %g, %g' % tuple(self.place[:2]), [('ALL', 'MOVE IT'), ('fav', 'SIZE INSTEAD')]
        if self.fixed:
            items.pop()
        self.show(['PUT THE BRIGHT WORDS RIGHT', 'ON THE OLD DARK ONES', words],
                  items + [('play', 'DONE'), ('back', 'CANCEL')], factor=1.5)

    def handle(self, code):
        place = self.place
        # Also for the other buttons, by 0.0: that's how these numbers get the decimal point they are saved with.
        across = ((code == ui.RIGHT) - (code == ui.LEFT)) * self.step
        down = ((code == ui.DOWN) - (code == ui.UP)) * self.step
        if self.sizing:
            place[2] = max(120, min(260, place[2] + across))
            place[3] = max(100, min(340, place[3] - down))
        else:
            place[0] = max(-30, min(60, place[0] + across))
            place[1] = max(-30, min(60, place[1] + down))
        if code == ui.BLUE and not self.fixed:
            self.sizing = not self.sizing
        elif code == ui.YELLOW:
            place[:] = self.before
            self.close(None)
        elif code in (ui.RED, ui.START):
            self.close(True)


ONE, SAME_COLOR, ALL = range(3)                         # what is changed together


class StrengthPage(LightPage):
    """How much each part darkens the rest of the screen. Red opens a part, then the stick changes its strength."""

    def __init__(self, stage, layer, others):
        super().__init__(stage, layer, others)
        self.pieces = kept(layer)
        self.at = 0
        self.scope = ONE
        self.before = None                              # while a part is open: [(piece, its strength before)]

    def chosen(self):
        piece = self.pieces[self.at]
        if self.scope == ONE:
            return [piece]
        kind = color_name(piece[COLOR])
        return [other for other in self.pieces if self.scope == ALL or color_name(other[COLOR]) == kind]

    def draw(self):
        piece = self.pieces[self.at]
        title = ('THIS PART' + (': ' + piece[NAME] if piece.get(NAME) else ''),
                 'ALL %s PARTS' % color_name(piece[COLOR]).upper(), 'EVERYTHING')[self.scope]
        words = ['STRENGTH %.0f' % piece[LOSS], title]
        if self.before:
            self.show(words + ['UNTIL THE OLD MARKS ARE GONE.', 'TOO MUCH TURNS THEM BRIGHT'],
                      [('LR', 'WEAKER/STRONGER'), ('play', 'DONE'), ('back', 'CANCEL')])
            return
        following = ('EVERYTHING' if is_built_in(self.layer) else 'WHOLE COLOR', 'EVERYTHING', 'ONE PART')[self.scope]
        self.show(words, [('ALL', 'NEXT/PREVIOUS'), ('play', 'CHANGE'), ('fav', following), ('back', 'BACK')],
                  piece if self.scope != ALL else None)

    def handle(self, code):
        if self.before:
            self.change(code)
        elif code in STICK:
            self.at = nearest(self.pieces, self.at, code)
        elif code == ui.RED:
            self.before = [(piece, piece[LOSS]) for piece in self.chosen()]
        elif code == ui.BLUE:
            self.scope = (self.scope + 1) % 3
            if self.scope == SAME_COLOR and is_built_in(self.layer):
                self.scope = ALL                        # all of its parts are white
        elif code in (ui.YELLOW, ui.START):
            self.close(True)

    def change(self, code):
        if code in STICK:
            step = 1 if code in (ui.RIGHT, ui.UP) else -1
            for piece in self.chosen():
                piece[LOSS] = max(0, min(MOST_LOSS, int(piece[LOSS] + .5) + step))
        elif code in (ui.RED, ui.START):
            self.before = None
        elif code == ui.YELLOW:
            for piece, loss in self.before:
                piece[LOSS] = loss
            self.before = None
