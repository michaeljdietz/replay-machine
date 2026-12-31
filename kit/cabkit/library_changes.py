"""Changes to the owner's part of the library (cab-library.json), asked for by the phone page. See library.py.

A value of None or an empty one = back to how it came.
"""
import json
import os

import files
import library
from library import as_dict, slug, tidy_text

MOST_BYTES = 4000000
MOST_GAMES = 3000  # in one category
MOST_VALUES = 200  # in one line of a rule
MOST_PLAYER_COUNTS = 9


def change(edit):
    """Reads the file, lets edit(settings) change it, writes it back and returns what edit returned."""
    settings = as_dict(files.read_json(library.FILE))
    for key in ('types', 'games'):
        settings[key] = as_dict(settings.get(key))
    result = edit(settings)
    text = json.dumps(settings, indent=1)
    if len(text) > MOST_BYTES:
        raise ValueError('too much')
    with open(library.FILE + '.new', 'w') as file:
        file.write(text)
        file.flush()
        os.fsync(file.fileno())  # it holds hours of somebody's work, and the power can go at any moment
    os.replace(library.FILE + '.new', library.FILE)
    return result


def _put(changes, key, value):
    if value is None or value == '' or value is False:
        changes.pop(key, None)
    else:
        changes[key] = value


def _category_of(settings, type_id, category_id):
    """What is written down about a category. Makes room for it if there is nothing yet."""
    place = settings['types']
    for key in (type_id, 'cats', category_id):
        place[key] = as_dict(place.get(key))
        place = place[key]
    return place


def _clean_rule(rule):
    if rule is None:
        return None
    clean = {}
    for line, values in rule.items():
        if not isinstance(values, list) or not values:
            continue
        if line == 'year':
            clean[line] = sorted((int(values[0]), int(values[1])))
        elif line == 'players':
            clean[line] = [int(value) for value in values][:MOST_PLAYER_COUNTS]
        elif line in ('maker', 'genre', 'kind', 'way'):
            texts = [tidy_text(value, library.LONGEST_GENRE) for value in values]
            clean[line] = [text for text in texts if text][:MOST_VALUES]
        else:
            raise ValueError(line)
    return clean


def change_category(type_id, category_id, new):
    """new: {key: value} with the keys of library.CATEGORY_KEYS. Others don't count."""
    if slug(type_id) != type_id or slug(category_id) != category_id:
        raise ValueError('name')

    def edit(settings):
        changes = _category_of(settings, type_id, category_id)
        for key, value in new.items():
            _change_category_key(changes, key, value)
        if not changes and type_id in ('top',) + tuple(dict(library.SHOW)):
            settings['types'][type_id]['cats'].pop(category_id)

    change(edit)


def _change_category_key(changes, key, value):
    if key == 'name':
        _put(changes, key, tidy_text(value, library.LONGEST_NAME))
    elif key == 'about':
        _put(changes, key, tidy_text(value, library.LONGEST_ABOUT))
    elif key == 'hide':
        _put(changes, key, bool(value))
    elif key == 'sort':
        _put(changes, key, value if value in library.SORT_IDS + ('own',) else None)
    elif key == 'rule':
        _put(changes, key, _clean_rule(value))
    elif key in ('add', 'drop', 'order'):
        _put(changes, key, [str(game) for game in value][:MOST_GAMES] if value else None)


def order_categories(type_id, category_ids):
    def edit(settings):
        for i, category_id in enumerate(category_ids):
            if slug(category_id) == category_id:
                _category_of(settings, type_id, category_id)['at'] = i

    change(edit)


def set_member(type_id, category_id, game, inside):
    """Puts one game into a category or takes it out, whatever the rule says."""
    def edit(settings):
        changes = _category_of(settings, type_id, category_id)
        for key, listed in (('add', inside), ('drop', not inside)):
            others = [other for other in changes.get(key) or [] if other != game]
            _put(changes, key, others + ([game] if listed else []) or None)

    change(edit)


def _unused_id(taken, name):
    first = id_ = slug(name)
    count = 2
    while id_ in taken:
        id_ = first[:18] + str(count)
        count += 1
    return id_


def add_category(type_id, name):
    """Returns the id of the new category."""
    settings = library.load()
    taken = [category['id'] for id_, _, categories in library.types(settings, [], []) if id_ == type_id
             for category in categories]
    taken += list(library.own_categories(settings, type_id)) + ['rest']
    category_id = _unused_id(taken, tidy_text(name, library.LONGEST_NAME))
    change_category(type_id, category_id, {'name': tidy_text(name, library.LONGEST_NAME, 'New'), 'rule': {}})
    return category_id


def add_type(name):
    """Returns the id of the new way to group the games."""
    def edit(settings):
        taken = list(dict(library.SHOW)) + ['top'] + list(settings['types'])
        type_id = _unused_id(taken, tidy_text(name, library.LONGEST_TYPE_NAME))
        settings['types'][type_id] = {'name': tidy_text(name, library.LONGEST_TYPE_NAME, 'New'), 'cats': {}}
        return type_id

    return change(edit)


def change_game(game, new):
    """new: {key: value} with n, y, m, gn, hide or show, see library.py. Others don't count."""
    longest = {'n': library.LONGEST_TITLE, 'm': library.LONGEST_MAKER, 'gn': library.LONGEST_GENRE}

    def edit(settings):
        changes = settings['games'][game] = as_dict(settings['games'].get(game))
        for key, value in new.items():
            if key in longest:
                _put(changes, key, tidy_text(value, longest[key]))
            elif key == 'y':
                _put(changes, key, int(value) if value else None)
            elif key in ('hide', 'show'):
                _put(changes, key, 1 if value else None)
        if not changes:
            settings['games'].pop(game)

    change(edit)


def reset(type_id, category_id, game):
    """Back to how it came, or gone if it is the owner's own. Each of them can be empty."""
    def edit(settings):
        all_types = settings['types']
        if category_id:
            as_dict(as_dict(all_types.get(type_id)).get('cats')).pop(category_id, None)
        elif type_id and type_id not in dict(library.SHOW) and type_id != 'top':
            all_types.pop(type_id, None)
            if settings.get('show') == type_id:
                settings.pop('show')
        if game:
            changes = as_dict(settings['games'].pop(game, None))
            if changes.get('show'):  # an extra game stays in the menu
                settings['games'][game] = {'show': 1}

    change(edit)
