"""The two ways the favorites menu shows its games: a wall of tiles, or one large picture at a time.

Both have: sizes, the pictures they need for every game, as (kind, width, height). draw(at) with the selected game's
place in the list. next(at, key), where the stick leads from there. moved(was, at), which draws only what changes.
"""
import colors
import ui
from canvas import WIDTH, Canvas

BACKGROUND = colors.BACKGROUND
YELLOW = colors.WORDS['yellow']


class Carousel:
    """one large picture between its two neighbors"""

    TOP, BOTTOM = 43, 266
    SHOT = ('shot', 140, 140)
    NAME = ('name', 140, 54)
    SIDE = ('side', 96, 96)
    # Up to this many games there is a row of dots, one for each. With more it says "7 OF 40".
    MOST_DOTS = 24

    def __init__(self, screen, pictures, names):
        self.screen, self.pictures, self.names = screen, pictures, names
        self.sizes = [self.SHOT, self.NAME, self.SIDE]

    def next(self, at, key):
        return (at + (1 if key in (ui.RIGHT, ui.DOWN) else -1)) % len(self.names)

    def moved(self, was, at):
        self.draw(at)

    def draw(self, at):
        screen = self.screen
        screen.rect(0, self.TOP, WIDTH, self.BOTTOM - self.TOP, BACKGROUND)
        if len(self.names) > 1:
            self._draw_neighbors(at)
        shot, _ = self.pictures.get(self.names[at], *self.SHOT)
        _, name = self.pictures.get(self.names[at], *self.NAME)
        screen.blit(50, 52, shot)
        screen.frame(50, 52, 140, 140, YELLOW)
        screen.blit(50, 203, name)
        self._draw_position(at)

    def _draw_neighbors(self, at):
        screen = self.screen
        for x, other in ((-54, at - 1), (198, at + 1)):
            screen.blit(x, 74, self.pictures.get(self.names[other % len(self.names)], *self.SIDE)[0])
        screen.rect(40, self.TOP, 160, 215, BACKGROUND)
        for tip, step in ((13, 1), (226, -1)):
            for i in range(9):
                screen.rect(tip + step * i, 122 - i, 1, 2 * i + 1, colors.WORDS['teal'])

    def _draw_position(self, at):
        count = len(self.names)
        if count > self.MOST_DOTS:
            pixels = [BACKGROUND] * (WIDTH * self.BOTTOM)
            ui.text(pixels, '%d OF %d' % (at + 1, count), None, 258, 1, colors.DIM)
            self.screen.paint(pixels, 258, self.BOTTOM)
        elif count > 1:
            for i in range(count):
                self.screen.rect(WIDTH // 2 - count * 4 + i * 8, 260, 4, 3, YELLOW if i == at else colors.PANEL)


class Wall:
    """Rows of tiles. The list moves up and down behind the part of the screen that shows it."""

    TOP, HEIGHT = 46, 218
    SLIDE_STEPS = 5

    # The first shape (columns, rows) with room for all games, or for as many as the settings allow. Logos are wide and
    # low, so more of them fit.
    TILE_SHAPES = ((1, 1), (1, 2), (2, 2), (2, 3), (3, 3), (3, 4))
    LOGO_SHAPES = ((1, 1), (1, 2), (1, 3), (1, 4), (2, 3), (2, 4), (2, 5), (3, 4), (3, 5), (3, 6))

    def __init__(self, screen, pictures, names, most, logos, turn_pages):
        self.screen, self.pictures, self.names = screen, pictures, names
        self.turn_pages = turn_pages
        shapes = self.LOGO_SHAPES if logos else self.TILE_SHAPES
        wanted = min(len(names), most)
        self.columns, self.rows = next((shape for shape in shapes if shape[0] * shape[1] >= wanted), shapes[-1])
        self.lines = -(-len(names) // self.columns)
        self.scrolls = self.lines > self.rows
        self.gap = 6 if logos else 8
        self.left = 6 if self.scrolls else 7
        self.cell_width = (218 if self.scrolls else 226) // self.columns
        self.cell_height = self.HEIGHT // self.rows
        self.tile_height = self.cell_height - self.gap
        self.tile_width = self.cell_width - self.gap
        if self.columns == 1:
            self.tile_width = min(self.tile_width, round(self.tile_height * (2.8 if logos else 1.36)))
        self.sizes = [('name' if logos else 'tile', self.tile_width, self.tile_height)]
        # The line of the list that is the first on the screen.
        self.first = 0

    def next(self, at, key):
        """Down from the last line leads to the first one, in the same column, and the other way round."""
        count, columns = len(self.names), self.columns
        if key == ui.RIGHT:
            return (at + 1) % count
        if key == ui.LEFT:
            return (at - 1) % count
        if key == ui.DOWN:
            if at + columns < count:
                return at + columns
            return at % columns if at // columns == self.lines - 1 else count - 1
        if at >= columns:
            return at - columns
        return min(count - 1, (self.lines - 1) * columns + at)

    def draw(self, at):
        self._scroll_to(at)
        self._draw_tiles(at)

    def moved(self, was, at):
        lines = self._scroll_to(at)
        if not lines:
            self._draw_tile(self.screen, self.TOP, self.first, was, False)
            self._draw_tile(self.screen, self.TOP, self.first, at, True)
        elif abs(lines) == 1 and not self.turn_pages:
            self._slide(at, lines)
        else:
            self._draw_tiles(at)

    def _scroll_to(self, at):
        """Moves the list so that the selected game is on the screen. Returns by how many lines."""
        was, line = self.first, at // self.columns
        if self.turn_pages:
            self.first = line // self.rows * self.rows
        else:
            self.first = max(line - self.rows + 1, min(was, line))
        return self.first - was

    def _draw_tile(self, canvas, top, first, i, selected):
        """top = where the line `first` of the list is on this canvas"""
        x = self.left + i % self.columns * self.cell_width + (self.cell_width - self.tile_width) // 2
        y = top + (i // self.columns - first) * self.cell_height + self.gap // 2
        bright, dimmed = self.pictures.get(self.names[i], *self.sizes[0])
        canvas.blit(x, y, bright if selected else dimmed)
        canvas.frame(x, y, self.tile_width, self.tile_height, YELLOW if selected else BACKGROUND)

    def _sheet(self, at, first, lines):
        """some lines of the list on a canvas of their own"""
        sheet = Canvas(self.screen, lines * self.cell_height)
        for i in range(first * self.columns, min(len(self.names), (first + lines) * self.columns)):
            self._draw_tile(sheet, 0, first, i, i == at)
        return sheet

    def _show_sheet(self, sheet, offset):
        """the part of the sheet that starts `offset` dots down"""
        step = self.screen.step
        start, size, top = offset * step, self.rows * self.cell_height * step, self.TOP * step
        for column, source in zip(self.screen.columns, sheet.columns):
            column[top:top + size] = source[start:start + size]
        self._draw_scrollbar()

    def _draw_tiles(self, at):
        self._show_sheet(self._sheet(at, self.first, self.rows), 0)

    def _slide(self, at, lines):
        """The list has just moved by some lines: shows how it gets there. The caller shows the last step."""
        sheet = self._sheet(at, min(self.first, self.first - lines), self.rows + abs(lines))
        way = abs(lines) * self.cell_height
        for i in range(1, self.SLIDE_STEPS + 1):
            done = i if lines > 0 else self.SLIDE_STEPS - i
            self._show_sheet(sheet, way * done // self.SLIDE_STEPS)
            if i < self.SLIDE_STEPS:
                self.screen.show()

    def _draw_scrollbar(self):
        if not self.scrolls:
            return
        height = max(12, self.HEIGHT * self.rows // self.lines)
        hidden = self.lines - self.rows
        top = self.TOP + (self.HEIGHT - height) * min(self.first, hidden) // hidden
        self.screen.rect(229, self.TOP, 5, self.HEIGHT, ui.BAR[0])
        self.screen.rect(229, top, 5, height, ui.BAR[1])
