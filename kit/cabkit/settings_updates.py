"""Settings > Updates: when the cabinet may look for a new version by itself"""
import os
import signal
import subprocess
import time

import online
import paths
import ui
from settings_network import command_output

ZONES = [
    ('America/New_York', 'EASTERN'), ('America/Chicago', 'CENTRAL'), ('America/Denver', 'MOUNTAIN'),
    ('America/Phoenix', 'ARIZONA'), ('America/Los_Angeles', 'PACIFIC'), ('America/Anchorage', 'ALASKA'),
    ('Pacific/Honolulu', 'HAWAII'), ('Europe/London', 'BRITAIN'), ('Europe/Berlin', 'CENTRAL EUROPE'),
    ('Asia/Tokyo', 'JAPAN'), ('Australia/Sydney', 'SYDNEY'),
]
HOURS = list(range(24))
MODE, IDLE, FROM, UNTIL = 0, 1, 2, 3    # the places in cab-online.txt, see online.py
WHEN_IDLE, AT_SET_TIME = 1, 2           # modes
SHORT_WORDS = 14                        # a result shorter than this fits into the line


def clock_words(moment):
    return '%d:%02d %s' % (moment.tm_hour % 12 or 12, moment.tm_min, 'AM' if moment.tm_hour < 12 else 'PM')


def set_time_zone(name):
    command_output('sudo', '-n', 'timedatectl', 'set-timezone', name)
    time.tzset()


def time_zone():
    """Its name, such as America/Chicago"""
    return command_output('readlink', '/etc/localtime').split('zoneinfo/')[-1]


def time_zone_row(now):
    city = now.split('/')[-1].upper()[:16] or '?'
    moment = time.localtime()
    news = 'THE CAB THINKS IT IS ' + clock_words(moment) if online.clock() else 'THE CLOCK IS NOT SET YET'
    return ui.Row('TIME ZONE', dict(ZONES).get(now, city), ui.Choice('TIME ZONE', ZONES, now, set_time_zone), news)


def look_now(keys):
    """Looks for an update and shows how far it is."""
    process = subprocess.Popen(['python3', paths.KIT + '/online.py', 'get', 'now'], stdin=subprocess.DEVNULL,
                               start_new_session=True)
    shown = None
    while process.poll() is None:
        words = online.said()
        if words and words != shown:
            ui.say(words, '', '{back} STOP')
            shown = words
        if any(value == ui.PRESSED and key == ui.YELLOW for key, value in keys.read(.3)):
            os.killpg(process.pid, signal.SIGTERM)
            process.wait()
            return 'STOPPED'
    words = online.said()
    return words + '. LEAVE THE SETTINGS' if words.endswith('IS HERE') else words or None


def look_now_row():
    """What happened last is in the line if it is short, below the list if it is long."""
    state = online.state()
    words = state.get('words', '')
    if len(words) >= SHORT_WORDS:
        return ui.Row('LOOK FOR ONE NOW', 'NOT DONE', look_now, words, 'START')
    news = None
    if state.get('when'):
        moment = time.localtime(state['when'])
        news = 'LAST LOOKED ' + time.strftime('%b %d, ', moment).upper() + clock_words(moment)
    return ui.Row('LOOK FOR ONE NOW', words, look_now, news, 'START')


def rows():
    saved = online.load()
    zone = time_zone()

    def put(place, value):
        saved[place] = value
        online.save(saved)

    def set_mode(mode):
        put(MODE, mode)
        if mode:
            online.makekey()

    def slider_row(name, choices, place, word, news):
        slider = ui.Slider(name, choices, saved[place], word, lambda value: put(place, value))
        return ui.Row(name, word(saved[place]), slider, news)

    result = [ui.setting('AUTOMATIC UPDATES', online.MODES, saved[MODE], set_mode)._replace(
        news='ONLY WHILE NOBODY IS PLAYING' if saved[MODE] else None)]
    if saved[MODE] == WHEN_IDLE:
        result.append(slider_row('IDLE FOR', online.IDLE, IDLE, lambda minutes: '%d MIN' % minutes,
                                 'NO TOUCH, NO GAME RUNNING'))
    if saved[MODE] == AT_SET_TIME:
        result += [slider_row('FROM', HOURS, FROM, online.hour, 'THE CAB HAS TO BE ON THEN'),
                   slider_row('UNTIL', HOURS, UNTIL, online.hour, 'THE CAB HAS TO BE ON THEN'),
                   time_zone_row(zone)]
    return result + [look_now_row()]
