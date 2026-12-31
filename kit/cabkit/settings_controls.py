"""Settings > Controls: the stick, what each button does, and where the buttons are"""
import glob
import subprocess
import time

import controls
import fast
import files
import hints
import paths
import ui
import web_common

STICK_FILE = paths.SHARE + '/cab-stick.txt'
STICK_NOW = paths.SHM + '/cab-way'      # which way the stick is set right now. The scripts around a game read it
SERVOSTIK_USB = 'd209', '1700'
STICK_WAYS = [('auto', "4/8-WAY, EACH GAME'S OWN"), ('4', '4-WAY ONLY'), ('8', '8-WAY ONLY')]
STICK_WORDS = {'auto': '4/8-WAY', '4': '4-WAY', '8': '8-WAY'}

JOBS = dict(play='PLAY AND OPEN', back='GO BACK', fav='FAVORITE', settings='SETTINGS', switch='ALL GAMES / FAVORITES',
            setup='SET UP THIS GAME', sort='SORT THE GAMES', show='GROUP THE GAMES', exit='LEAVE A GAME',
            coin='ADD A COIN', grab='PICTURE OF A GAME')
# Some jobs need only one button. The others go together with 1P Start, and some of those with the stick.
ALONE = ('play', 'back', 'fav')
WITH_STICK = ('settings', 'switch', 'coin')
# A cabinet can have a real coin slot, or nobody should change the games.
MAY_BE_OFF = ('coin',) + controls.MENU_JOBS

KEY_LEAVE, KEY_COIN = 1, 6              # what the button driver sends by itself for two of the pairs
LEEWAY = 2.                             # seconds until the second of two buttons held together. As in volume.py
ASK_SECONDS = 10                        # nobody presses anything: leave it as it is


# ---- the stick

def has_servostik():
    """A stick that can change between 4 and 8 ways, on a USB cable."""
    return any((files.read_text(device + '/idVendor').strip(), files.read_text(device + '/idProduct').strip())
               == SERVOSTIK_USB for device in glob.glob('/sys/bus/usb/devices/*'))


def stick_way():
    """auto = every game gets the way its own stick worked, 4 or 8 = always that"""
    way = files.read_text(STICK_FILE).strip()
    return way if way in ('4', '8') else 'auto'


def set_stick(way):
    now = '8' if way == '8' else '4'
    if subprocess.call(['sudo', 'python3', paths.KIT + '/servostik.py', now],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL):
        return 'SERVOSTIK USB CABLE NOT FOUND'
    files.write_text(STICK_FILE, way + '\n')
    files.write_text(STICK_NOW, now)
    return None


# ---- which button does what

def set_fast(on):
    fast.put(on)
    return 'IF A GAME STUTTERS, TURN THIS OFF' if on else None


def map_inputs(keys):
    """The button driver's own questions: which wire is which button."""
    subprocess.call(['bash', paths.KIT + '/driver.sh', 'setup', str(ui.ROT)])
    time.sleep(1)
    ui.forget_presses(keys)
    return 'DONE'


def with_new_buttons(keys, open_page):
    """Runs open_page(jobs), which may change the buttons. Everything that shows one of them follows when it closes."""
    before = controls.load()
    try:
        open_page(before)
    finally:
        ui.load_buttons()
        changed = controls.load() != before
        if changed:
            _use_new_buttons(keys)
    return 'DONE' if changed else None


def _use_new_buttons(keys):
    ui.say('SAVING')
    controls.pictures()
    subprocess.call(['bash', paths.KIT + '/driver.sh'])         # it makes leaving a game and the coin
    time.sleep(1)
    ui.forget_presses(keys)
    # The bars around the games take a minute or two: in the background.
    subprocess.Popen(
        ['bash', '-c', 'pkill -f "controls.py frames"; pkill -f /volume.py; '
                       'setsid nice python3 %s/controls.py frames < /dev/null >> %s/cab-log.txt 2>&1 &'
                       % (paths.KIT, paths.SHARE)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class ButtonCatcher:
    """Asks for the real thing: whoever wants another button for a job presses it.

    fits(pressed) gets a set of 'S' (1P Start), 'U', 'D', 'L', 'R', 0, 1 and 2, and returns the value to keep, or None
    if that can't be it. driver_jobs: the buttons the driver was started with. It sends keys of its own for two pairs.
    """
    ORDER = 'S012LRUD'                  # 1P Start stands first in the picture
    ZOOM = 3

    def __init__(self, keys, title, ask, fits, driver_jobs):
        self.keys = keys
        self.title = title
        self.ask = ask
        self.fits = fits
        self.meaning = {ui.START: ('S',), ui.UP: ('U',), ui.DOWN: ('D',), ui.LEFT: ('L',), ui.RIGHT: ('R',),
                        KEY_LEAVE: ('S', driver_jobs['exit'])}
        if driver_jobs['coin'] != 'N':
            self.meaning[KEY_COIN] = 'S', driver_jobs['coin']
        self.meaning.update((controls.CODE[button], (button,)) for button in range(3))
        self.end = time.time() + ASK_SECONDS
        self.wrong = False
        self._start_over()

    def _start_over(self):
        self.pressed = set()
        self.down = set()               # keys that are still held
        self.first = 0                  # when the first one came
        self.drawn = None

    def run(self):
        """The value, or None if nobody presses anything."""
        self._wait_until_quiet()
        while time.time() < self.end:
            self._draw()
            self._read()
            if self.pressed and (not self.down or time.time() - self.first > LEEWAY):
                value = self.fits(self.pressed)
                if value is not None:
                    self._confirm()
                    return value
                self._wait_for_release(time.time() + 3)
                self._start_over()
                self.wrong = True
                self.end = time.time() + ASK_SECONDS
        return None

    def _wait_until_quiet(self):
        """The push that opened this doesn't count."""
        quiet = time.time() + .4
        while time.time() < quiet:
            if self.keys.read(.1):
                quiet = max(quiet, time.time() + .2)

    def _read(self):
        for key, value in self.keys.read(.05):
            if key not in self.meaning or value == ui.HELD:
                continue
            if value == ui.RELEASED:
                self.down.discard(key)
                continue
            if not self.pressed:
                self.first = time.time()
            self.pressed.update(self.meaning[key])
            self.down.add(key)

    def _read_releases(self):
        for key, value in self.keys.read(.1):
            if value == ui.RELEASED:
                self.down.discard(key)

    def _wait_for_release(self, end):
        while self.down and time.time() < end:
            self._read_releases()

    def _draw(self):
        seconds = int(self.end - time.time() + .99)
        if (seconds, len(self.pressed)) == self.drawn:
            return
        self.drawn = seconds, len(self.pressed)
        picture, top = ui.window(150, self.title)
        if self.pressed:
            self._draw_pressed(picture, top)
        else:
            ui.rich(picture, self.ask, None, top + 56, ui.COLORS['yellow'])
            if self.wrong:
                ui.rich(picture, "THAT ONE CAN'T DO IT", None, top + 80, ui.COLORS['orange'])
            ui.text(picture, 'OR WAIT %d SEC TO LEAVE IT AS IT IS' % seconds, None, top + 126, 1, ui.FAINT)
        ui.draw_window(picture)

    def _draw_pressed(self, picture, top):
        """What was pressed, as large as it is easy to see."""
        control = '+'.join(sorted(map(str, self.pressed), key=self.ORDER.index))
        rows = hints.held(control, controls.load())
        left = (ui.WIDTH - len(rows[0]) * self.ZOOM) // 2
        for number, row in enumerate(rows):
            y = top + 48 + number * self.ZOOM
            for column, dot in enumerate(row):
                if dot:
                    x = left + column * self.ZOOM
                    ui.fill(picture, x, y, x + self.ZOOM, y + self.ZOOM, controls.INK if dot == 'ink' else tuple(dot))

    def _confirm(self):
        picture, top = ui.window(150, self.title)
        self._draw_pressed(picture, top)
        ui.text(picture, 'GOT IT', None, top + 114, 2, ui.COLORS['teal'])
        ui.draw_window(picture)
        end = time.time() + 1.4
        while time.time() < end or self.down:       # not before everything is let go, or it would count for the page
            self._read_releases()
            if time.time() > end + 5:
                break


def control_words(jobs, job):
    """The picture of what does a job, for ui.rich()."""
    if jobs[job] == 'N':
        return 'OFF'
    return ('{%s}' if job in ALONE else '{S}{+}{%s}') % jobs[job]


def fitting(job, pressed):
    """The button or the way of the stick, if what was pressed can do this job. Otherwise None."""
    rest = pressed - {'S'}
    if len(rest) != 1 or ('S' in pressed) == (job in ALONE):
        return None
    value = next(iter(rest))
    return value if value in (('U', 'D') if job in WITH_STICK else (0, 1, 2)) else None


def with_job(jobs, job, value):
    """The buttons with another one for this job. A job that loses its button gets the old one."""
    if jobs[job] == value:
        return jobs
    if job in controls.MENU_JOBS:
        return controls.give(jobs, job, value)
    if job == 'coin':
        return dict(jobs, coin=value)
    return controls.change(jobs, job, (value - jobs[job]) % 3 if isinstance(value, int) else 1)


def change_job(keys, job, driver_jobs):
    name = JOBS[job]
    if job in MAY_BE_OFF:
        is_off = controls.load()[job] == 'N'
        picked = ui.choose(keys, name, ['PRESS THE BUTTONS', 'OFF'], int(is_off))
        if picked is None:
            return None
        if picked == 1:
            controls.save(dict(controls.load(), **{job: 'N'}))
            ui.load_buttons()
            return None
    if job in ALONE:
        ask = 'PRESS THE BUTTON FOR IT'
    else:
        ask = 'HOLD {S} AND PUSH {UD}' if job in WITH_STICK else 'HOLD {S} AND PRESS A BUTTON'
    value = ButtonCatcher(keys, name, ask, lambda pressed: fitting(job, pressed), driver_jobs).run()
    if value is None:
        return None
    before = controls.load()
    after = with_job(before, job, value)
    controls.save(after)
    ui.load_buttons()
    moved = next((other for other in JOBS if other != job and after[other] != before[other]), None)
    return '%s IS NOW  %s' % (JOBS[moved], control_words(after, moved)) if moved else None


def reset_jobs(keys):
    if ui.choose(keys, 'PUT IT ALL BACK?', ['YES, THE WAY IT CAME', 'NO'], None) == 0:
        controls.save(dict(controls.FIRST, colors=controls.load()['colors']))
        ui.load_buttons()


def job_rows(driver_jobs):
    jobs = controls.load()

    def row(job):
        return ui.Row(JOBS[job], control_words(jobs, job), lambda keys: change_job(keys, job, driver_jobs))

    return [row(job) for job in JOBS] + [ui.Row('RESET', '', reset_jobs)]


def job_page(keys):
    return with_new_buttons(keys, lambda jobs: ui.page(keys, 'MENU CONTROLS', lambda: job_rows(jobs)))


# ---- where the buttons are

class LayoutPage(ui.Screen):
    """Where the buttons are on this cabinet, how big, and their colors. The phone page shows them the same way.

    A place is [middle across, middle down, size], all as parts of the panel.
    """
    LEFT, TOP, WIDE, HIGH = 18, 84, 204, 136        # the panel on the screen
    MARGIN = 8
    SIZES = [round(.2 + .02 * step, 2) for step in range(14)]
    STEP_ACROSS, STEP_DOWN = .01, .015              # the same distance on the screen, more or less

    def __init__(self, keys):
        super().__init__(keys)
        self.places = [list(place) for place in web_common.button_places() or controls.PLACES]
        self.at = 0
        self.old_place = None                       # while a button is being moved: where it was
        self.jobs = None

    def draw(self):
        self.jobs = controls.load()
        if self.old_place:
            items = [('ALL', 'MOVE IT'), ('play', 'DONE'), ('back', 'CANCEL')]
        else:
            items = [('LR', 'NEXT/PREVIOUS'), ('play', 'CHANGE'), ('back', 'BACK')]
        picture = ui.frame('BUTTON LAYOUT', 2, items, None)
        ui.fill(picture, 10, self.TOP - self.MARGIN, 230, self.TOP + self.HIGH + self.MARGIN, ui.FIELD)
        for button in range(len(self.places)):
            self._draw_button(picture, button)
        ui.draw(picture)

    def _draw_button(self, picture, button):
        """A disc with a darker rim, and a ring around it if it is the picked one."""
        across, down, size = self.places[button]
        radius = size * self.WIDE / 2
        middle_x, middle_y = self.LEFT + across * self.WIDE, self.TOP + down * self.HIGH
        color = controls.COLORS[self.jobs['colors'][button]]
        rim = tuple(part * 6 // 10 for part in color)
        ring = ui.COLORS['teal' if self.old_place else 'white'] if button == self.at else None
        first_line, end_line = self.TOP - self.MARGIN, self.TOP + self.HIGH + self.MARGIN
        for y in range(max(first_line, int(middle_y - radius - 6)), min(end_line, int(middle_y + radius + 7))):
            for x in range(max(0, int(middle_x - radius - 6)), min(ui.WIDTH, int(middle_x + radius + 7))):
                distance = ((x - middle_x) ** 2 + (y - middle_y) ** 2) ** .5
                if distance <= radius:
                    picture[y * ui.WIDTH + x] = color if distance < radius - 3 else rim
                elif ring and radius + 2 < distance <= radius + 5:
                    picture[y * ui.WIDTH + x] = ring

    def handle(self, key):
        if self.old_place:
            self._move(key)
        elif key in (ui.LEFT, ui.UP):
            self.at = (self.at - 1) % len(self.places)
        elif key in (ui.RIGHT, ui.DOWN):
            self.at = (self.at + 1) % len(self.places)
        elif key == ui.YELLOW:
            self.close()
        elif key in (ui.RED, ui.START):
            self._change()
            self.resume()

    def _move(self, key):
        place = self.places[self.at]
        if key in (ui.LEFT, ui.RIGHT):
            step = self.STEP_ACROSS if key == ui.RIGHT else -self.STEP_ACROSS
            place[0] = round(max(.1, min(.9, place[0] + step)), 2)
        elif key in (ui.UP, ui.DOWN):
            step = self.STEP_DOWN if key == ui.DOWN else -self.STEP_DOWN
            place[1] = round(max(.1, min(.9, place[1] + step)), 3)
        elif key == ui.YELLOW:
            self.places[self.at] = self.old_place
            self._stop_moving()
        elif key in (ui.RED, ui.START):
            self._stop_moving()
            web_common.set_button_places(self.places)

    def _start_moving(self):
        self.old_place = list(self.places[self.at])
        self.repeats = ui.STICK

    def _stop_moving(self):
        self.old_place = None
        self.repeats = ()

    def _change(self):
        picked = ui.choose(self.keys, 'THIS BUTTON', ['COLOR', 'PLACE', 'SIZE', 'ALL THE WAY IT CAME'])
        if picked == 0:
            self._change_color()
        elif picked == 1:
            self._start_moving()
        elif picked == 2:
            self._change_size()
        elif picked == 3:
            self.places = [list(place) for place in controls.PLACES]
            web_common.set_button_places(self.places)
            controls.save(dict(self.jobs, colors=list(controls.FIRST['colors'])))

    def _change_color(self):
        names = list(controls.COLORS)
        now = names.index(self.jobs['colors'][self.at])
        picked = ui.choose(self.keys, 'COLOR', ['{%s} %s' % (name, name) for name in names], now)
        if picked is not None:
            controls.save(controls.change(self.jobs, self.at, picked - now))

    def _change_size(self):
        size = self.places[self.at][2]
        nearest = min(range(len(self.SIZES)), key=lambda at: abs(self.SIZES[at] - size))
        picked = ui.adjust(self.keys, 'SIZE', self.SIZES, nearest, lambda value: str(self.SIZES.index(value) + 1))
        if picked is not None:
            self.places[self.at][2] = self.SIZES[picked]
            web_common.set_button_places(self.places)


def layout_page(keys):
    return with_new_buttons(keys, lambda jobs: LayoutPage(keys).run())


def rows():
    way = stick_way()
    if has_servostik():
        stick = ui.Row('JOYSTICK', STICK_WORDS[way], ui.Choice('JOYSTICK', STICK_WAYS, way, set_stick))
    else:
        stick = ui.Row('JOYSTICK', 'NO SERVOSTIK FOUND')
    return [
        stick,
        ui.setting('FAST CONTROLS', ui.ON_OFF, int(fast.on()), set_fast),
        ui.Row('MENU CONTROLS', 'CONFIGURE', job_page, None, 'OPEN'),
        ui.Row('BUTTON LAYOUT', 'CONFIGURE', layout_page, None, 'OPEN'),
        ui.Row('INPUT MAPPING', 'CONFIGURE', map_inputs, None, 'START'),
    ]
