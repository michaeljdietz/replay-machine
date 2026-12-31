"""Settings > PIN and locks"""
import lock
import ui

WHO = [(lock.FREE, 'ANYONE'), (lock.ASK, 'REQUIRES PIN')]


def change_pin(keys):
    if not lock.load()['pin']:
        return ui.change_pin(keys)
    picked = ui.choose(keys, 'PIN', ['NEW PIN', 'NO PIN ANY MORE'])
    if picked is None:
        return None
    if picked == 0:
        return ui.change_pin(keys)
    lock.put(None)
    return 'NO PIN ANY MORE'


def rows():
    now = lock.load()

    def put(what, value):
        if value == lock.ASK and not now['pin']:
            return 'SET A PIN FIRST'
        lock.save(dict(now, **{what: value}))
        return None

    return [
        ui.Row('PIN', '****' if now['pin'] else '----', change_pin),
        ui.setting('THE SETTINGS', WHO, now['settings'], lambda value: put('settings', value)),
        ui.setting('CHANGING FAVORITES', WHO + [(lock.SHUT, 'LOCKED')], now['fav'], lambda value: put('fav', value)),
    ]
