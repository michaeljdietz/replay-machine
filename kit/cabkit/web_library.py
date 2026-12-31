"""The library on the phone page: categories, games, their pictures and sounds.

library.py knows the rules and library_changes.py makes the changes. This is the way to them from the page.
"""
import base64
import contextlib
import hashlib
import os
import re
import threading
import zlib

import files
import library
import library_changes
import music
import png
from library import own_categories, slug
from paths import KIT, MENU, ROMS, SHARE, SHM

APPROVED = SHARE + '/cab-approved.txt'  # experimental games that turned out to be fine
CHOSEN_VIEW = SHM + '/cab-view'  # what a player picked with the buttons
FAVORITES = MENU + '/favorites.txt'

PICTURE_NAME = re.compile(r'^[a-z0-9_-]{1,40}$')
SOUND_ENDINGS = ('mp3', 'm4a', 'ogg', 'wav')
MENU_WAIT = 20  # seconds until the menu starts again: there may be another change
BIGGEST = 30  # games in Greatest Hits
MOST_ORDERED = 400
MOST_FOUND = 8

SIZES = {'shot': (120, 120), 'tile': (144, 54), 'cat': (144, 54)}
# The little picture for the strip over a category: the screenshot over the logo.
CARD_WIDTH, CARD_HEIGHT = 54, 112
CARD_BYTES = CARD_WIDTH * CARD_HEIGHT * 3
CARD_PARTS = {'shot': (9, 0, 36, 72), 'tile': (0, 88, 54, 24)}  # x, y, width, height
BACKGROUND = bytes((27, 15, 30))


class Catalog:
    """Everything the page can see and change about the games.

    settings: a web_settings.SettingsProgram. cab: a web_cab.Cab.
    """

    def __init__(self, settings, cab):
        self.lock = threading.Lock()  # one change at a time
        self._settings = settings
        self._cab = cab
        self._found = {}  # id: path of a picture on the internet
        self._changes = {
            'view': self._change_view,
            'shelf': self._change_shelf,
            'cat': self._change_category,
            'newcat': self._add_category,
            'newtype': self._add_type,
            'reset': self._reset,
            'order': self._order_categories,
            'member': self._set_member,
            'game': self._change_game,
            'nopicture': self._forget_picture,
            'nologo': self._forget_logo,
            'nomusic': self._forget_music,
            'picture': self._save_picture,
        }

    def games_changed(self, menu_wait=MENU_WAIT):
        self._settings.restart_menu(menu_wait, new_games=True)
        self._cab.forget_games()

    # ---- what there is

    @staticmethod
    def _games_here():
        """(all games that are on the card, categories of the cabinet's own list, all games of that list, settings)"""
        made = library.base()
        settings = library.load()
        games = library.tune(library.pick(made['games'], ROMS), settings)
        here = [game for game in games if os.path.exists(_zip_file(game))]
        return here, made['cats'], made['games'], settings

    def overview(self):
        """All that the page needs to show the library."""
        here, kinds, listed, settings = self._games_here()
        approved = {line.split('#')[0].strip() for line in files.read_text(APPROVED).splitlines()}
        games = sorted(here, key=lambda game: (-game['k'], game['y'], game['n']))
        visible = [game for game in games if not game.get('hid')]
        experimental = [game for game in visible if game.get('q') and game['r'] not in approved]
        shown = [game for game in visible if not game.get('q') or game['r'] in approved]
        types = library.types(settings, shown, kinds, every=True)
        useful = [(type_id, name, [category for category in categories if not category.get('hide') and category['l']])
                  for type_id, name, categories in types]
        return {
            'show': settings['show'],
            'sort': settings['sort'],
            'shows': library.type_names(settings),
            'sorts': library.SORT,
            'shelf': ['.'.join(place) for place in library.shelf(settings, useful)],
            'types': [{'t': type_id, 'n': name, 'own': int(type_id not in dict(library.SHOW)),
                       'cats': [_describe_category(settings, type_id, category) for category in categories]}
                      for type_id, name, categories in types],
            'top': _describe_top(settings, shown, experimental),
            'kinds': [[id_, name] for id_, name, _ in kinds],
            'few': library.FEW,
            'games': [_describe_game(game, library.as_dict(settings.get('games'))) for game in games],
            'rest': _not_in_menu(here, listed),
            'sound': music.load()[0],
        }

    # ---- changes

    def change(self, request):
        """One change. Returns what the page needs to know about it. Raises an error if the request makes no sense."""
        what = request.get('do')
        game = _text(request, 'x')
        if game and not PICTURE_NAME.match(game):
            raise ValueError('name')
        action = self._changes.get(what) if isinstance(what, str) else None
        if not action:
            raise ValueError(what)
        with self.lock:
            answer = action(request)
        self.games_changed()
        return dict({'ok': True}, **answer or {})

    @staticmethod
    def _change_view(request):
        library.save(**{key: request[key] for key in ('show', 'sort') if isinstance(request.get(key), str)})
        _remove(CHOSEN_VIEW)

    @staticmethod
    def _change_shelf(request):
        library.save(shelf=[str(place)[:60] for place in request['l']][:library.SHELF_PLACES])

    @staticmethod
    def _change_category(request):
        library_changes.change_category(_text(request, 't'), _text(request, 'c'), request['new'])

    @staticmethod
    def _add_category(request):
        return {'id': library_changes.add_category(_text(request, 't'), request['name'])}

    @staticmethod
    def _add_type(request):
        return {'id': library_changes.add_type(request['name'])}

    def _reset(self, request):
        type_id, category_id, game = (_text(request, key) for key in ('t', 'c', 'x'))
        library_changes.reset(type_id, category_id, game)
        if category_id:
            _remove(_logo_file(type_id, category_id))
        if game:
            self._remove_picture('shot', game)
            self._remove_picture('tile', game)
            _remove_sounds(game)

    @staticmethod
    def _order_categories(request):
        library_changes.order_categories(_text(request, 't'), [str(id_) for id_ in request['l']][:MOST_ORDERED])

    @staticmethod
    def _set_member(request):
        library_changes.set_member(slug(_text(request, 't')), slug(_text(request, 'c')), _text(request, 'x'),
                                   bool(request.get('on')))

    @staticmethod
    def _change_game(request):
        library_changes.change_game(_text(request, 'x'), request['new'])

    def _forget_picture(self, request):
        self._remove_picture(request['kind'], _text(request, 'x'))

    @staticmethod
    def _forget_logo(request):
        _remove(_logo_file(_text(request, 't'), _text(request, 'c')))

    @staticmethod
    def _forget_music(request):
        _remove_sounds(_text(request, 'x'))

    def remove_music(self, game):
        with self.lock:
            _remove_sounds(game)

    # ---- pictures

    @staticmethod
    def _save_picture(request):
        """The page has made it to size: up to 256 colors and a number for each dot.

        Nothing in it has to be understood here, only counted.
        """
        kind = request['kind']
        width, height = SIZES[kind]
        palette, alpha, pixels = (base64.b64decode(request[key]) for key in ('pal', 'alpha', 'px'))
        colors = len(palette) // 3
        if (len(pixels) != width * height or not 1 <= colors <= 256 or len(palette) != colors * 3
                or len(alpha) != colors or max(pixels) >= colors):
            raise ValueError('picture')
        data = png.encode(width, height, pixels, png.PALETTE, palette, alpha, level=9)
        if kind == 'cat':
            _write(_logo_file(request['t'], request['c']), data)
            return
        card_part = base64.b64decode(request['raw'])
        _, _, part_width, part_height = CARD_PARTS[kind]
        game = request['x']
        if not PICTURE_NAME.match(game) or len(card_part) != part_width * part_height * 3:
            raise ValueError('picture')
        _write(_picture_file(kind, game), data)
        _update_card(game, kind, card_part)

    @staticmethod
    def _remove_picture(kind, game):
        if kind not in CARD_PARTS:
            raise ValueError(kind)
        _remove(_picture_file(kind, game))
        _update_card(game, kind, None)

    # ---- how a game plays, and pictures from the internet

    def setup(self, request):
        """The features of one game (gameset.py), through the settings program."""
        # A game that isn't here ends in StopIteration.
        game = next(game for game in self._games_here()[0] if game['x'] == request['x'])
        choice = {key: request[key] for key in ('row', 'at') if key in request}
        return self._settings.ask(do='game', what=request['do'], path=_zip_file(game), **choice)

    def find_pictures(self, request):
        import shots  # hardly ever needed, and the settings program loads this file too: it has to start fast
        try:
            found = shots.find('MAME', str(request.get('words', ''))[:60], MOST_FOUND)
        except shots.Offline:
            return {'ok': False, 'note': 'The cab is not on the internet right now.'}
        answer = []
        for name, kind, path in found:
            id_ = hashlib.sha1(path.encode()).hexdigest()[:16]
            self._found[id_] = path
            answer.append({'n': name, 'kind': kind, 'id': id_})
        return {'ok': True, 'l': answer}

    def found_picture(self, id_):
        """Only pictures that a search has found: the page can't make the cabinet fetch anything else."""
        import shots  # see find_pictures
        if id_ not in self._found:
            return None
        try:
            data = shots.get(self._found[id_])
        except shots.Offline:
            return None
        return data if data.startswith(png.SIGNATURE) else None


def picture_file(kind, name):
    """The file for an address like /tile/NAME.png or /cat/TYPE.ID.png. None = there is no such address.

    A logo is the owner's tile, if there is one, or else the big lettering.
    """
    if '.' in name:
        return library.logo(*name.split('.')) if kind == 'cat' else None
    if kind == 'logo' and os.path.exists(_picture_file('tile', name)):
        kind = 'tile'
    return library.art(kind, name)


def _text(request, key):
    return request[key] if isinstance(request.get(key), str) else ''


# ---- the parts of the overview

def _changed_at(path):
    """When the owner changed the file. 0 = it is the cabinet's. The page puts it in the address of a picture."""
    return int(os.path.getmtime(path)) if path.startswith(library.OWN) else 0


def _picture_stamp(kind, game):
    path = library.art(kind, game['x'])
    return _changed_at(path) if os.path.exists(path) else -1


def _describe_category(settings, type_id, category):
    logo = _changed_at(category['logo']) if category['logo'] else -1
    return {
        'id': category['id'],
        'n': category['name'],
        'about': category['about'],
        'hide': int(bool(category.get('hide'))),
        'sort': category['sort'],
        'rule': category.get('rule'),
        'add': sorted(category.get('add', ())),
        'drop': sorted(category.get('drop', ())),
        'order': category.get('order', []),
        'g': [game['x'] for game in category.get('l', ())],
        'own': int(bool(category.get('own'))),
        'ch': int(category['id'] in own_categories(settings, type_id) or logo > 0),
        'logo': logo,
    }


def _describe_top(settings, shown, experimental):
    favorites = set(files.read_text(FAVORITES).split())
    games = {
        'fav': [game for game in shown if game['r'] in favorites],
        'hits': shown[:BIGGEST],
        'az': shown,
        'other': experimental,
    }
    return [dict(_describe_category(settings, 'top', category), g=[game['x'] for game in games[category['id']]])
            for category in library.top(settings)]


def _describe_game(game, changes):
    shot, tile = _picture_stamp('shot', game), _picture_stamp('tile', game)
    return {
        'x': game['x'], 'r': game['r'], 'n': game['n'], 'y': game['y'], 'm': game['m'],
        'mm': game.get('mm', [game['m']]), 'gn': game.get('gn', ''), 'p': game['p'],
        'hide': game.get('hid', 0), 'new': game.get('new', 0),
        'ch': int(game['x'] in changes or shot > 0 or tile > 0),
        'shot': shot, 'tile': tile, 'mus': int(library.OWN in music.clip(game['x'])),
    }


def _not_in_menu(here, listed):
    """The files on the card that the emulator knows, but that are not in the menu."""
    in_menu = {game['x'] for game in here} | {game['r'] for game in here}
    unlisted = library.unlisted_games()
    belongs_to = _titles_of_versions(listed, unlisted.pop('', {}))
    names = sorted(os.listdir(ROMS)) if os.path.isdir(ROMS) else []
    rest = []
    for rom in (name[:-4] for name in names if name.endswith('.zip')):
        if rom in unlisted and rom not in in_menu:
            facts = unlisted[rom]
            control = facts[library.KNOWN_CONTROL]
            rest.append({
                'x': rom, 'n': facts[library.KNOWN_TITLE], 'y': facts[library.KNOWN_YEAR],
                'm': facts[library.KNOWN_MAKER],
                'of': belongs_to.get(rom) or belongs_to.get(facts[library.KNOWN_PARENT]) or '',
                'c': '' if 'joy' in control else control})
    return rest


def _titles_of_versions(games, parents):
    """{zip file name: title} for all versions of the listed games, and for the parents of those."""
    titles = {}
    for game in games:
        for version in (game['x'], game.get('f'), game.get('z')):
            if version:
                titles.setdefault(version, game['n'])
                if version in parents:
                    titles.setdefault(parents[version], game['n'])
    return titles


# ---- the owner's files

def _zip_file(game):
    return '%s/%s.zip' % (ROMS, game['r'])


def _picture_file(kind, game):
    return '%s/%s/%s.png' % (library.OWN, kind, game)


def _logo_file(type_id, category_id):
    return '%s/cat/%s.%s.png' % (library.OWN, slug(type_id), slug(category_id))


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    files.write_bytes(path, data)


def _remove(path):
    with contextlib.suppress(OSError):  # there was none
        os.remove(path)


def _remove_sounds(game):
    for ending in SOUND_ENDINGS:
        _remove('%s/music/%s.%s' % (library.OWN, game, ending))


def _read_card(path):
    try:
        data = zlib.decompress(files.read_bytes(path))
    except (OSError, zlib.error):
        return None
    return data if len(data) == CARD_BYTES else None


def _update_card(game, kind, pixels):
    """Puts a new screenshot or logo on the little picture. None = the cabinet's own again."""
    path = '%s/card/%s.z' % (library.OWN, game)
    original = _read_card('%s/art/card/%s.z' % (KIT, game)) or BACKGROUND * (CARD_WIDTH * CARD_HEIGHT)
    card = bytearray(_read_card(path) or original)
    x, y, width, height = CARD_PARTS[kind]
    size = width * 3
    for line in range(height):
        start = ((y + line) * CARD_WIDTH + x) * 3
        card[start:start + size] = (pixels[line * size:(line + 1) * size] if pixels
                                    else original[start:start + size])
    if any(os.path.exists(_picture_file(part, game)) for part in CARD_PARTS):
        _write(path, zlib.compress(bytes(card), 6))
    else:
        _remove(path)
