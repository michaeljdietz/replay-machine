"""Settings > Game menu"""
import os
from contextlib import suppress

import library
import look
import paths
import simple
import ui

ENDS = [(0, 'TOP'), (1, 'BOTTOM')]
PLAYERS_VIEW = paths.SHM + '/cab-view'  # another grouping or order that a player picked with the buttons
MODE, STYLE, TILES, LOGOS = 0, 1, 2, 3  # the places in cab-simple.txt, see simple.py
CAROUSEL_STYLE, LOGO_STYLE = 1, 2


def regroup(**changes):
    library.save(**changes)
    with suppress(OSError):             # nobody picked one
        os.remove(PLAYERS_VIEW)


def grouping_rows():
    now = library.load()
    known = dict(library.SHOW)
    own = [(kind, str(details.get('name') or kind)[:20].upper()) for kind, details in now['types'].items()
           if kind not in known and isinstance(details, dict)]
    return [
        ui.setting('GROUP GAMES BY', library.SHOW + own, now['show'], lambda value: regroup(show=value)),
        ui.setting('SORT GAMES BY', library.SORT, now['sort'], lambda value: regroup(sort=value)),
    ]


def favorites_rows():
    """The menu of just the favorites, see simple.py."""
    now = simple.load()
    has_favorites = bool(simple.favorites())

    def put(place, value):
        saved = list(now)
        saved[place] = value
        simple.save(*saved)

    def set_mode(only_favorites):
        put(MODE, only_favorites)
        simple.mode('simple' if only_favorites else 'full')
        return 'NO FAVORITES YET: PRESS {fav} ON A GAME' if only_favorites and not has_favorites else None

    result = [
        ui.setting('MENU SHOWS    {S}{+}{switch}', [(0, 'ALL GAMES'), (1, 'JUST FAVORITES')], now[MODE], set_mode,
                   'MENU SHOWS'),
        ui.setting('FAVORITES LOOK LIKE', [(0, 'TILES'), (LOGO_STYLE, 'LOGOS'), (CAROUSEL_STYLE, 'CAROUSEL')],
                   now[STYLE], lambda value: put(STYLE, value)),
    ]
    if now[STYLE] != CAROUSEL_STYLE:
        place, counts = (LOGOS, simple.LOGOS) if now[STYLE] == LOGO_STYLE else (TILES, simple.MOST)
        result.append(ui.Row(
            'FAVORITES PER SCREEN', str(now[place]),
            ui.Slider('FAVORITES PER SCREEN', counts, now[place], str, lambda value: put(place, value))))
    return result


def look_rows():
    details, button_hints = look.load()
    return [
        ui.setting('GAME DETAILS', ENDS, details, lambda value: look.save(value, button_hints)),
        ui.setting('BUTTON HINTS', ENDS, button_hints, lambda value: look.save(details, value)),
        ui.setting('LONG LISTS', [(1, 'TURN PAGES'), (0, 'SCROLL')], look.pages(),
                   lambda value: look.save(details, button_hints, value)),
    ]


def rows():
    return grouping_rows() + favorites_rows() + look_rows()
