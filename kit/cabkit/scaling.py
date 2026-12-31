"""What it takes to make a picture smaller without skipping anything: every new dot is the average of all it covers."""
import struct
import zlib

# What reading a damaged or unexpected picture can raise.
DAMAGED = (OSError, ValueError, IndexError, struct.error, zlib.error)
# Dots with less alpha than this count as empty.
VISIBLE = 40


def weights(count, start, size):
    """For each of `count` new dots: which old ones it is made of, and how much of each, as [(old dot, share)].

    The old ones begin at `start` and are `size` long, both not always whole dots.
    """
    ratio = size / count
    reach = max(1., ratio)
    first, end = int(start), int(start + size + .999)
    result = []
    for i in range(count):
        middle = start + (i + .5) * ratio - .5
        near = [(min(end - 1, max(first, j)), 1 - abs(j - middle) / reach)
                for j in range(int(middle - reach), int(middle + reach) + 2) if abs(j - middle) < reach]
        total = sum(share for _, share in near)
        result.append([(j, share / total) for j, share in near])
    return result


def cropped(lines, alpha):
    """The lines of a picture without its empty edges, or [] if nothing is on it.

    lines: one byte per dot. alpha: for each of the 256 values how solid it is.
    """
    solid = [[alpha[value] > VISIBLE for value in line] for line in lines]
    rows = [y for y, row in enumerate(solid) if any(row)]
    if not rows:
        return []
    columns = [x for x, column in enumerate(zip(*solid)) if any(column)]
    return [line[columns[0]:columns[-1] + 1] for line in lines[rows[0]:rows[-1] + 1]]
