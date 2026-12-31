#!/usr/bin/env python3
"""What the menu shows: ways to group the games (own categories, genre, publisher, year), their categories, the order.

The owner's changes are in cab-library.json, which updates never touch. A category is a rule, so a new game finds its
place by itself:

    {"show": "mine", "sort": "pop", "shelf": ["top.fav", "top.hits", "mine.maze"],
     "types": {"maker": {"cats": {"konami": {
         "name": .., "about": .., "hide": 1, "at": 3, "rule": {"maker": ["Konami"], "year": [1980, 1989]},
         "add": [game], "drop": [game], "sort": "own", "order": [game]}}}},
     "games": {game: {"n": title, "y": year, "m": publisher, "gn": genre, "hide": 1, "show": 1}}}

Everything is optional. For a category that comes with the cabinet only the differences are written down. All lines of a
rule must fit, and for each line one of its values:

    maker    publishers
    genre    the emulator's own names, from their start: "Shooter" or "Shooter / Flying"
    kind     ids of the cabinet's own categories
    players  numbers
    way      "tall" or "wide"
    year     [from, to]

The owner's pictures and sounds are in the folder "library" next to that file: cat/TYPE.ID.png for categories, and shot,
tile, logo, card and music, where the files have the picture name of the game.

A game is a dictionary with short keys, because games.json holds hundreds of them:

    r   name of its zip file               x   its picture name: the usual zip file name, whatever version is there
    n   title                              a   title to sort by
    y   year                               m   publisher, mm = all of them
    gn  the emulator's genre               s   id of the cabinet's own category
    p   players, t = they take turns       v   1 = made for an upright screen
    k   how popular it was                 q   1 = experimental
    f   file name of the overseas version  z   file name of the version for the newer emulator, e = that one is used
    mk  checksum of a file only the newer dump has, fz = without it the overseas version is better
    hid 1 = hidden by the owner            new 1 = not on the cabinet's own list

library_changes.py makes the changes.
"""
import os
import re
import sys
import zipfile

import files
import lettering
from paths import KIT, ROMS, SHARE

FILE = SHARE + '/cab-library.json'
OWN = SHARE + '/library'

# The categories that are always there: id, name, a line about it.
TOP = [
    ('fav', 'Favorites', ''),
    ('hits', 'Greatest Hits', 'The biggest of all time'),
    ('az', 'A to Z', 'Every game by name'),
    ('other', 'Experimental', 'Small text blurs on this screen'),
]
# The ways to group the games that come with the cabinet, and the orders.
SHOW = [('mine', 'CATEGORY'), ('genre', 'STANDARD GENRE'), ('maker', 'PUBLISHER'), ('year', 'YEAR')]
SORT = [('pop', 'POPULARITY'), ('az', 'NAME'), ('year', 'YEAR')]
SORT_IDS = ('pop', 'az', 'year')

# What the owner can change about a category.
CATEGORY_KEYS = ('name', 'about', 'hide', 'at', 'rule', 'add', 'drop', 'sort', 'order')
LONGEST_NAME, LONGEST_ABOUT, LONGEST_TYPE_NAME = 40, 60, 20
LONGEST_TITLE, LONGEST_MAKER, LONGEST_GENRE = 48, 24, 60

FEW = 4  # a publisher with fewer games goes to More Publishers
SHELF_PLACES = 3
LAST = 100  # added to the place of the category for everything else
NO_PLACE = 9999

# The standard genres: id, name, a line about it, how the emulator's genre starts. A game goes to the first that fits.
GENRES = [
    ('flyup', 'Vertical Flyers', 'Fly up the screen', ['Shooter / Flying Vertical']),
    ('flyside', 'Horizontal Flyers', 'Fly left to right', ['Shooter / Flying Horizontal']),
    ('gallery', 'Gallery Shooters', 'Everything comes from above', ['Shooter / Gallery']),
    ('walk', 'Shooters On Foot', 'Walk, aim, fire', ['Shooter / Walking', 'Shooter / Field']),
    ('deep', '3-D Shooters', 'Shoot into the screen', [
        'Shooter / 3rd', 'Shooter / 1st', 'Shooter / Flying 1st', 'Shooter / Flying (chase',
        'Shooter / Driving 1st', 'Shooter / Driving (chase']),
    ('shoot', 'Other Shooters', 'Tanks, boats and the rest', ['Shooter']),
    ('platshoot', 'Platform Shooters', 'Run, jump and shoot', ['Platform / Shooter']),
    ('platfight', 'Platform Fighters', 'Run, jump and hit', ['Platform / Fighter']),
    ('plat', 'Platformers', 'Run and jump', ['Platform', 'Climbing']),
    ('mazes', 'Mazes', 'Find the way', ['Maze']),
    ('fight', 'Fighters', 'Fists and feet', ['Fighter']),
    ('puzzle', 'Puzzles', 'Think fast', ['Puzzle']),
    ('drive', 'Driving', 'On wheels', ['Driving']),
    ('sport', 'Sports', 'Play ball', ['Sports']),
    ('rest', 'Everything Else', 'Fits nowhere else', None),
]

# The cabinet's own categories when there is no games.json: id, name, a line about it.
CATEGORIES = [
    ['maze', 'Maze Craze', 'Run around a maze or dungeon'],
    ['ladder', 'Jump & Climb', 'Hop, climb and dodge'],
    ['run', 'Run & Jump', 'Get to the end of the level'],
    ['side', 'Run & Gun', 'On foot with a gun'],
    ['hack', 'Hack & Slash', 'On foot with a blade'],
    ['brawl', "Beat 'Em Ups", 'Take on the whole gang'],
    ['fixed', 'Fixed Shooters', 'Slide along the bottom and fire'],
    ['vshoot', 'Vertical Shooters', 'Fly up the screen'],
    ['sshoot', 'Side Shooters', 'Fly left to right'],
    ['omni', 'Omni Shooters', 'Turn and fire any way you like'],
    ['rail', '3-D Shooters', 'Fly into the screen'],
    ['main', 'Arena Fighters', 'One opponent at a time'],
    ['game', 'Sports', 'Play ball'],
    ['race', 'Racing', 'Cars, bikes and one horse'],
    ['skill', 'Skill & Puzzle', 'Quick hands or quick thinking'],
]
# Zip files that are parts of machines, not games.
MACHINE_PARTS = ('neogeo', 'pgm', 'cvs', 'decocass', 'playch10', 'skns', 'megatech', 'megaplay', 'nss', 'konamigx',
                 'stvbios')

# Where things are in a line of known.json, see meta.py.
KNOWN_TITLE, KNOWN_YEAR, KNOWN_MAKER, KNOWN_CONTROL, KNOWN_PARENT = 0, 1, 2, 11, 12


# ---- the owner's file, and careful reading of it: it can be edited by hand

def as_dict(value):
    return value if isinstance(value, dict) else {}


def number(value, default):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else default


def tidy_text(value, longest, default=''):
    """One line without strange characters or double spaces, or the default if nothing is left."""
    if not isinstance(value, str):
        return default
    printable = ''.join(char for char in value if char.isprintable())
    return re.sub(r'\s+', ' ', printable).strip()[:longest] or default


def slug(name):
    """A name as a short id that is safe in file names and addresses."""
    return re.sub(r'[^a-z0-9]+', '', name.lower())[:20] or 'x'


def load():
    """The owner's choices. The way to group, the order and the types are always valid."""
    settings = as_dict(files.read_json(FILE))
    types_ = as_dict(settings.get('types'))
    if settings.get('show') not in dict(SHOW) and settings.get('show') not in types_:
        settings['show'] = 'mine'
    if settings.get('sort') not in SORT_IDS:
        settings['sort'] = 'pop'
    settings['types'] = types_
    return settings


def save(**changes):
    settings = as_dict(files.read_json(FILE))
    settings.update(changes)
    files.write_json(FILE, settings, indent=1)


# ---- pictures

def art(kind, game, ending='png'):
    """A game's picture: the owner's, or else the cabinet's. For a logo also the title in letters (lettering.py)."""
    own = '%s/%s/%s.%s' % (OWN, kind, game, ending)
    built_in = '%s/art/%s/%s.%s' % (KIT, kind, game, ending)
    if os.path.exists(own):
        return own
    if kind == 'tile' and not os.path.exists(built_in):
        return lettering.picture(game)
    return built_in


def logo(type_id, category_id):
    """A category's lettering. None = it has none yet."""
    built_in = category_id if type_id in ('top', 'mine') else type_id + '.' + category_id
    for path in ('%s/cat/%s.%s.png' % (OWN, type_id, category_id),
                 '%s/art/cat/%s.png' % (KIT, built_in),
                 '%s/theme/cat/%s.png' % (KIT, category_id)):
        if os.path.exists(path):
            return path
    return None


# ---- categories

def matches(game, rule):
    """Does the game fit all lines of the rule?"""
    if not isinstance(rule, dict) or not rule:
        return False
    # A plain loop: this runs for every game in every category, and all() takes half as long again.
    for line, values in rule.items():
        if not isinstance(values, list) or not values or not _line_matches(game, line, values):
            return False
    return True


def _line_matches(game, line, values):
    if line == 'maker':
        return not set(values).isdisjoint(_makers(game))
    if line == 'genre':
        return any(game.get('gn', '').startswith(str(value)) for value in values)
    if line == 'kind':
        return game['s'] in values
    if line == 'players':
        return game['p'] in values
    if line == 'way':
        return ('tall' if game['v'] else 'wide') in values
    if line == 'year':
        return len(values) == 2 and all(isinstance(value, int) for value in values) and (
            values[0] <= game['y'] <= values[1])
    return False


def _makers(game):
    return game.get('mm') or [game['m']]


def standard_categories(type_id, games, kinds):
    """The categories a type comes with: id, name, about and rule. The rule None = whatever fits nowhere else."""
    if type_id == 'mine':
        return [_category(id_, name, about, {'kind': [id_]}) for id_, name, about in kinds]
    if type_id == 'genre':
        return [_category(id_, name, about, {'genre': starts} if starts else None)
                for id_, name, about, starts in GENRES]
    if type_id == 'year':
        # Everything before 1980 is one category.
        return [_year_category(year) for year in sorted({max(game['y'], 1979) for game in games if game['y']})]
    if type_id == 'maker':
        return _maker_categories(games)
    return []


def _category(id_, name, about, rule):
    return {'id': id_, 'name': name, 'about': about, 'rule': rule}


def _year_category(year):
    if year > 1979:
        return _category(str(year), str(year), 'The games of %d' % year, {'year': [year, year]})
    return _category(str(year), 'The Seventies', 'Where it all began', {'year': [1, year]})


def _maker_categories(games):
    count = {}
    for game in games:
        for maker in _makers(game):
            count[maker] = count.get(maker, 0) + 1
    big = sorted((maker for maker in count if count[maker] >= FEW), key=str.lower)
    return [_category(slug(maker), maker, 'Every game by ' + maker, {'maker': [maker]}) for maker in big] + [
        _category('rest', 'More Publishers', 'The smaller ones', None)]


def own_categories(settings, type_id):
    """{id: what the owner changed or made} of one type"""
    categories = as_dict(as_dict(settings['types'].get(type_id)).get('cats'))
    return {slug(id_): changes for id_, changes in categories.items() if isinstance(changes, dict)}


def type_names(settings):
    """[(id, name)] of all ways to group the games: the cabinet's, then the owner's"""
    own = [(id_, tidy_text(type_.get('name'), LONGEST_TYPE_NAME, id_).upper())
           for id_, type_ in settings['types'].items()
           if isinstance(type_, dict) and id_ not in dict(SHOW) and id_ != 'top' and slug(id_) == id_]
    return SHOW + own


def top(settings):
    """The categories that are always there."""
    own = own_categories(settings, 'top')
    categories = []
    for id_, name, about in TOP:
        changes = own.get(id_, {})
        order = 'az' if id_ == 'az' else ''
        categories.append({
            'id': id_,
            'name': tidy_text(changes.get('name'), LONGEST_NAME, name),
            'about': tidy_text(changes.get('about'), LONGEST_ABOUT, about),
            'sort': changes.get('sort') if changes.get('sort') in SORT_IDS else order,
            'hide': bool(changes.get('hide')),
            'logo': logo('top', id_),
        })
    return categories


def types(settings, games, kinds, only=None, every=False):
    """[(id, name, [category])]. only = just this type, every = hidden and empty categories too.

    Each category has id, name, about, logo, sort and order, `l` = its games, and `own` = it is the owner's.
    """
    return [(type_id, name, _categories(settings, type_id, games, kinds, every))
            for type_id, name in type_names(settings) if not only or type_id == only]


def _categories(settings, type_id, games, kinds, every):
    categories = _changed_categories(settings, type_id, games, kinds)
    _fill(categories, games, once=type_id == 'genre')
    for category in categories:
        category['sort'] = category['sort'] if category.get('sort') in SORT_IDS + ('own',) else ''
        category['logo'] = logo(type_id, category['id'])
        order = category.get('order')
        category['order'] = [game for game in order if isinstance(game, str)] if isinstance(order, list) else []
        if category['sort'] == 'own':
            place = {game: i for i, game in enumerate(category['order'])}
            category['l'].sort(key=lambda game, place=place: place.get(game['x'], NO_PLACE))
        category['name'] = tidy_text(category['name'], LONGEST_NAME, category['was'])
        category['about'] = tidy_text(category.get('about'), LONGEST_ABOUT)
    shown = [category for category in categories if every or (not category.get('hide') and category['l'])]
    return sorted(shown, key=lambda category: (category['at'], category['name'].lower()))


def _changed_categories(settings, type_id, games, kinds):
    """The categories a type comes with, with the owner's changes, and then the owner's own."""
    own = own_categories(settings, type_id)
    categories = standard_categories(type_id, games, kinds)
    built_in = {category['id'] for category in categories}
    categories += [_category(id_, id_, '', {}) for id_ in own if id_ not in built_in]
    for i, category in enumerate(categories):
        category['was'] = category['name']
        changes = own.get(category['id'], {})
        category.update({key: value for key, value in changes.items() if key in CATEGORY_KEYS})
        category['at'] = number(category.get('at'), i + (LAST if category['id'] == 'rest' else 0))
        category['own'] = category['id'] not in built_in
        for key in ('add', 'drop'):
            chosen = category.get(key)
            category[key] = {game for game in chosen if isinstance(game, str)} if isinstance(chosen, list) else set()
    return categories


def _fill(categories, games, once):
    """Gives each category its games. once = a game goes only to the first category whose rule fits."""
    taken = set()
    for category in categories:
        category['l'] = [
            game for game in games
            if game['x'] in category['add'] or (
                category['rule'] is not None and game['x'] not in category['drop']
                and not (once and game['x'] in taken) and matches(game, category['rule']))]
        taken |= {game['x'] for game in category['l']}
    for category in categories:
        if category['rule'] is None:
            unwanted = taken | category['drop'] | {game['x'] for game in category['l']}
            category['l'] += [game for game in games if game['x'] not in unwanted]


def shelf(settings, groups):
    """The places at the top that never scroll away: [(type, category id)]. The type 'top' = always there.

    groups: what types() returns.
    """
    there = {(type_id, category['id']) for type_id, _, categories in groups for category in categories}
    there |= {('top', category['id']) for category in top(settings)
              if category['id'] != 'other' and not category['hide']}
    wanted = settings.get('shelf') if isinstance(settings.get('shelf'), list) else []
    places = []
    for name in wanted + ['top.fav', 'top.hits', 'top.az']:
        place = tuple(name.split('.', 1)) if isinstance(name, str) and '.' in name else None
        if place in there and place not in places and len(places) < SHELF_PLACES:
            places.append(place)
    return places


# ---- the games: which ones are here, what the owner says about them, and ones that are not on the cabinet's list

def _read_kit(name):
    return files.read_json(KIT + '/' + name, {})


def base():
    """The games and categories the menu starts from.

    That is a list made for this cabinet (games.json), or else the games that are on the card.
    """
    made = _read_kit('games.json')
    if made.get('games'):
        return made
    import meta  # only needed here, and the menu has to start fast
    here = sorted(name[:-4] for name in os.listdir(ROMS) if name.endswith('.zip')) if os.path.isdir(ROMS) else []
    facts = meta.need(here)
    games = []
    for rom in here:
        if rom not in MACHINE_PARTS:
            unknown = [rom, 0, 'Unknown', ['Unknown'], '', 1, 'skill', 0, 8, 60., 0, '', '']
            games.append(dict(unlisted_game(rom, facts.get(rom) or unknown), new=0))
    return {'cats': CATEGORIES, 'games': games}


def unlisted_games():
    """What the emulator knows about games that are not on the list: {zip file name: line of known.json}.

    Under '' there are the parents of the games that are on it.
    """
    facts = _read_kit('known.json')
    if not facts:
        import meta  # only needed here, and the menu has to start fast
        meta.need(['?'])
        facts = _read_kit('known.json')
    facts.pop('', None)
    games = _read_kit('games.json').get('games')
    listed = {game[key] for game in games for key in ('r', 'f', 'z') if game.get(key)} if games else set(facts)
    unlisted = {rom: line for rom, line in facts.items() if rom not in listed}
    unlisted[''] = {rom: facts[rom][KNOWN_PARENT] for rom in sorted(listed)
                    if rom in facts and facts[rom][KNOWN_PARENT]}
    return unlisted


def unlisted_game(rom, facts):
    """A game that is not on the cabinet's list, from its line in known.json."""
    title, year, maker, makers, genre, players, kind, upright, ways, speed, *_ = facts
    return {'r': rom, 'x': rom, 'i': rom, 'n': title, 'y': year or 1980, 'm': maker, 'mm': makers, 'gn': genre,
            'p': players, 's': kind, 'k': 0, 'v': upright, 't': 1, 'w': ways, 'a': title.lower(), 'ww': 224,
            'hz': speed, 'new': 1}


def pick(games, roms, fake=False):
    """Chooses the version of each game: the US one, or the overseas one if only that is on the card.

    fake = as if every file were there.
    """
    def is_here(name):
        return os.path.exists('%s/%s.zip' % (roms, name))

    for game in games:
        game['x'] = game['r']
        if fake or is_here(game['r']) and (
                'mk' not in game or _has_file('%s/%s.zip' % (roms, game['r']), game['mk'])):
            continue
        if game.get('fz') and is_here(game['f']):
            game['r'] = game['f']
        elif game.get('z') and is_here(game['z']):
            game['r'] = game['z']
            game['e'] = 1
        elif game.get('f') and is_here(game['f']):
            game['r'] = game['f']
    return games


def _has_file(path, checksum):
    """An older and a newer dump of a game can have the same file name. Only the newer one has this file inside."""
    try:
        with zipfile.ZipFile(path) as archive:
            return checksum in ['%08x' % entry.CRC for entry in archive.infolist()]
    except Exception as error:  # zipfile raises many kinds. One damaged file must not cost the whole menu
        print('library: %s is damaged: %r' % (path, error), file=sys.stderr)
        return True


def tune(games, settings):
    """Adds the extra games and what the owner changed. Hidden ones stay in, with hid = 1."""
    own = {game: changes for game, changes in as_dict(settings.get('games')).items() if isinstance(changes, dict)}
    here = {game['x'] for game in games} | {game['r'] for game in games}
    more = [game for game, changes in own.items() if changes.get('show') and game not in here]
    if more:
        facts = unlisted_games()
        games = games + [unlisted_game(rom, facts[rom]) for rom in more if rom in facts]
    for game in games:
        if own.get(game['x']):
            _change_game(game, own[game['x']])
    return games


def _change_game(game, changes):
    title = tidy_text(changes.get('n'), LONGEST_TITLE)
    if title:
        game['n'] = title
        game['a'] = re.sub(r'^the ', '', title.lower())
    if isinstance(changes.get('y'), int) and 1970 <= changes['y'] <= 2099:
        game['y'] = changes['y']
    maker = tidy_text(changes.get('m'), LONGEST_MAKER)
    if maker:
        game['m'] = maker
        game['mm'] = [maker]
    genre = tidy_text(changes.get('gn'), LONGEST_GENRE)
    if genre:
        game['gn'] = genre
    if changes.get('hide'):
        game['hid'] = 1
