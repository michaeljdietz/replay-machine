"""Settings > Attract mode and Settings > Screensaver: what happens when nobody touches the cabinet"""
import re
import subprocess

import attract
import clips
import paths
import saver
import simple
import ui

STILL_PICTURE = 'A STILL PICTURE FOR HOURS CAN BURN IN'
OWN_LIST = 3
GAMES = [(0, 'ALL OF THEM'), (1, 'GREATEST HITS'), (2, 'FAVORITES'), (OWN_LIST, 'MY OWN LIST')]
LOUDNESS = [(0, 'OFF'), (1, 'QUIET'), (2, 'FULL')]
START, SECONDS, WHICH, SOUND = 0, 1, 2, 3       # the places in cab-attract.txt, see attract.py


def fetch_clips():
    """Fetches the clips of the games in the background. That goes on after the settings close."""
    subprocess.Popen(
        ['bash', '-c', 'pgrep -f clips.py || setsid nice -n 15 python3 %s/clips.py >> %s/cab-log.txt 2>&1 &'
                       % (paths.KIT, paths.SHARE)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# ---- Screensaver

def screensaver_rows():
    """Everything that happens when nobody touches the cabinet. All times count from the last touch."""
    black, close_game, power_off = saver.load()
    start = attract.load()[START]

    def set_close_game(minutes):
        saver.save(black, minutes, power_off)
        return None if minutes else STILL_PICTURE

    def set_start(minutes):
        saved = attract.load()
        saved[START] = minutes
        attract.save(saved)
        # The black screen has to come after attract mode, or nobody would ever see it.
        later = black
        if black and minutes and black <= minutes:
            later = next(choice for choice in saver.MENU if choice > minutes)
        saver.save(later, close_game, power_off)
        is_new = minutes and not start
        if is_new:
            fetch_clips()
        if later != black:
            return 'BLACK SCREEN NOW AFTER ' + saver.word(later)
        return 'GETTING THE CLIPS. LEAVE THE CAB ON' if is_new and not clips.status()[0] else None

    def set_black(minutes):
        saver.save(minutes, close_game, power_off)
        if not minutes and not start:
            return STILL_PICTURE
        return "TOO SOON: ATTRACT MODE WON'T SHOW" if minutes and start and minutes <= start else None

    def set_power_off(minutes):
        saver.save(black, close_game, minutes)

    def row(name, choices, now, put, news=None):
        return ui.Row(name, saver.word(now), ui.Slider(name, choices, now, saver.word, put), news)

    return [
        row('CLOSE GAME AFTER', saver.GAME, close_game, set_close_game),
        row('MENU TO ATTRACT MODE AFTER', attract.START, start, set_start),
        row('MENU TO BLACK SCREEN AFTER', saver.MENU, black, set_black),
        row('MENU TO POWER OFF AFTER', saver.OFF, power_off, set_power_off,
            'TO WAKE IT, SWITCH THE CAB OFF AND ON' if power_off else None),
    ]


# ---- Attract mode

def sort_name(name):
    return re.sub(r'^(THE|A) ', '', name.upper())


class OwnListPage(ui.Screen):
    """The games of your own list, by name. games = [(name, picture name), ...], sorted."""
    repeats = (ui.UP, ui.DOWN)
    repeat_pause = .09
    SHOWN = 10

    def __init__(self, keys, games):
        super().__init__(keys)
        self.games = games
        self.letters = [sort_name(name)[:1] for name, _ in games]
        self.listed = attract.mine()
        self.at = 0

    def draw(self):
        items = [('play', 'TAKE IT OFF' if self.games[self.at][1] in self.listed else 'PUT IT ON'),
                 ('LR', 'LETTER'), ('back', 'BACK')]
        picture = ui.frame('MY LIST: %d' % len(self.listed), 2, items, None)
        top = max(0, min(len(self.games) - self.SHOWN, self.at - self.SHOWN // 2))
        ui.scrollbar(picture, 231, 68, 198, len(self.games), top, self.SHOWN)
        for number, (name, game) in enumerate(self.games[top:top + self.SHOWN], top):
            y = 72 + (number - top) * 20
            picked = number == self.at
            if picked:
                ui.box(picture, y - 5, y + 13)
            ui.text(picture, name[:32], 28, y, 1, ui.COLORS['yellow' if picked else 'white'])
            self._draw_mark(picture, 13, y - 1, game in self.listed)
        ui.draw(picture)

    def _draw_mark(self, picture, x, y, full):
        """A little square, full if the game is on the list."""
        teal, size = ui.COLORS['teal'], 9
        if full:
            ui.fill(picture, x, y, x + size, y + size, teal)
            return
        for line in (y, y + size - 1):
            ui.fill(picture, x, line, x + size, line + 1, teal)
        for column in (x, x + size - 1):
            ui.fill(picture, column, y, column + 1, y + size, teal)

    def handle(self, key):
        if key in (ui.UP, ui.DOWN):
            self.at = (self.at + (1 if key == ui.DOWN else -1)) % len(self.games)
        elif key == ui.RIGHT:
            self.at = self._next_letter()
        elif key == ui.LEFT:
            self.at = self._previous_letter()
        elif key == ui.RED:
            self.listed ^= {self.games[self.at][1]}
            attract.keep(self.listed)
        elif key in (ui.YELLOW, ui.START):
            self.close()

    def _next_letter(self):
        """The first game with the next letter. After the last letter comes the first game."""
        letter = self.letters[self.at]
        return next((at for at in range(self.at + 1, len(self.letters)) if self.letters[at] != letter), 0)

    def _previous_letter(self):
        """The first game with the letter before this one. Before the first letter comes the last one."""
        letter = self.letters[self.at]
        at = next((at for at in range(self.at - 1, -1, -1) if self.letters[at] != letter), len(self.letters) - 1)
        while at and self.letters[at - 1] == self.letters[at]:
            at -= 1
        return at


def own_list_page(keys):
    games = sorted(((name, game) for game, (name, _) in simple.games().items()), key=lambda game: sort_name(game[0]))
    return OwnListPage(keys, games).run() if games else 'NO GAMES HERE'


def attract_rows():
    saved = attract.load()
    have, wanted = clips.status() if saved[START] else (0, 0)

    def put(place, value):
        saved[place] = value
        attract.save(saved)

    def set_games(which):
        put(WHICH, which)
        return 'NO CLIPS FOR THESE YET' if which != OWN_LIST and have and not attract.games(which) else None

    def seconds(value):
        return '%d SEC' % value

    games = ui.Choice('GAMES', GAMES, saved[WHICH], set_games)

    def pick_games(keys):
        picked = games.ask(keys)
        if picked is None:
            return None
        news = set_games(GAMES[picked][0])
        return own_list_page(keys) if GAMES[picked][0] == OWN_LIST else news

    news = None
    if not saved[START]:
        news = 'IT IS OFF. SEE SCREENSAVER'
    elif have < wanted:
        news = 'CLIPS HERE: %d OF %d' % (have, wanted)
    return [
        ui.Row('GAMES', ui.named(GAMES, saved[WHICH]), ui.DifferentOnPhone(pick_games, games), news),
        ui.Row('EACH GAME PLAYS', seconds(saved[SECONDS]),
               ui.Slider('EACH GAME PLAYS', attract.SECS, saved[SECONDS], seconds, lambda value: put(SECONDS, value)),
               news),
        ui.setting('SOUND', LOUDNESS, saved[SOUND], lambda value: put(SOUND, value))._replace(news=news),
    ]
