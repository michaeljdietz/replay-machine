"""The page of the burn-in setup where a new layer comes from: pictures that are here, and those on the internet."""
import collections
import os
import sys

import colors
import glyphs
import png
import shots
import ui
from burnin_pictures import UNREADABLE, available, is_own, read_game_picture, set_turns, turns_of
from burnin_screens import DIM, MARKED, PLAIN, STICK, VALUE, Page
from paths import SHM

# path: the file, or the place on the server. online: (name, kind, path) for shots.py, None for a file
Entry = collections.namedtuple('Entry', 'title path info online')
Picked = collections.namedtuple('Picked', 'name path turned info picture')

ON_SYSTEM, ON_NAME = -2, -1                             # the two rows above the pictures
ACROSS, ROWS_SEEN = 3, 2
PICTURES_TOP, PICTURES_HEIGHT = 97, 188
CELL_WIDTH, CELL_HEIGHT = 72, 96
THUMBNAIL = THUMBNAIL_WIDTH, THUMBNAIL_HEIGHT = 60, 80
MOST_LETTERS = 24


class PicturePage(Page):
    """A game looked up by name, or one of the pictures that are here already. Answers with a Picked."""
    one_press_at_a_time = True

    def __init__(self, stage):
        import settings_network                         # brings the whole phone page along: only when it's needed
        super().__init__(stage)
        self.system = 0
        self.words = ''
        self.online = False                             # is this what the search found?
        self.entries = self.files_here()
        self.at = ON_NAME
        self.top = 0                                    # the first row of pictures on the screen
        address = settings_network.phone_address()
        self.note = 'OR FROM YOUR PHONE: ' + address if address.startswith('HTTP') else None

    @staticmethod
    def files_here():
        return [Entry(name, path, info, None) for name, path, info in available()]

    def on_own_file(self):
        """Is the marked picture one that can be turned and deleted?"""
        return self.at >= 0 and not self.entries[self.at].online and is_own(self.entries[self.at].path)

    def picture(self, entry):
        """(its dots, a little version). Pictures from the internet are fetched when they are first shown"""
        pictures = self.stage.pictures
        if entry.path not in pictures:
            try:
                path, turned = entry.path, 0
                if entry.online:
                    path = SHM + '/cab-shot.png'
                    data = shots.get(entry.path)
                    with open(path, 'wb') as file:
                        file.write(data)
                    width, height = png.size(data)
                    turned = 3 if width > height else 0         # these are the right way up already
                else:
                    turned = turns_of(path)
                picture = read_game_picture(path, turned)
                pictures[entry.path] = picture, self.stage.thumbnail(picture, *THUMBNAIL)
            except (shots.Offline, *UNREADABLE) as error:
                print('picture not used:', entry.path, error, file=sys.stderr)
                pictures[entry.path] = None, None
        return pictures[entry.path]

    # -- what it looks like

    def draw(self):
        row = max(0, self.at) // ACROSS
        self.top = max(row - ROWS_SEEN + 1, min(self.top, row))
        self.stage.title('ADD A SCREEN')
        self.draw_rows()
        self.stage.hints(self.hint_items(), self.note)
        self.draw_scrollbar()
        self.draw_pictures()
        self.stage.screen.show()

    def draw_rows(self):
        dots = [colors.BACKGROUND] * (ui.W * PICTURES_TOP)
        rows = ((ON_SYSTEM, 47, 'SYSTEM', shots.SYSTEMS[self.system][0]),
                (ON_NAME, 65, 'GAME', self.words or 'TYPE ITS NAME'))
        for place, y, name, value in rows:
            marked = self.at == place
            if marked:
                ui.box(dots, y - 1, y + 15)
            ui.text(dots, name, 14, y + 3, 1, MARKED if marked else PLAIN)
            ui.text(dots, value, 226 - glyphs.width(value), y + 3, 1, MARKED if marked else VALUE)
        ui.text(dots, self.headline(), None, 86, 1, MARKED if self.at >= 0 else DIM)
        self.stage.screen.paint(dots, 44, PICTURES_TOP)

    def headline(self):
        if self.at >= 0:
            return self.entries[self.at].title.upper()[:36]
        if self.online:
            return 'FOUND: %d' % len(self.entries)
        return 'YOUR PICTURES' if self.entries else 'NO PICTURES HERE YET'

    def hint_items(self):
        items = [('play', 'USE IT' if self.at >= 0 else 'CHANGE')]
        if self.on_own_file():
            items += [('fav', 'DELETE'), ('S', 'TURN IT')]
        return items + [('back', 'BACK')]

    def draw_scrollbar(self):
        count, seen = len(self.entries), ROWS_SEEN * ACROSS
        if count <= seen:
            return
        first = self.top * ACROSS
        height = max(12, round(PICTURES_HEIGHT * min(count - first, seen) / count))
        lowest = PICTURES_TOP + PICTURES_HEIGHT - height
        self.stage.screen.rect(229, PICTURES_TOP, 5, PICTURES_HEIGHT, ui.BAR[0])
        self.stage.screen.rect(229, min(PICTURES_TOP + round(PICTURES_HEIGHT * first / count), lowest), 5, height,
                               ui.BAR[1])

    def draw_pictures(self):
        screen, first = self.stage.screen, self.top * ACROSS
        for i, entry in enumerate(self.entries[first:first + ROWS_SEEN * ACROSS]):
            x = 15 + i % ACROSS * CELL_WIDTH
            y = PICTURES_TOP + 4 + i // ACROSS * CELL_HEIGHT
            if entry.path not in self.stage.pictures:   # reading or fetching it takes a moment
                screen.rect(x, y, *THUMBNAIL, colors.PANEL)
                screen.show()
            thumbnail = self.picture(entry)[1]
            if thumbnail:
                screen.blit(x, y, thumbnail)
            else:
                screen.rect(x, y, *THUMBNAIL, colors.PANEL)
            if first + i == self.at:
                screen.frame(x, y, *THUMBNAIL, MARKED, 2)

    # -- what the buttons do

    def handle(self, code):
        self.note = None
        if code in STICK:
            self.move(code)
        elif code == ui.YELLOW:
            self.go_back()
        elif code in (ui.RED, ui.START) and self.at == ON_SYSTEM:
            self.choose_system()
        elif code in (ui.RED, ui.START) and self.at == ON_NAME:
            self.type_name()
        elif code == ui.RED:
            self.use()
        elif self.on_own_file():
            path = self.entries[self.at].path
            if code == ui.START:
                set_turns(path, turns_of(path) + 1)
                self.stage.pictures.pop(path, None)
            elif code == ui.BLUE:
                self.delete(path)

    def move(self, code):
        count = len(self.entries)
        if code in (ui.LEFT, ui.RIGHT):
            if self.at >= 0:
                self.at = (self.at + (1 if code == ui.RIGHT else -1)) % count
        elif code == ui.UP:
            if self.at >= ACROSS:
                self.at -= ACROSS
            else:
                self.at = ON_NAME if self.at >= 0 else ON_SYSTEM
        elif self.at == ON_SYSTEM:
            self.at = ON_NAME
        elif self.at == ON_NAME:
            self.at = 0 if count else ON_NAME
        elif self.at + ACROSS < count or self.at // ACROSS < (count - 1) // ACROSS:
            self.at = min(self.at + ACROSS, count - 1)

    def go_back(self):
        """From what was found to the pictures that are here, and from those to the page before."""
        if not self.online:
            self.close(None)
            return
        self.online = False
        self.entries, self.at, self.top = self.files_here(), ON_NAME, 0

    def choose_system(self):
        system = ui.choose(self.stage.keys, 'SYSTEM', [name for name, _ in shots.SYSTEMS], self.system)
        self.touch()
        if system is not None and system != self.system:
            self.system = system
            self.search()

    def type_name(self):
        words = ui.picker(self.stage.keys, 'NAME OF THE GAME', self.words, ui.GAME, 1, MOST_LETTERS)
        self.touch()
        if words is False:
            self.close(False)
        elif words:
            self.words = words.strip()
            self.search()

    def search(self):
        if not self.words:
            return
        name, folder = shots.SYSTEMS[self.system]
        ui.say('LOOKING FOR', self.words, 'teal:' + name)
        try:
            found = shots.find(folder, self.words)
        except shots.Offline:
            self.note = 'NO ANSWER FROM THE INTERNET'
            return
        if not found:
            self.note = 'NOTHING CALLED THAT. TRY ONE WORD'
            return
        self.online = True
        self.entries = [Entry('%s: %s' % (game, 'TITLE SCREEN' if kind == 'TITLE' else 'GAME'), path, None,
                              (game, kind, path)) for game, kind, path in found]
        self.at = self.top = 0

    def use(self):
        entry = self.entries[self.at]
        name, path = entry.title, entry.path
        picture = self.picture(entry)[0]
        if not picture:
            self.note = "CAN'T READ THIS PICTURE"
            return
        if entry.online:
            try:
                width, height = png.size(shots.get(path))
                path = shots.fetch(*entry.online)
                if width > height:
                    set_turns(path, 3)
            except (shots.Offline, OSError):
                self.note = 'IT COULD NOT BE SAVED'
                return
            name = name.split(':')[0].upper()
        self.close(Picked(name, path, turns_of(path) if is_own(path) else 0, entry.info, picture))

    def delete(self, path):
        if ui.choose(self.stage.keys, 'DELETE THIS PICTURE?', ['YES', 'NO'], None) == 0:
            try:
                os.remove(path)
                self.note = 'DELETED'
            except OSError:
                self.note = 'IT COULD NOT BE DELETED'
            self.entries = self.files_here()
            self.at = min(self.at, len(self.entries) - 1)
        self.touch()
