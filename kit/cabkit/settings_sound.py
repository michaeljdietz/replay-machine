"""Settings > Sound: how loud everything is"""
import time

import clips
import music
import sounds
import ui
import volume
from settings_attract import fetch_clips

LEVELS = list(range(11))
MOVE, SELECT, WHILE_HELD = 0, 1, 2      # the places in cab-sounds.txt, see sounds.py


def percent(value):
    return '%d%%' % value


def level_word(value):
    return str(value or 'OFF')


def seconds_word(value):
    return '%g SEC' % value


def volume_steps():
    """Every volume that the buttons on the panel reach too."""
    steps = [0]
    while volume.step(steps[-1], 1) > steps[-1]:
        steps.append(volume.step(steps[-1], 1))
    return steps


def use_saved_volume():
    """Games and the menu each have their own. The phone page can change them while a game runs."""
    volume.set_mixer(volume.load(not volume.playing()))


def volume_row(name, menu):
    now = volume.load(menu)

    def put(value):
        volume.save(value, menu)
        use_saved_volume()

    def try_out(value):
        volume.set_mixer(value)
        ui.blip()

    slider = ui.Slider(name, volume_steps(), now, percent, put, try_out)

    def ask(keys):
        news = slider(keys)
        time.sleep(.3)                  # the last sound has to end before it gets as loud as the menu again
        use_saved_volume()
        return news

    return ui.Row(name, percent(now), ui.DifferentOnPhone(ask, slider))


def menu_sound_rows():
    saved = list(sounds.load())

    def keep(place, value):
        saved[place] = value
        sounds.save(*saved)

    def level_row(name, place, sound):
        def put(value):
            keep(place, value)
            sounds.play(sound)
        return ui.Row(name, level_word(saved[place]), ui.Slider(name, LEVELS, saved[place], level_word, put, put))

    return [
        level_row('MOVE SOUND', MOVE, 'move'),
        level_row('SELECT SOUND', SELECT, 'start'),
        ui.setting('WHEN YOU HOLD THE STICK', [(0, 'ONE TICK'), (1, 'EVERY GAME')], saved[WHILE_HELD],
                   lambda value: keep(WHILE_HELD, value)),
    ]


def game_sound_rows():
    """The sound of a game while somebody rests on it in the menu. It comes from the clips of attract mode."""
    level, wait = music.load()

    def set_level(value):
        music.save(value, wait)
        if value and not level:
            fetch_clips()
            return None if clips.status()[0] else "GETTING THE GAMES' SOUND NOW: 3 GB"
        return None

    return [
        ui.Row('GAME SOUND IN THE MENU', level_word(level),
               ui.Slider('GAME SOUND IN THE MENU', LEVELS, level, level_word, set_level)),
        ui.Row('GAME SOUND STARTS AFTER', seconds_word(wait),
               ui.Slider('GAME SOUND STARTS AFTER', music.WAIT, wait, seconds_word,
                         lambda value: music.save(level, value))),
    ]


def rows():
    return [volume_row('GAME VOLUME', False), volume_row('MENU VOLUME', True)] + menu_sound_rows() + game_sound_rows()
