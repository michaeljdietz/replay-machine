"""The screen as the Linux framebuffer shows it.

An arcade tube lies on its side: the picture is up to 1280 dots wide and 240 lines high, however upright the cabinet is.
"""
from paths import FRAMEBUFFER as DEVICE  # noqa: F401 (for the programs that draw)
from paths import FRAMEBUFFER_INFO


def _read(name):
    with open(FRAMEBUFFER_INFO + '/' + name) as file:
        return file.read()


class Geometry:
    """width and height in dots, bytes for one dot, bytes from one line to the next"""

    def __init__(self):
        self.width, height = map(int, _read('virtual_size').split(','))
        self.bytes_per_dot = int(_read('bits_per_pixel')) // 8
        self.stride = int(_read('stride'))
        self.height = min(height, self._shown_lines(height))

    def _shown_lines(self, height):
        """The memory can be higher than what is on the screen, to switch between two pictures."""
        try:
            return int(_read('modes').split('x')[1].split('p')[0].split('i')[0])
        except (OSError, ValueError, IndexError):
            return self.width * 3 // 16 if self.width >= 1000 else height

    def encode(self, color):
        """one dot of an (r, g, b) color as the bytes the screen wants"""
        red, green, blue = color
        if self.bytes_per_dot == 4:
            return bytes((blue, green, red, 255))
        return ((red >> 3) << 11 | (green >> 2) << 5 | blue >> 3).to_bytes(2, 'little')
