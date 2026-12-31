"""Drawing straight in the way the screen wants its dots: fast enough to move pictures in plain Python.

The tube lies on its side, so one column of what the player sees is one stretch of memory. That is why everything here
is kept in columns.
"""
import colors
import framebuffer
import paths
import show

WIDTH, HEIGHT = show.WIDTH, show.HEIGHT
MOST_REMEMBERED_COLORS = 60000


class Canvas:
    """Something to draw on, WIDTH dots across and as high as needed.

    columns: a bytearray for each column. scale: how many dots of the screen's memory go into one dot down.
    """

    def __init__(self, screen, height):
        self.scale, self.bytes_per_dot, self.encode = screen.scale, screen.bytes_per_dot, screen.encode
        self.height = height
        empty = self.encode(colors.BACKGROUND) * (height * self.scale)
        self.columns = [bytearray(empty) for _ in range(WIDTH)]

    @property
    def step(self):
        """bytes from one dot to the one below it"""
        return self.scale * self.bytes_per_dot

    def rect(self, x, y, width, height, color):
        first, last = max(0, y), min(self.height, y + height)
        step = self.step
        dots = self.encode(color) * ((last - first) * self.scale)
        for column in self.columns[max(0, x):max(0, x + width)]:
            column[first * step:last * step] = dots

    def frame(self, x, y, width, height, color, thickness=3):
        """around, not over, this rectangle"""
        self.rect(x - thickness, y - thickness, width + 2 * thickness, thickness, color)
        self.rect(x - thickness, y + height, width + 2 * thickness, thickness, color)
        self.rect(x - thickness, y, thickness, height, color)
        self.rect(x + width, y, thickness, height, color)

    def paint(self, pixels, first, last):
        """The lines from first up to, not including, last of an ordinary picture: a list of colors, WIDTH a line."""
        step = self.step
        encode, scale = self.encode, self.scale
        for x, column in enumerate(self.columns):
            dots = pixels[first * WIDTH + x:last * WIDTH + x:WIDTH]
            column[first * step:last * step] = b''.join([encode(color) * scale for color in dots])

    def blit(self, x, y, strips):
        """columns that are ready for the screen, side by side"""
        start = y * self.step
        for i, strip in enumerate(strips, x):
            if 0 <= i < WIDTH:
                self.columns[i][start:start + len(strip)] = strip


class Screen(Canvas):
    """What is on the screen, or will be after show()."""

    def __init__(self, rotation):
        self._geometry = framebuffer.Geometry()
        self.rotation = rotation
        self.brightness = show.level()
        self.scale = max(1, self._geometry.width // HEIGHT)
        self.bytes_per_dot = self._geometry.bytes_per_dot
        self._encoded = {}
        super().__init__(self, HEIGHT)

    def encode(self, color):
        """one dot of this color, as bright as the games"""
        dot = self._encoded.get(color)
        if dot is None:
            shown = color
            if self.brightness < 1:
                shown = [int(value * self.brightness + .5) for value in color]
            dot = self._encoded[color] = self._geometry.encode(shown)
        return dot

    def forget_colors(self):
        """Resizing pictures makes thousands of new colors. The memory for them must not grow all evening."""
        if len(self._encoded) > MOST_REMEMBERED_COLORS:
            self._encoded.clear()

    def _line_order(self):
        """Which dot of a column each dot of a line of the tube shows. None if they are the same."""
        width = self._geometry.width
        if self.rotation != 1 and width % HEIGHT == 0:
            return None
        dots = HEIGHT * self.scale
        order = [x * dots // width for x in range(width)]
        return [dots - 1 - i for i in order] if self.rotation == 1 else order

    def show(self, black=False):
        screen = self._geometry
        size = self.bytes_per_dot
        order = self._line_order()
        with open(paths.FRAMEBUFFER, 'r+b') as file:
            for y in range(screen.height):
                x = y * WIDTH // screen.height
                line = self.columns[x if self.rotation == 1 else WIDTH - 1 - x]
                if black:
                    line = bytes(screen.width * size)
                elif order:
                    line = b''.join([line[i * size:(i + 1) * size] for i in order])
                file.seek(y * screen.stride)
                file.write(line)
