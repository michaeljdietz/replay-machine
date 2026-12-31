#!/usr/bin/env python3
"""The picture over a category: a strip of up to 15 of its games that slides by, or a line of text if it is empty.

panel.py FILE GAME GAME ...   the one for Favorites, right after the favorite button
"""
import os
import sys
import zlib

import colors
import controls
import files
import glyphs
import library
import lock
import png

FAV = 'Press {fav} on a game to add it here'
EMPTY = 'No games here yet'
LOCKED = 'Favorites are locked in the settings'

# The menu shows this picture at half its height, so everything is drawn twice as high.
WIDTH, HEIGHT = 240, 142
TEXT_TOP = 56
CARD_WIDTH, CARD_HEIGHT, CARD_GAP = 54, 112, 6
# So many cards fit next to each other. If there are more, the strip slides.
VISIBLE_CARDS = 4
MOST_CARDS = 15
PNG_LEVEL = 3


def _card(game):
    """a file with nothing but three bytes for each dot, packed"""
    return library.art('card', game, 'z')


def _write_png(path, width, height, pixels):
    files.write_bytes(path, png.encode(width, height, pixels, level=PNG_LEVEL))


def _draw_text(text, jobs):
    pixels = bytearray(bytes(colors.BACKGROUND) * (WIDTH * HEIGHT))
    if not text:
        return pixels
    picture = glyphs.rich(text, jobs)
    left = (WIDTH - len(picture[0])) // 2
    for i, row in enumerate(picture):
        for x, dot in enumerate(row, left):
            if dot and 0 <= x < WIDTH:
                color = bytes(colors.WORDS['teal'] if dot == glyphs.INK else dot)
                for y in (TEXT_TOP + 2 * i, TEXT_TOP + 2 * i + 1):
                    at = (y * WIDTH + x) * 3
                    pixels[at:at + 3] = color
    return pixels


def _draw_strip(games):
    """(width, pixels) of the cards side by side"""
    step = CARD_WIDTH + CARD_GAP
    left = (WIDTH - len(games) * step + CARD_GAP) // 2
    width = WIDTH
    if len(games) > VISIBLE_CARDS:
        # Its start is there again at the end, so that it can slide around and around.
        left = 0
        width += len(games) * step
        games = games + games[:VISIBLE_CARDS]
    pixels = bytearray(bytes(colors.BACKGROUND) * (width * CARD_HEIGHT))
    for i, game in enumerate(games):
        card = zlib.decompress(files.read_bytes(_card(game)))
        for y in range(CARD_HEIGHT):
            at = (y * width + left + i * step) * 3
            pixels[at:at + CARD_WIDTH * 3] = card[y * CARD_WIDTH * 3:(y + 1) * CARD_WIDTH * 3]
    return width, pixels


def _text(count, about, favorites):
    if count:
        return ''
    if not favorites:
        return EMPTY
    return LOCKED if lock.load()['fav'] == lock.SHUT else about


def _signature(version, text, jobs, games):
    """What decides how the picture looks. Kept in a file: an update must not change how it is written."""
    own_cards = [path for path in map(_card, games) if path.startswith(library.OWN)]
    return '%sf%s%s%s%s' % (version, jobs if '{' in text else '', text, ' '.join(games),
                            ''.join(str(os.path.getmtime(path)) for path in own_cards))


def make(target, games, count, about, favorites=False, version=None):
    """Writes the picture `target` and, next to it, the strip of the cards of `games`. Returns `target`.

    count: how many games the category has. about: the words for an empty Favorites. With a version nothing is drawn
    if everything is the way it was last time.
    """
    name = target[:-4]
    strip, signature_file = name + '-strip.png', name + '.sig'
    text = _text(count, about, favorites)
    jobs = controls.load()
    signature = _signature(version, text, jobs, games)
    if version is not None and files.read_text(signature_file, None) == signature:
        return target
    _write_png(target, WIDTH, HEIGHT, _draw_text(text, jobs))
    if games:
        width, pixels = _draw_strip(games)
        _write_png(strip, width, CARD_HEIGHT, pixels)
    elif os.path.exists(strip):
        # It would cover the text.
        os.remove(strip)
    if version is not None:
        files.write_text(signature_file, signature)
    return target


def main():
    target, *games = sys.argv[1:]
    with_card = [game for game in games if os.path.exists(_card(game))]
    make(target, with_card[:MOST_CARDS], len(games), FAV, True)


if __name__ == '__main__':
    main()
