"""The menu's list of games.

That is a folder of links and a picture for each category, and gamelist.xml with everything the menu shows about them.
"""
import glob
import os
import re
import shutil
from collections import namedtuple
from xml.sax.saxutils import escape

import controls
import files
import library
import panel
import paths
import small

FOLDER = paths.MENU + '/list'
GAMELIST = FOLDER + '/gamelist.xml'
PANELS = paths.MENU + '/panel'
# For the menu itself (CabView.h).
VIEW = paths.MENU + '/view.txt'
ART = paths.KIT + '/theme/art'

PANEL_LAYOUT = '10 '           # change when the picture layout changes
MOST_IN_PANEL = 15
MOST_HITS = 30

# folder: its name in the list, category: the id the pictures go by, sort: its own order, if it has one.
Shelf = namedtuple('Shelf', 'folder category name about games sort logo')


def _popularity(game):
    return -game['k'], game['y'], game['n']


def _name(game):
    return game['a']


def _shelf(folder, kind, category):
    """kind: how the games are grouped (own categories, maker, year ...), top = one that is always there"""
    logo = small.cat(category['logo']) if category['logo'] else ART + '/none.png'
    category_id = category['id'] if kind in ('top', 'mine') else kind + '.' + category['id']
    return Shelf(folder, category_id, category['name'], category['about'], category['l'], category['sort'], logo)


def _top_categories(choices, games, experimental, favorites):
    """{('top', id): category} for the ones that are always there: Favorites, Greatest Hits, A to Z, Experimental"""
    popular = sorted(games, key=_popularity)
    contents = {
        'fav': [game for game in popular if game['r'] in favorites],
        'hits': popular[:MOST_HITS],
        'az': sorted(games, key=_name),
        'other': sorted(experimental, key=_popularity),
    }
    top = {('top', category['id']): dict(category, l=contents[category['id']]) for category in library.top(choices)}
    top['top', 'fav']['about'] = top['top', 'fav']['about'] or panel.FAV
    return top


def _shelves(choices, games, experimental, favorites, kinds):
    """(all shelves from top to bottom, [(kind, name)] of the groupings the menu can show)

    Three places at the top (Favorites, Greatest Hits, A to Z unless the owner picked others) and Experimental at the
    end are always there. Between them are the categories of the grouping that is picked, or of all of them if a button
    changes it.
    """
    groupings = library.types(choices, sorted(games, key=_popularity), kinds)
    first = library.shelf(choices, groupings)
    by_key = _top_categories(choices, games, experimental, favorites)
    others = [key for key, category in by_key.items()
              if key[1] != 'other' and key not in first and not category['hide']]
    by_key.update({(kind, category['id']): category for kind, _, group in groupings for category in group})

    shelves = []
    for kind, category_id in first + others:
        name = category_id if kind == 'top' else kind + '_' + category_id
        shelves.append(_shelf('%02d-%s' % (len(shelves), name), kind, by_key[kind, category_id]))
    has_button = controls.load()['show'] != 'N'
    shown = [grouping for grouping in groupings if has_button or grouping[0] == choices['show']]
    start = len(shelves)
    for kind, _, group in shown:
        rest = [category for category in group if (kind, category['id']) not in first]
        for number, category in enumerate(rest, start):
            shelves.append(_shelf('%02d-%s.%s' % (number, kind, category['id']), kind, category))
    if not by_key['top', 'other']['hide']:
        shelves.append(_shelf('99-other', 'top', by_key['top', 'other']))
    return shelves, [(kind, name) for kind, name, _ in shown]


def _clear():
    """Takes the old list apart. Only links and folders this program made"""
    for folder, _, names in os.walk(FOLDER):
        for name in names:
            path = folder + '/' + name
            if os.path.islink(path):
                os.unlink(path)
    for name in os.listdir(FOLDER):
        path = FOLDER + '/' + name
        if re.match(r'\d\d-', name) and os.path.isdir(path):
            shutil.rmtree(path)
    os.makedirs(PANELS, exist_ok=True)
    for path in glob.glob(PANELS + '/fav-*.png'):
        # Left by the favorite button.
        if path != PANELS + '/fav-strip.png':
            os.unlink(path)


def _panel(shelf):
    """The picture of a category: a strip of its biggest games that slides by, or a line of text."""
    games = [game['x'] for game in shelf.games if os.path.exists(library.art('card', game['x'], 'z'))]
    if shelf.category == 'az' and len(games) > MOST_IN_PANEL:
        # A sample from A to Z.
        games = [games[i * len(games) // MOST_IN_PANEL] for i in range(MOST_IN_PANEL)]
    return panel.make('%s/%s.png' % (PANELS, shelf.category), games[:MOST_IN_PANEL], len(shelf.games), shelf.about,
                      shelf.category == 'fav', PANEL_LAYOUT)


def _folder_entry(shelf):
    return (
        f'<folder><path>./{shelf.folder}</path><name>{escape(shelf.name)}</name>'
        f'<sortname>{shelf.folder[:2]}</sortname><desc> </desc><thumbnail>{_panel(shelf)}</thumbnail>'
        f'<marquee>{shelf.logo}</marquee><publisher>{ART}/hint-open.png</publisher>'
        f'<genre>{escape(shelf.name)}</genre></folder>')


class _GameEntries:
    """Makes the entries of single games."""

    def __init__(self, games, experimental, favorites, kinds):
        self.kind_names = {kind: name for kind, name, _ in kinds}
        self.favorites = favorites
        self.experimental = {id(game) for game in experimental}
        ranked = sorted(games, key=_popularity) + sorted(experimental, key=_popularity)
        # Lets the favorite button put a game where it belongs.
        self.rating = {id(game): 1 - rank / (len(ranked) + 1) for rank, game in enumerate(ranked)}
        by_name = sorted(games + experimental, key=_name)
        self.name_order = {id(game): number for number, game in enumerate(by_name)}

    def entry(self, shelf, number, game):
        """number: its place in this category"""
        doubt = favorite = ''
        if id(game) in self.experimental:
            doubt = '%s (%s)' % (game['q'], self.kind_names[game['s']])
        elif game['r'] in self.favorites:
            favorite = '<favorite>true</favorite>'
        hint = 'hint-fine' if shelf.category == 'other' else 'hint-play'
        players = '1 player' if game['p'] < 2 or not game['t'] else 'Take turns'
        return (
            f'<game><path>./{shelf.folder}/{game["r"]}.zip</path><name>{escape(game["n"])}</name>'
            f'<sortname>{number:04d}{self.name_order[id(game)]:04d}</sortname><desc>{escape(doubt)}</desc>'
            f'<image>{library.art("shot", game["x"])}</image><thumbnail>{ART}/none.png</thumbnail>'
            f'<marquee>{small.logo(game["x"], game["n"])}</marquee><releasedate>{game["y"]}0101T000000</releasedate>'
            f'<developer>{escape(game["m"])}</developer><publisher>{ART}/{hint}.png</publisher>'
            f'<genre>{escape(shelf.name)}</genre><rating>{self.rating[id(game)]:.5f}</rating>'
            f'<players>{players}</players>{favorite}</game>')


def _write_view(shelves, groupings, choices):
    """How the menu starts, which groupings there are, and which categories keep their own order."""
    lines = ['show ' + choices['show'], 'sort ' + choices['sort']]
    lines += ['type %s %s' % grouping for grouping in groupings]
    lines += ['own %s %s' % (shelf.sort, shelf.folder) for shelf in shelves if shelf.sort]
    files.write_text(VIEW, '\n'.join(lines) + '\n')


def make(games, experimental, favorites, choices, kinds):
    """The whole menu.

    games, experimental: the ones that are here. favorites: set of game names. choices: cab-library.json.
    kinds: the cabinet's own categories [id, name, about].
    """
    _clear()
    shelves, groupings = _shelves(choices, games, experimental, favorites, kinds)
    entries = _GameEntries(games, experimental, favorites, kinds)
    lines = ['<?xml version="1.0"?>', '<gameList>']
    for shelf in shelves:
        os.makedirs(FOLDER + '/' + shelf.folder, exist_ok=True)
        lines.append(_folder_entry(shelf))
        for number, game in enumerate(shelf.games):
            os.symlink('%s/%s.zip' % (paths.ROMS, game['r']), '%s/%s/%s.zip' % (FOLDER, shelf.folder, game['r']))
            lines.append(entries.entry(shelf, number, game))
    lines.append('</gameList>')
    _write_view(shelves, groupings, choices)
    files.write_text(GAMELIST, '\n'.join(lines))
