"""What every screen on the cabinet shares: lists, choices, the keyboard, the PIN and the pages of settings.

The drawing is in drawing.py. Its names are here too, so a screen needs only this module.
"""
import math
import os
import struct
import subprocess
import time
import wave
from collections import namedtuple

import controls
import glyphs
import hints  # noqa: F401 (screens use ui.hints)
import lock
from drawing import (  # noqa: F401 (for the screens)
    BACKGROUND, BAR, COLORS, FAINT, FIELD, FONT, HEIGHT, ROT, WIDTH,
    box, draw, draw_window, fill, frame, hint, label, printable, rich, rich_width, say, scrollbar, text, text_width,
    window)

# The keys of the stick and 1P Start. Which button sends RED, YELLOW and BLUE depends on the cabinet: load_buttons().
UP, DOWN, LEFT, RIGHT, START = 103, 108, 105, 106, 2
STICK = (UP, DOWN, LEFT, RIGHT)
RELEASED, PRESSED, HELD = 0, 1, 2       # what a key event says

ON_OFF = [(1, 'ON'), (0, 'OFF')]

NAME_LETTERS = ['ABCDEFGHIJKLM', 'NOPQRSTUVWXYZ', '0123456789-']
GAME_LETTERS = ['ABCDEFGHIJKLM', 'NOPQRSTUVWXYZ', '0123456789 ']
PASSWORD_LETTERS = ['abcdefghijklm', 'nopqrstuvwxyz', 'ABCDEFGHIJKLM', 'NOPQRSTUVWXYZ',
                    '0123456789 -_', '.,!?@#$%&*+=/', ':;"\'()[]{}<>|', '\\^~`']
SIGNS = {' ': 'SPACE', '-': 'DASH', '_': 'UNDERLINE', '|': 'STRAIGHT BAR', '`': 'BACK TICK', "'": 'SINGLE QUOTE',
         ',': 'COMMA', '.': 'DOT'}

IDLE_EDGE = (110, 80, 116)              # around a field that isn't picked, and the empty part of a slider
CHOSEN = (84, 50, 92)                   # behind the picked line of a window

BLIP = '/tmp/cab-blip.wav'
BLIP_RATE = 22050
BLIP_SAMPLES = 5200
BLIP_TONES = (523, 784)                 # Hz, one after the other


def load_buttons():
    """Sets RED = the button that plays and picks, YELLOW = goes back, BLUE = favorites, whichever ones do that here."""
    global RED, YELLOW, BLUE
    jobs = controls.load()
    RED, YELLOW, BLUE = (controls.CODE[jobs[job]] for job in ('play', 'back', 'fav'))


load_buttons()


def blip():
    """A short sound, about as loud as a game."""
    if not os.path.exists(BLIP):
        samples = []
        for i in range(BLIP_SAMPLES):
            tone = BLIP_TONES[0] if i < BLIP_SAMPLES // 2 else BLIP_TONES[1]
            fading = min(1, (BLIP_SAMPLES - i) / 800)
            samples.append(int(9000 * math.sin(2 * math.pi * tone * i / BLIP_RATE) * fading))
        with wave.open(BLIP, 'wb') as file:
            file.setnchannels(1)
            file.setsampwidth(2)
            file.setframerate(BLIP_RATE)
            file.writeframes(struct.pack('<%dh' % len(samples), *samples))
    subprocess.Popen(['aplay', '-q', BLIP], stderr=subprocess.DEVNULL)


def forget_presses(keys):
    """After something that took a while: drops what was pressed, finds the buttons if their driver has restarted."""
    keys.scan = 0
    keys.read(.2)


# ---- screens that stay until somebody is done

class Screen:
    """A screen with a main loop. It ends when somebody closes it, or when nobody has touched anything for a while.

    A screen of its own has draw() and handle(key). It calls close(result) when it is done, and resume() when
    another screen was on top of it.
    """
    patience = 180                      # seconds without a touch until it closes by itself
    repeats = ()                        # keys that count again and again while they are held
    repeat_pause = 0                    # seconds between two of those

    def __init__(self, keys):
        self.keys = keys
        self.touched = time.time()
        self.changed = True             # something has to be drawn
        self.note = None                # a line of news, until the next touch
        self._accepted = 0
        self._closed = False
        self._result = None
        self._drop_rest = False

    def run(self):
        while time.time() - self.touched < self.patience:
            self.update()
            for key, value in self.keys.read(.3):
                if not self.wants(key, value):
                    continue
                self.touched = self._accepted = time.time()
                self.changed = True
                self.note = None
                self._drop_rest = False
                self.handle(key)
                if self._closed:
                    return self._result
                if self._drop_rest:
                    break
        return self.timed_out()

    def update(self):
        if self.changed:
            self.draw()
            self.changed = False

    def wants(self, key, value):
        if value == HELD:
            return key in self.repeats and time.time() - self._accepted >= self.repeat_pause
        return value != RELEASED

    def close(self, result=None):
        self._closed = True
        self._result = result

    def resume(self):
        """Another screen was open: the time starts again, and what was pressed before it doesn't count any more."""
        self.touched = time.time()
        self._drop_rest = True

    def timed_out(self):
        """The result when nobody is there."""
        return None


class LetterPicker(Screen):
    """Letters picked with the stick. See picker()."""
    repeats = STICK
    repeat_pause = .09
    TOP = 112
    FIELD_LEFT, FIELD_RIGHT, FIELD_WORDS = 12, 228, 196
    CELL_WIDTH, CELL_HEIGHT = 17, 20

    def __init__(self, keys, title, start, sets, low, high, empty=''):
        super().__init__(keys)
        self.title = title
        self.text = start
        self.sets = sets
        self.low = low
        self.high = high
        self.empty = empty
        self.column = self.row = 0

    def draw(self):
        items = [('play', letter_name(self.letter()) if self.sets is PASSWORD_LETTERS else 'ADD'),
                 ('back', 'ERASE' if self.text else 'BACK'), ('S', 'DONE')]
        picture = frame(self.title, 2, items, self.note)
        if not self.text and self.empty and not self.note:
            text(picture, self.empty.strip(' ,'), None, 98, 1, FAINT)
        self._draw_field(picture)
        text(picture, '%d OF %d' % (len(self.text), self.high), -1, 97, 1, FAINT)
        for row, letters in enumerate(self.sets):
            for column, letter in enumerate(letters):
                self._draw_letter(picture, column, row, letter)
        draw(picture)

    def _draw_field(self, picture):
        """What there is so far, the end of it if it is too long, and the cursor."""
        shown = self.text
        while text_width(shown) * 2 > self.FIELD_WORDS:
            shown = shown[1:]
        fill(picture, self.FIELD_LEFT, 68, self.FIELD_RIGHT, 92, FIELD)
        text(picture, shown, 18, 74, 2, COLORS['white'], False)
        cursor = 18 + text_width(shown) * 2
        fill(picture, cursor, 74, cursor + 3, 88, COLORS['yellow'])

    def _draw_letter(self, picture, column, row, letter):
        x, y = 10 + column * self.CELL_WIDTH, self.TOP + row * self.CELL_HEIGHT
        color = COLORS['teal'] if letter.isdigit() else COLORS['white']
        if (column, row) == (self.column, self.row):
            fill(picture, x - 1, y - 2, x + 17, y + 18, COLORS['yellow'])
            color = BACKGROUND
        if letter == ' ':
            fill(picture, x + 2, y + 11, x + 14, y + 14, color)
        else:
            text(picture, letter, x + 9 - FONT[letter][0], y + 1, 2, color, False)

    def letter(self):
        return self.sets[self.row][self.column]

    def handle(self, key):
        if key in (UP, DOWN):
            self.row = (self.row + (1 if key == DOWN else -1)) % len(self.sets)
            self.column = min(self.column, len(self.sets[self.row]) - 1)
        elif key in (LEFT, RIGHT):
            self.column = (self.column + (1 if key == RIGHT else -1)) % len(self.sets[self.row])
        elif key == RED:
            if len(self.text) < self.high:
                self.text += self.letter()
            else:
                self.note = 'THAT IS THE LONGEST IT CAN BE'
        elif key == YELLOW:
            if self.text:
                self.text = self.text[:-1]
            else:
                self.close(None)
        elif key == START:
            if len(self.text) >= self.low or not self.text and self.empty:
                self.close(self.text)
            elif self.low > 1:
                self.note = 'NEEDS %d OR MORE' % self.low + self.empty
            else:
                self.note = 'PICK SOME LETTERS FIRST'

    def timed_out(self):
        return False


def letter_name(letter):
    """The words for a letter that is easy to mistake for another one."""
    if letter in SIGNS:
        return SIGNS[letter]
    if letter.isdigit():
        return 'NUMBER ' + letter
    if letter.isalpha():
        return ('CAPITAL ' if letter.isupper() else 'SMALL ') + letter
    return 'THE SIGN ' + letter


def picker(keys, title, start, sets, low, high, empty=''):
    """Letters picked with the stick, low to high of them.

    empty: words such as ', OR NONE AT ALL' if no letters are fine too. Returns the text, None = changed their mind,
    False = nobody is there.
    """
    return LetterPicker(keys, title, start, sets, low, high, empty).run()


class Adjuster(Screen):
    """More or less with the stick, in a window. See adjust()."""
    repeats = STICK
    LEFT_END, LONG = 32, 176

    def __init__(self, keys, title, values, at, word=str, live=None):
        super().__init__(keys)
        self.title = title
        self.values = values
        self.first = self.at = at
        self.word = word
        self.live = live

    def draw(self):
        picture, top = window(130, self.title)
        words = self.word(self.values[self.at])
        big = text_width(words) * 3 < 190
        text(picture, words, None, top + (40 if big else 43), 3 if big else 2, COLORS['yellow'])
        last = len(self.values) - 1
        filled = round(self.LONG * self.at / last) if last else self.LONG
        fill(picture, self.LEFT_END, top + 76, self.LEFT_END + self.LONG, top + 84, IDLE_EDGE)
        fill(picture, self.LEFT_END, top + 76, self.LEFT_END + filled, top + 84, COLORS['teal'])
        hint(picture, [('LR', 'CHANGE'), ('play', 'DONE'), ('back', 'CANCEL')], top=top + 100, wide=196)
        draw_window(picture)

    def handle(self, key):
        if key in STICK:
            step = 1 if key in (RIGHT, UP) else -1
            target = max(0, min(len(self.values) - 1, self.at + step))
            if target != self.at:
                self.at = target
                if self.live:
                    self.live(self.values[target])
        elif key in (RED, START):
            self.close(self.at)
        elif key == YELLOW:
            self.close(self._undo())

    def _undo(self):
        if self.live and self.at != self.first:
            self.live(self.values[self.first])

    def timed_out(self):
        return self._undo()


def adjust(keys, title, values, at, word=str, live=None):
    """More or less with the stick, in a window. live(value) = try it out right away.

    Returns the place in values, or None = left as it was.
    """
    return Adjuster(keys, title, values, at, word, live).run()


class Chooser(Screen):
    """One of several lines, in a window. See choose()."""
    repeats = (UP, DOWN)
    MOST = 9                            # lines at once
    HIGH = 20                           # one line

    def __init__(self, keys, title, options, at=None):
        super().__init__(keys)
        self.title = title
        self.options = options
        self.now = at
        self.at = at or 0
        self.top = 0

    def draw(self):
        shown = min(self.MOST, len(self.options))
        self.top = max(self.at - shown + 1, min(self.top, self.at))
        picture, y = window(70 + self.HIGH * shown, self.title)
        for number in range(self.top, self.top + shown):
            self._draw_option(picture, number, y + 36 + (number - self.top) * self.HIGH)
        hint(picture, [('play', 'CHOOSE'), ('back', 'CANCEL')], top=y + 45 + self.HIGH * shown, wide=196)
        scrollbar(picture, 218, y + 33, self.HIGH * shown - 4, len(self.options), self.top, shown)
        draw_window(picture)

    def _draw_option(self, picture, number, y):
        color = COLORS['white']
        if number == self.at:
            color = COLORS['yellow']
            fill(picture, 18, y - 3, 222, y + 15, CHOSEN)
        if number == self.now:
            for line, dots in enumerate(glyphs.disc(COLORS['teal'], 7)):
                for x, dot in enumerate(dots):
                    if dot:
                        picture[(y + 2 + line) * WIDTH + 24 + x] = dot
        label(picture, self.options[number], 40, y + 2, color)

    def handle(self, key):
        if key in (UP, DOWN):
            self.at = (self.at + (1 if key == DOWN else -1)) % len(self.options)
        elif key in (RED, START):
            self.close(self.at)
        elif key == YELLOW:
            self.close(None)


def choose(keys, title, options, at=None):
    """Pick one of these, in a window. at = the one it is now.

    Returns its place in the list, or None = left as it was.
    """
    return Chooser(keys, title, options, at).run()


# ---- the PIN

class PinPad(Screen):
    """Four digits with the stick. See pinpad()."""
    repeats = (UP, DOWN)
    repeat_pause = .12
    TOP, WIDE, HIGH = 140, 38, 54

    def __init__(self, keys, title, explanation, note=None, wait=60):
        super().__init__(keys)
        self.title = title
        self.explanation = explanation
        self.note = note
        self.patience = wait
        self.digits = [0] * 4
        self.at = 0

    def draw(self):
        last = self.at == len(self.digits) - 1
        items = [('UD', 'DIGIT'), ('play', 'DONE' if last else 'NEXT'), ('back', 'BACK')]
        picture = frame('PIN', 3, items, self.note)
        text(picture, self.title, None, 88, 1, COLORS['white'])
        if self.explanation:
            text(picture, self.explanation, None, 100, 1, FAINT)
        for place in range(len(self.digits)):
            self._draw_digit(picture, place)
        draw(picture)

    def _draw_digit(self, picture, place):
        """The one that is being picked is readable, with arrows. The ones before it are only a dot."""
        x, y = 26 + place * 50, self.TOP
        picked = place == self.at
        fill(picture, x, y, x + self.WIDE, y + self.HIGH, COLORS['yellow'] if picked else IDLE_EDGE)
        fill(picture, x + 2, y + 2, x + self.WIDE - 2, y + self.HIGH - 2, FIELD if picked else BACKGROUND)
        if picked:
            digit = str(self.digits[place])
            text(picture, digit, x + 21 - FONT[digit][0] * 2, y + 11, 4, COLORS['white'], False)
            for row in range(6):
                for line in (y - 12 + row, y + 65 - row):
                    fill(picture, x + 18 - row, line, x + 20 + row, line + 1, COLORS['white'])
        elif place < self.at:
            fill(picture, x + 15, y + 23, x + 23, y + 31, COLORS['white'])

    def handle(self, key):
        last = self.at == len(self.digits) - 1
        if key in (UP, DOWN):
            self.digits[self.at] = (self.digits[self.at] + (1 if key == UP else -1)) % 10
        elif key in (LEFT, RIGHT):
            self.at = (self.at + (1 if key == RIGHT else -1)) % len(self.digits)
        elif key == YELLOW:
            if self.at:
                self.at -= 1
            else:
                self.close(None)
        elif key == RED and not last:
            self.at += 1
        elif key in (RED, START):
            self.close(''.join(map(str, self.digits)))

    def timed_out(self):
        return False


def pinpad(keys, title, explanation, note=None, wait=60):
    """Four digits with the stick. Returns the PIN, None = changed their mind, False = nobody is there."""
    return PinPad(keys, title, explanation, note, wait).run()


def gate(keys):
    """Is this somebody who may change the settings?"""
    note = None
    for _ in range(5):
        pin = pinpad(keys, 'PIN FOR THE SETTINGS', None, note, 30)
        if not pin:
            return False
        if lock.right(pin):
            return True
        note = 'THAT IS NOT IT'
        blip()
    return False


def change_pin(keys):
    """Asks for a new PIN twice. Returns a line of news, None = changed their mind, True = nobody is there."""
    answers = []
    for title in ('PICK FOUR DIGITS', 'ONCE MORE, TO BE SURE'):
        pin = pinpad(keys, title, None)
        if not pin:
            return True if pin is False else None
        answers.append(pin)
    if answers[0] != answers[1]:
        return 'THOSE WERE NOT THE SAME'
    is_first = not lock.load()['pin']
    lock.put(answers[0])
    return 'THE SETTINGS ASK FOR IT NOW' if is_first else 'THE PIN IS CHANGED'


# ---- a page of settings, and what a setting can be

class Row(namedtuple('Row', 'name value action news verb', defaults=(None, None, None))):
    """One line of a page of settings.

    action: what the red button does. It gets the keys and may return a line of news. None = only to look at.
    An action with phone_form() and phone_answer() can also be changed on the phone page (settings_phone.py).
    news: words below the list while the line is picked. verb: the word for the red button, usually CHANGE.
    """
    __slots__ = ()


class _OneOf:
    """The action of a setting with a list of possible values. put(value) keeps one and may return a line of news."""
    kind = None

    def __init__(self, title, values, words, at, put):
        self.title = title
        self.values = values
        self.words = words
        self.at = at                    # the one it is now, -1 = none of them
        self.put = put

    def __call__(self, keys):
        at = self.ask(keys)
        return None if at is None else self.put(self.values[at])

    def phone_form(self):
        return dict(k=self.kind, o=self.words, at=self.at)

    def phone_answer(self, question):
        at = int(question['at'])
        if not 0 <= at < len(self.values):
            raise ValueError('no such answer')
        return self.put(self.values[at])


class Choice(_OneOf):
    """One of a few. options = [(value, words), ...]"""
    kind = 'choice'

    def __init__(self, title, options, now, put):
        values = [value for value, _ in options]
        at = values.index(now) if now in values else -1
        super().__init__(title, values, [words for _, words in options], at, put)

    def ask(self, keys):
        return choose(keys, self.title, self.words, None if self.at < 0 else self.at)


class Slider(_OneOf):
    """A setting that goes up and down. word(value) = how it is shown, live(value) = try it out right away."""
    kind = 'range'

    def __init__(self, title, values, now, word, put, live=None):
        nearest = min(range(len(values)), key=lambda at: abs(values[at] - now))
        super().__init__(title, values, [word(value) for value in values], nearest, put)
        self.word = word
        self.live = live

    def ask(self, keys):
        return adjust(keys, self.title, self.values, self.at, self.word, self.live)


class TextEntry:
    """A setting that is a text of low to high letters. secret = the phone page doesn't show it."""

    def __init__(self, title, start, sets, low, high, put, secret=False):
        self.title = title
        self.start = start
        self.sets = sets
        self.low = low
        self.high = high
        self.put = put
        self.secret = secret

    def __call__(self, keys):
        words = picker(keys, self.title, self.start, self.sets, self.low, self.high)
        return self.put(words) if words else None

    def phone_form(self):
        return dict(k='secret' if self.secret else 'text', o=[], at=-1, text='' if self.secret else self.start,
                    low=self.low, high=self.high, set=''.join(self.sets))

    def phone_answer(self, question):
        words = str(question['text'])
        if not self.low <= len(words) <= self.high:
            raise ValueError('too short or too long')
        if not self.secret:
            words = words.upper()
        if not set(words) <= set(''.join(self.sets)):
            raise ValueError('a letter that is not allowed')
        return self.put(words)


class DifferentOnPhone:
    """An action with a screen of its own on the cabinet, that is an ordinary setting on the phone page."""

    def __init__(self, on_cabinet, on_phone):
        self.on_cabinet = on_cabinet
        self.phone_form = on_phone.phone_form
        self.phone_answer = on_phone.phone_answer

    def __call__(self, keys):
        return self.on_cabinet(keys)


def named(options, now):
    """The words for a value."""
    return next((words for value, words in options if value == now), '?')


def setting(name, options, now, put, title=None):
    """The line of a setting that is one of a few."""
    return Row(name, named(options, now), Choice(title or name, options, now, put))


class Page(Screen):
    """One group of settings. See page()."""
    repeats = (UP, DOWN)
    MANY, TOO_MANY = 5, 9               # above this: small lines. Above that: a list that scrolls
    WINDOW = 8                          # lines at once when it scrolls
    LEFT_EDGE = 14

    def __init__(self, keys, title, rows, extra=None):
        super().__init__(keys)
        self.title = title
        self.get_rows = rows
        self.get_extra = extra
        self.at = self.top = 0
        self.rows = []
        self.extra = None

    def draw(self):
        self.extra = self.get_extra() if self.get_extra else None
        self.rows = [Row(*row) for row in self.get_rows()]
        count = len(self.rows)
        self.at = min(self.at, count - 1)
        row = self.rows[self.at]
        items = [('play', row.verb or 'CHANGE')] if row.action else []
        if self.extra:
            items.append(('fav', self.extra[0]))
        picture = frame(self.title, self._title_size(), items + [('back', 'BACK')], self.note)
        if count > self.MANY:
            self._draw_list(picture)
        else:
            for number in range(count):
                self._draw_large(picture, number, 74 + number * 40)
        if row.news and not self.note:
            text(picture, row.news, None, 278, 1, FAINT)
        draw(picture)

    def _title_size(self):
        wide = text_width(self.title.upper())
        return next((size for size in (3, 2) if wide * size < 224), 1)

    def _draw_list(self, picture):
        """Small lines: the name on the left, the value on the right."""
        count = len(self.rows)
        scrolls = count > self.TOO_MANY
        if scrolls:
            gap, edge, shown = 24, 221, self.WINDOW
            self.top = max(0, min(self.top, self.at), self.at - shown + 1)
        else:
            gap, edge, shown = min(28, 186 // count), 226, count
            self.top = 0
        for number in range(self.top, min(count, self.top + shown)):
            row = self.rows[number]
            y = 74 + (number - self.top) * gap
            name_color, value_color = COLORS['white'], COLORS['teal']
            if number == self.at:
                name_color = value_color = COLORS['yellow']
                box(picture, y - gap // 2 + 4, y + gap // 2 + 4)
            label(picture, row.name, self.LEFT_EDGE, y, name_color)
            wide = rich_width(row.value) if '{' in row.value else text_width(row.value.upper())
            label(picture, row.value, edge - wide, y, value_color)
        if scrolls:
            scrollbar(picture, 230, 66, 192, count, self.top, shown)

    def _draw_large(self, picture, number, y):
        """The value below the name, big if there is room."""
        row = self.rows[number]
        picked = number == self.at
        if picked:
            box(picture, y - 7, y + 31)
        label(picture, row.name, self.LEFT_EDGE, y - 1, COLORS['white'], button_shift=3)
        big = text_width(row.value.upper()) * 2 < 212
        color = COLORS['yellow' if picked else 'teal']
        text(picture, row.value, self.LEFT_EDGE, y + (10 if big else 13), 2 if big else 1, color)

    def handle(self, key):
        if key in (UP, DOWN):
            self.at = (self.at + (1 if key == DOWN else -1)) % len(self.rows)
        elif key == YELLOW:
            self.close(False)
        elif key == BLUE and self.extra:
            self._do(self.extra[1])
        elif key in (RED, START) and self.rows[self.at].action:
            self._do(self.rows[self.at].action)

    def _do(self, action):
        news = action(self.keys)
        self.note = news if isinstance(news, str) else None
        self.resume()

    def timed_out(self):
        return True


def page(keys, title, rows, extra=None):
    """One group of settings, until somebody goes back. Returns True = nobody is there.

    rows() = the lines, see Row; asked again after every touch. extra() = (words, action) for the third button, or None.
    """
    return Page(keys, title, rows, extra).run()


# Old names, until every caller is changed
W, H = WIDTH, HEIGHT
C = COLORS
F = FONT
ONOFF = ON_OFF
GAME = GAME_LETTERS
pick = Choice
