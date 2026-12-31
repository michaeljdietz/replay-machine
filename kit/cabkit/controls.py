#!/usr/bin/env python3
"""Which button does what: one place for the menu, the settings, the favorites menu and the pictures around the games.

Kept in cab-controls.txt, updates don't change it.

controls.py          draws the menu's button hints again and sets its keys
controls.py frames   draws the button pictures around the games again, only where something changed
"""
import copy
import json
import sys

import colors
import files
import paths

FILE = paths.SHARE + '/cab-controls.txt'

# What the three buttons send, in the order of the button setup: the key's code, and the number the menu knows it by.
CODE = (44, 45, 30)
MENU_KEYS = (122, 120, 97)
MENU_LETTERS = 'ZXA'                     # the same three keys

COLORS = colors.BUTTONS
INK = colors.WHITE

# A job that no button has.
NONE = 'N'
MAIN_JOBS = ('play', 'back', 'fav')
# 1P Start + this one, in the menu: set up the game, another order, another grouping.
MENU_JOBS = ('setup', 'sort', 'show')

# A number is a button, 'U' and 'D' are 1P Start + the stick.
FIRST = {
    'play': 0,
    'back': 1,
    'fav': 2,
    'settings': 'D',
    'switch': 'U',
    'exit': 2,
    'coin': 'U',
    'grab': 1,
    'setup': 0,
    'sort': NONE,
    'show': NONE,
    'colors': ['red', 'yellow', 'blue'],
}

# Where the buttons are on the panel: across, down, size. cab-layout.txt has the owner's own,
# places.json the ones that a kit made for one cabinet came with.
PLACES = files.read_json(paths.KIT + '/places.json', [[.17, .5, .3], [.5, .5, .3], [.83, .5, .3]])


def _take_main_jobs(jobs, saved):
    if sorted(saved[job] for job in MAIN_JOBS) == [0, 1, 2]:
        jobs.update((job, saved[job]) for job in MAIN_JOBS)
    if saved['settings'] in ('U', 'D'):
        jobs['settings'] = saved['settings']
        jobs['switch'] = 'U' if saved['settings'] == 'D' else 'D'


def _take_game_jobs(jobs, saved):
    if saved['exit'] in (0, 1, 2):
        jobs['exit'] = saved['exit']
    if saved['coin'] in ('U', 'D', NONE):
        jobs['coin'] = saved['coin']
    if saved['grab'] in (0, 1, 2) and saved['grab'] != jobs['exit']:
        jobs['grab'] = saved['grab']
    elif jobs['grab'] == jobs['exit']:
        jobs['grab'] = 0 if jobs['exit'] == 1 else 1


def _take_menu_jobs(jobs, saved):
    for i, job in enumerate(MENU_JOBS):
        taken = [jobs[other] for other in MENU_JOBS[:i] if jobs[other] != NONE]
        button = saved.get(job)
        if button in (0, 1, 2, NONE) and button not in taken:
            jobs[job] = button
        elif jobs[job] in taken:
            jobs[job] = NONE


def load():
    """Always a set of jobs that works: every job has a button, and no two jobs that could clash share one."""
    jobs = copy.deepcopy(FIRST)
    saved = files.read_json(FILE)
    try:
        _take_main_jobs(jobs, saved)
        _take_game_jobs(jobs, saved)
        _take_menu_jobs(jobs, saved)
        if len(saved['colors']) == 3 and all(name in COLORS for name in saved['colors']):
            jobs['colors'] = saved['colors']
    except (KeyError, TypeError):
        # Missing, damaged or from another version: the rest stays the way it came.
        pass
    return jobs


def save(jobs):
    try:
        files.write_text(FILE, json.dumps(jobs) + '\n')
    except OSError as error:
        print('button jobs not saved:', error, file=sys.stderr)


def change(jobs, job, step):
    """The next choice for a job, or for the color of a button (0, 1, 2).

    Whichever job had the button before gets the old one.
    """
    jobs = dict(jobs, colors=list(jobs['colors']))
    if job in MAIN_JOBS:
        button = (jobs[job] + step) % 3
        other = next(other for other in MAIN_JOBS if jobs[other] == button)
        jobs[other], jobs[job] = jobs[job], button
    elif job in ('settings', 'switch'):
        jobs['settings'], jobs['switch'] = jobs['switch'], jobs['settings']
    elif job == 'setup':
        jobs['setup'] = 0 if jobs['setup'] == NONE else (jobs['setup'] + step) % 3
    elif job == 'coin':
        # From NONE, for a cabinet with a real coin slot, it goes to 'D'.
        jobs['coin'] = 'U' if jobs['coin'] == 'D' else 'D'
    elif job in ('exit', 'grab'):
        other = 'grab' if job == 'exit' else 'exit'
        button = (jobs[job] + step) % 3
        if jobs[other] == button:
            jobs[other] = jobs[job]
        jobs[job] = button
    elif job in (0, 1, 2):
        names = list(COLORS)
        jobs['colors'][job] = names[(names.index(jobs['colors'][job]) + step) % len(names)]
    return jobs


def give(jobs, job, button):
    """One of MENU_JOBS gets a button, or NONE. Whichever of them had it takes the old one."""
    jobs = dict(jobs)
    for other in MENU_JOBS:
        if other != job and button != NONE and jobs[other] == button:
            jobs[other] = jobs[job]
    jobs[job] = button
    return jobs


def color(jobs, job):
    """the name of the color of the button that has this job"""
    return jobs['colors'][jobs[job]]


def pictures():
    """The menu's hints and keys, after a button got another job."""
    import button_pictures  # it needs this module
    jobs = load()
    button_pictures.draw_menu_hints(jobs)
    button_pictures.set_menu_keys(jobs)


def main():
    if 'frames' in sys.argv:
        import button_pictures  # it needs this module
        print(button_pictures.draw_frames(load()), 'frames drawn')
    else:
        pictures()


if __name__ == '__main__':
    main()
