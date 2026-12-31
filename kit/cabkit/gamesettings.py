"""RetroArch's settings for every single game: where the picture goes, the frame around it, what the buttons do."""
import os
import re

import burn
import emulators
import files
import paths

CORES = ('MAME 2003-Plus', 'FinalBurn Neo')
WAYS = paths.MENU + '/ways.txt'

# The screen: 240 lines of 320 dots. 224 lines show the game, like the upright monitors of the early eighties.
WIDTH, LINES = 320, 240
GAME_LINES = 224
TALL_WIDTH, WIDE_WIDTH = 300, 169
TOP = (LINES - GAME_LINES) // 2
USUAL_HERTZ, HERTZ_TOLERANCE = 60, 0.7

# What the three buttons type, in their order on the cabinet, and what RetroArch calls the moves of a game.
BUTTON_KEYS = ('z', 'x', 'a')
MOVES = {1: 'b', 2: 'a', 3: 'y'}
# The keys of the other players, for the phone page (web.py) only.
PHONE_KEYS = {
    2: ('keypad1', 'keypad3', 'keypad5'),
    3: ('r', 't', 'y'),
    4: ('period', 'slash', 'semicolon'),
}


class Screen:
    """How the monitor is mounted, and how many dots the Pi sends for a line."""

    def __init__(self):
        settings = {'ROTATE': '1', 'DOTS': '1280'}
        for line in files.read_text(paths.SETTINGS).split('\n'):
            match = re.match(r'\s*([A-Z_]+)\s*=\s*(\S+)', line)
            if match:
                settings[match[1]] = match[2]
        self.rotate = 3 if settings['ROTATE'] == '3' else 1
        self.dots = int(settings['DOTS'])
        self.stretch = self.dots / WIDTH


def _viewport(width, height, x, y):
    return [f'custom_viewport_width = "{width}"', f'custom_viewport_height = "{height}"',
            f'custom_viewport_x = "{x}"', f'custom_viewport_y = "{y}"']


def _own_place(game, screen):
    """The game has its own place on the screen: left, top, width and height as the player sees it."""
    left, top, width, height = game['at']
    if screen.rotate == 3:
        x, y = top, LINES - left - width
    else:
        x, y = WIDTH - top - height, left
    return _viewport(round(height * screen.stretch), round(width), round(x * screen.stretch), round(y))


def _usual_place(game, screen):
    zoom = 1
    if game.get('c'):
        # A bigger picture, whose edges go behind the frame.
        zoom = game['ww'] / (game['ww'] - 2 * game['c'])
    width = round((TALL_WIDTH if game['v'] else WIDE_WIDTH) * screen.stretch * zoom)
    width -= width % 2
    height = 2 * round(GAME_LINES // 2 * zoom)
    return _viewport(width, height, (screen.dots - width) // 2, TOP - (height - GAME_LINES) // 2)


def _overlay(path):
    return ['input_overlay_enable = "true"', f'input_overlay = "{path}"', 'input_overlay_opacity = "1.0"']


def _frame(game, screen, burn_fixed):
    """The frame around a wide game, together with the picture that evens out the burned-in start screen."""
    frame = '%s/ov%d/%s' % (paths.KIT, screen.rotate, game['x'])
    if game['v'] or game.get('full') or not os.path.exists(frame + '.png'):
        return _overlay(paths.SHARE + '/cab-burn.cfg') if burn_fixed else []
    lines = ['overlays = 1', f'overlay0_overlay = "{game["x"]}.png"', 'overlay0_full_screen = true',
             'overlay0_normalized = true']
    if burn_fixed:
        lines += ['overlay0_descs = 1', 'overlay0_desc0 = "nul,0.5,0.5,rect,0.5,0.5"',
                  f'overlay0_desc0_overlay = "{paths.SHARE}/cab-burn.png"']
    else:
        lines.append('overlay0_descs = 0')
    files.write_text(frame + '.cfg', '\n'.join(lines) + '\n')
    return _overlay(frame + '.cfg')


def _buttons(game):
    """The blue button gets the move that is used least."""
    moves = game.get('b', [])
    lines = [f'input_player1_{MOVES[move]} = "{key}"' for key, move in zip(BUTTON_KEYS, moves)]
    return lines, moves


def _other_players(game, moves):
    if game['t']:
        return []
    # Everybody plays at once: 2P Start on the cabinet does nothing, and the phone page has keys of its own.
    lines = ['input_player2_start = "keypad7"', 'input_player2_select = "keypad9"']
    for player, keys in PHONE_KEYS.items():
        lines += [f'input_player{player}_{MOVES[move]} = "{key}"' for key, move in zip(keys, moves)]
    return lines


def _coin_key(game):
    lines = []
    if game.get('noc'):
        # No coins in this game, and the coin key would do something else.
        lines.append('input_player1_select = "nul"')
    if game.get('sel'):
        # One of the three buttons is Select here, so the coin key does nothing.
        lines.append(f'input_player1_select = "{BUTTON_KEYS[game["sel"] - 1]}"')
    return lines


def _config(game, screen, burn_fixed):
    """All lines of a game's settings file."""
    place = _own_place(game, screen) if game.get('at') else _usual_place(game, screen)
    lines = ['# written by cab_sync.py', 'aspect_ratio_index = "23"', 'video_scale_integer = "false"'] + place
    if abs(game['hz'] - USUAL_HERTZ) > HERTZ_TOLERANCE:
        # Keeps the original speed of the game.
        lines.append('vrr_runloop_enable = "true"')
    buttons, moves = _buttons(game)
    return lines + buttons + _frame(game, screen, burn_fixed) + _other_players(game, moves) + _coin_key(game)


def _set_options(core, game):
    """The emulator's own options that this game needs. Others in its file stay"""
    needed = game['opt']
    options = emulators.read_options(emulators.config_path(core, game['r'], 'opt'))
    if any(options.get(name) != value for name, value in needed.items()):
        emulators.change_options(core, game['r'], needed)


def _fix_burn(screen):
    """Evens out the burned-in start screen. True = the pictures for it are there"""
    try:
        burn.make_overlay(screen.rotate)
    except Exception as error:  # a picture that is a little uneven is better than no menu
        print('no burn-in fix:', error)
        return False
    return True


def _pick_emulators(games):
    """Writes down which games don't use the standard emulator. What the owner picked for a game stays"""
    exists = os.path.exists(emulators.CHOICES)
    before = files.read_text(emulators.CHOICES)
    old = [line + '\n' for line in before.split('\n') if line and '-2022"' not in line]
    lines = old + [emulators.choice_line(game['r'], emulators.MAME_2022) for game in games if game.get('e')]
    lines += [emulators.choice_line(game['r'], game['em']) for game in games
              if game.get('em') and not any(line.startswith('arcade_%s ' % game['r']) for line in lines)]
    after = ''.join(lines) or '\n'
    if not exists or before != after:
        files.write_text(emulators.CHOICES, after)


def make(games):
    """The settings of all these games, here or not: a zip that comes later finds its settings."""
    screen = Screen()
    burn_fixed = _fix_burn(screen)
    for core in CORES:
        os.makedirs(paths.RETROARCH_CONFIGS + '/' + core, exist_ok=True)
    for game in games:
        # "cf" is RetroArch's name of the game's own emulator, "em" is RetroPie's.
        core = game.get('cf') or CORES[0]
        os.makedirs(paths.RETROARCH_CONFIGS + '/' + core, exist_ok=True)
        config = _config(game, screen, burn_fixed)
        if game.get('opt'):
            _set_options(core, game)
        files.write_text(emulators.config_path(core, game['r'], 'cfg'), '\n'.join(config) + '\n')
    # 4-way or 8-way, for a joystick that can switch.
    files.write_text(WAYS, ''.join('%s %s\n' % (game['r'], game['w']) for game in games))
    _pick_emulators(games)
