#!/usr/bin/env python3
"""Makes the theme of the menu: theme/*.xml, and for each a .txt with the numbers that other programs need (look.py).

This runs on the developer's computer, not on the cabinet: it needs PIL. Positions are in dots of the screen, which is
240 wide and 320 high. Everything readable stays inside x 8-232, y 10-310: the part of the tube that the games use too.
"""
import os
from collections import namedtuple

from PIL import Image, ImageDraw

THEME = os.path.dirname(os.path.abspath(__file__)) + '/theme/'
WIDTH, HEIGHT = 240, 320
HEADER = 32                    # height of the shelf for the first row

# The big letters are for titles, the small ones for everything else.
BIG_FONT = '<fontPath>./art/PressStart2P.ttf</fontPath>'
SMALL_FONT = '<fontPath>./art/Tiny5.ttf</fontPath>'

YELLOW, WHITE, CREAM, TEAL, GRAY = 'FFC531', 'FFFFFF', 'E8D8C8', '25D0C8', 'A08A90'
BACKGROUND, DIVIDER, STRIPES = '1B0F1EFF', '4A3054FF', ('FF5A2AFF', 'FFC531FF', '25B7B0FF')
SHELF_TOP, SHELF_BOTTOM, SHELF_EDGE = (92, 38, 84), (54, 26, 62), (150, 84, 130)

# Logos come ready-made, 66 dots across, in tiles of 68. The selected one is drawn at the same size, only its frame is
# bigger: 74.
SELECTED_ZOOM = 74 / 68

# Parts that the menu would show by itself and that have no place here.
UNUSED = ('logoText', 'md_lbl_rating', 'md_lbl_releasedate', 'md_lbl_developer', 'md_lbl_publisher', 'md_lbl_genre',
          'md_lbl_players', 'md_lbl_lastplayed', 'md_lbl_playcount', 'md_playcount')

# Lines from the top of the screen. details: title, picture, year, maker. stripes: the colored lines. shelf: backdrop
# of the first row. logos: that row on a game page, logos_height: all six rows together, gap: between them,
# first_row_up: how far the first one moves up onto its shelf. hints: what the buttons do, divider: the thin line there.
Look = namedtuple('Look', 'details stripes shelf logos logos_height gap first_row_up hints divider')


def _details_top(down, hints, divider):
    return Look(10 + down, 95 + down, 101 + down, 110 + down, 173, 5.6, 5, hints, divider)


def _details_bottom(down, hints, divider):
    return Look(208 + down, 194 + down, 6 + down, 16 + down, 167, 5.2, 6, hints, divider)


# Groups need more air between them than inside them.
LOOKS = {
    'details-top hints-bottom': _details_top(0, 296, 291),
    'details-top hints-top': _details_top(21, 4, 23),
    'details-bottom hints-bottom': _details_bottom(0, 296, 291),
    'details-bottom hints-top': _details_bottom(20, 4, 23),
}
STANDARD = 'details-top hints-bottom'


def _pair(x, y):
    """A position or a size as the theme wants it: parts of the screen."""
    return f'{x / WIDTH:.5f} {y / HEIGHT:.5f}'


def _place(x, y, width, height):
    return f'<pos>{_pair(x, y)}</pos><size>{_pair(width, height)}</size>'


def _font(font, size, color):
    return f'{font}<fontSize>{size / HEIGHT:.5f}</fontSize><color>{color}</color>'


def _bar(name, x, y, width, height, color):
    return (f'<image name="{name}" extra="true">{_place(x, y, width, height)}<path>./art/white.png</path>'
            f'<color>{color}</color><zIndex>1</zIndex></image>\n')


def _bars(look):
    """The background and the lines on it."""
    bars = [_bar('bg', 0, 0, WIDTH, HEIGHT, BACKGROUND), _bar('div', 16, look.divider, 208, 1, DIVIDER)]
    for number, color in enumerate(STRIPES):
        bars.append(_bar(f'b{number + 1}', 0, look.stripes + 2 * number, WIDTH, 2, color))
    return ''.join(bars)


def _tile(name, padding, color, picture):
    return (f'<gridtile name="{name}"><padding>{padding}</padding><imageColor>{color}</imageColor>'
            f'<backgroundImage>./art/{picture}</backgroundImage><backgroundColor>FFFFFFFF</backgroundColor></gridtile>')


def _logo_grid(look):
    return '\n'.join((
        f'<imagegrid name="gamegrid">{_place(14, look.logos, 212, look.logos_height)}'
        f'<margin>{_pair(4, look.gap)}</margin><padding>0 0 0 0</padding><autoLayout>3 6</autoLayout>'
        f'<autoLayoutSelectedZoom>{SELECTED_ZOOM:.6f}</autoLayoutSelectedZoom><imageSource>marquee</imageSource>'
        '<animate>false</animate><zIndex>20</zIndex></imagegrid>',
        _tile('default', '1.001 1', 'FFFFFFD9', 'none.png'),
        _tile('selected', '4 2', 'FFFFFFFF', 'sel.png'),
    ))


def _hidden():
    """Everything unused goes to a place outside the screen."""
    texts = ''.join(f'<text name="{name}"><pos>2 2</pos></text>' for name in UNUSED)
    return (
        f'<text name="md_players">{_font(SMALL_FONT, 8, CREAM)}<pos>2 2</pos></text>\n{texts}\n'
        '<rating name="md_rating"><pos>2 2</pos></rating><datetime name="md_lastplayed"><pos>2 2</pos></datetime>'
        '<image name="md_marquee"><pos>2 2</pos><maxSize>0.4 0.2</maxSize><visible>false</visible></image>'
        '<image name="logo"><pos>2 2</pos></image>\n'
        '<helpsystem name="help"><pos>0 1.9</pos></helpsystem>')


def _details(look):
    """Title, picture, name, year, maker and description of the selected game or category."""
    top = look.details
    return '\n'.join((
        f'<image name="header_band"><origin>0 0</origin>{_place(0, look.shelf, WIDTH, HEADER)}'
        '<path>./art/band.png</path><zIndex>5</zIndex></image>',

        f'<text name="md_genre">{_font(BIG_FONT, 8, YELLOW)}{_place(8, top, 224, 10)}'
        '<alignment>center</alignment><forceUppercase>1</forceUppercase><zIndex>40</zIndex></text>',

        f'<video name="md_video">{_place(120, top + 46.5, WIDTH, 71)}<delay>0</delay>'
        '<showSnapshotNoVideo>true</showSnapshotNoVideo><showSnapshotDelay>true</showSnapshotDelay>'
        '<zIndex>30</zIndex></video>',

        f'<image name="md_image"><origin>0.5 0.5</origin><pos>{_pair(38, top + 46.9)}</pos>'
        f'<maxSize>{_pair(59.8, 59.8)}</maxSize><zIndex>10</zIndex></image>',

        f'<text name="md_name">{_font(BIG_FONT, 8, YELLOW)}{_place(76, top + 19, 156, 24)}'
        '<alignment>left</alignment><zIndex>10</zIndex></text>',

        f'<datetime name="md_releasedate">{_font(BIG_FONT, 16, WHITE)}<format>%Y</format>'
        f'{_place(76, top + 44, 156, 17)}<zIndex>10</zIndex></datetime>',

        f'<text name="md_developer">{_font(SMALL_FONT, 8, CREAM)}{_place(76, top + 61, 156, 9)}'
        '<forceUppercase>1</forceUppercase><zIndex>10</zIndex></text>',

        f'<text name="md_description">{_font(SMALL_FONT, 8, TEAL)}{_place(76, top + 71, 156, 24)}'
        '<forceUppercase>1</forceUppercase><zIndex>10</zIndex></text>',

        f'<text name="md_publisher">{_font(SMALL_FONT, 8, GRAY)}{_place(8, 2000, 224, 9)}'
        '<alignment>center</alignment><zIndex>40</zIndex></text>',
    ))


def _system_view(look):
    """The page before the first one. It never stays, so it is as empty as it can be."""
    return (
        f'{_bars(look)}<carousel name="systemcarousel"><type>horizontal</type><pos>0 0.4</pos><size>1 0.2</size>'
        '<color>00000000</color><logoSize>0.9 0.1</logoSize><maxLogoCount>1</maxLogoCount></carousel>'
        f'<text name="logoText">{_font(BIG_FONT, 16, YELLOW)}<alignment>center</alignment></text>'
        f'<text name="systemInfo">{_font(SMALL_FONT, 8, WHITE)}<backgroundColor>00000000</backgroundColor></text>'
        '<helpsystem name="help"><pos>0 1.9</pos></helpsystem>')


def make(look):
    """The whole theme as text."""
    games = f'{_bars(look)}{_logo_grid(look)}\n\n{_details(look)}\n{_hidden()}'
    return (f'<theme><formatVersion>7</formatVersion>\n<view name="system">{_system_view(look)}</view>\n'
            f'<view name="basic,detailed,video,grid">{games}</view>\n</theme>\n')


def _numbers(look):
    """For the menu: line of the game pictures, of the hints and of a message (always at the top), whether something at
    the top has to make room for it, and how far the first row moves up.
    """
    hints_at_top = look.hints < 100
    message = 1 if hints_at_top else 3
    makes_room = hints_at_top or look.details < 100
    return '%g %g %g %d %g' % (look.details + 20, look.hints, message, makes_room, look.first_row_up)


def _write(name, text):
    with open(THEME + name, 'w', encoding='utf-8') as file:
        file.write(text)


def _make_pictures():
    Image.new('RGB', (4, 4), (255, 255, 255)).save(THEME + 'art/white.png')
    # Backdrop of the first row: a lighter shelf, fading down, closed by a thin line.
    height, edge = 4 * HEADER, 122
    band = Image.new('RGB', (4, height))
    draw = ImageDraw.Draw(band)
    for y in range(height):
        part = y / (height - 1)
        color = tuple(round(top + (bottom - top) * part) for top, bottom in zip(SHELF_TOP, SHELF_BOTTOM))
        draw.line((0, y, 3, y), fill=color)
    draw.rectangle((0, edge, 3, height - 1), fill=SHELF_EDGE)
    band.save(THEME + 'art/band.png')


def main():
    _make_pictures()
    for name, look in LOOKS.items():
        file = name.replace(' ', '_')
        _write(file + '.xml', make(look))
        _write(file + '.txt', _numbers(look))
    _write('theme.xml', make(LOOKS[STANDARD]))


if __name__ == '__main__':
    main()
