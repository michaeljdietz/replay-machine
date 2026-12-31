"""Writing and reading PNG pictures without any library: RetroPie doesn't have one."""
import struct
import zlib

SIGNATURE = b'\x89PNG\r\n\x1a\n'
GRAY, RGB, PALETTE, GRAY_ALPHA, RGBA = 0, 2, 3, 4, 6
CHANNELS = {GRAY: 1, RGB: 3, PALETTE: 1, GRAY_ALPHA: 2, RGBA: 4}


class Unsupported(ValueError):
    """A kind of PNG this program can't read."""


def _chunk(kind, data):
    checksum = zlib.crc32(kind + data) & 0xffffffff
    return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', checksum)


def encode(width, height, pixels, color=RGB, palette=None, alpha=None, level=6):
    """A picture with 8 bits per channel.

    pixels: all lines from top to bottom, without gaps. palette: 3 bytes per color. alpha: 1 byte per palette color.
    """
    stride = width * CHANNELS[color]
    lines = b''.join(b'\0' + bytes(pixels[y * stride:(y + 1) * stride]) for y in range(height))
    chunks = [_chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, color, 0, 0, 0))]
    if palette is not None:
        chunks.append(_chunk(b'PLTE', palette))
    if alpha is not None:
        chunks.append(_chunk(b'tRNS', alpha))
    chunks += [_chunk(b'IDAT', zlib.compress(lines, level)), _chunk(b'IEND', b'')]
    return SIGNATURE + b''.join(chunks)


class Header:
    """What a PNG says about itself, and its data, still packed."""

    def __init__(self, data):
        self.width = self.height = self.depth = self.color = self.interlace = 0
        self.palette = []
        self.alpha = b''
        self.packed = b''
        parts = []
        position = len(SIGNATURE)
        while position + 8 <= len(data):
            length, kind = struct.unpack('>I4s', data[position:position + 8])
            body = data[position + 8:position + 8 + length]
            position += 12 + length
            if kind == b'IHDR':
                self.width, self.height, self.depth, self.color, _, _, self.interlace = struct.unpack('>IIBBBBB', body)
            elif kind == b'PLTE':
                self.palette = [tuple(body[i:i + 3]) for i in range(0, length, 3)]
            elif kind == b'tRNS':
                self.alpha = body
            elif kind == b'IDAT':
                parts.append(body)
        self.packed = b''.join(parts)


def size(data):
    """(width, height) from the first 24 bytes of a file"""
    return struct.unpack('>II', data[16:24])


def indexed(data, most_dots=None):
    """(header, lines) of a picture with a palette and unfiltered lines, the way this program and its tools write them.

    One byte per dot. Raises Unsupported for everything else.
    """
    head = Header(data)
    if head.depth != 8 or head.color != PALETTE or head.interlace or not head.palette:
        raise Unsupported('not a picture with a palette')
    if most_dots and head.width * head.height > most_dots:
        raise Unsupported('too big')
    raw = zlib.decompress(head.packed)
    step = head.width + 1
    if len(raw) != step * head.height or any(raw[y * step] for y in range(head.height)):
        raise Unsupported('not written by this program')
    return head, [raw[y * step + 1:(y + 1) * step] for y in range(head.height)]


def _undo_average(line, above, step):
    for i in range(step):
        line[i] = line[i] + (above[i] >> 1) & 255
    for i in range(step, len(line)):
        line[i] = line[i] + (line[i - step] + above[i] >> 1) & 255


def _undo_paeth(line, above, step):
    """Each byte was predicted from the one before it, the one above, or the one before that, whichever fits best."""
    for i in range(len(line)):
        before = line[i - step] if i >= step else 0
        over = above[i]
        corner = above[i - step] if i >= step else 0
        off_before, off_over, off_corner = abs(over - corner), abs(before - corner), abs(before + over - 2 * corner)
        if off_before <= off_over and off_before <= off_corner:
            best = before
        else:
            best = over if off_over <= off_corner else corner
        line[i] = line[i] + best & 255


def unfiltered_lines(head):
    """The lines of any picture that isn't interlaced, from top to bottom, as bytearrays."""
    raw = zlib.decompress(head.packed)
    bits = CHANNELS[head.color] * head.depth
    step, length = max(1, bits // 8), (head.width * bits + 7) // 8
    above = bytearray(length)
    for start in range(0, head.height * (length + 1), length + 1):
        method, line = raw[start], bytearray(raw[start + 1:start + 1 + length])
        if method == 1:
            for i in range(step, length):
                line[i] = line[i] + line[i - step] & 255
        elif method == 2:
            line = bytearray([value + over & 255 for value, over in zip(line, above)])
        elif method == 3:
            _undo_average(line, above, step)
        elif method == 4:
            _undo_paeth(line, above, step)
        yield line
        above = line
