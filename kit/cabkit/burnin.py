"""The burn-in fix, Settings > Display > Screen burn: the list of its layers, and what can be done with each.

Which layers there are and how they make one pattern: burnin_layers.py.
The pages behind this list: burnin_picker.py and burnin_screens.py.
"""
import json
import time

import burn
import ui
from burnin_layers import (PARTS, built_in_line, finish, is_built_in, kept, load_layers, save_layers,
                           together)
from burnin_pictures import GAME_HEIGHT, GAME_WIDTH, UNREADABLE, available, first_place, read_game_picture
from burnin_picker import PicturePage
from burnin_pieces import COLOR, KEEP, LOSS, RUNS, find_pieces, is_among
from burnin_screens import HELD, PiecesPage, PlacePage, Stage, StrengthPage


IDLE_SECONDS = 180
READ_SECONDS = .3
MOST_LAYERS = 6
LONGEST_NAME = 16

LEFT_EDGE, ROOM = 14, 212                               # where the little pictures are, and the space they share
PICTURES_TOP, GAP, WIDEST = 134, 8, 46
DARK_GLASS, PLUS_GLASS, EDGE = (12, 8, 14), (46, 28, 52), (74, 48, 84)
WORN = (235, 225, 245)
SWITCHED_OFF = .3                                       # how bright the picture of a layer is that doesn't count
FAINTEST_WEAR = 6                                       # of 255


class LayerRemoved(Exception):
    """Leaves the page of a layer that is gone."""


def _info_of(layer):
    """What the kit knows about the game of this layer."""
    return next((info for _, path, info in available() if path == layer['file']), None)


def _worn_near(x, y, across, boxes):
    """The deepest wear of the built-in pattern around this spot of the upright screen, as far as its parts are used."""
    deepest = 0
    for left, top, right, bottom in boxes:
        if left <= x + 4 and x < right and top <= y + 4 and y < bottom:
            columns = range(x, min(burn.UPRIGHT_WIDTH, x + across + 1))
            deepest = max(deepest, max(max(built_in_line(column, y, y + 5)) for column in columns))
    return deepest


def _built_in_thumbnail(layer, width, height, light):
    boxes = [part[1:] for part, piece in zip(PARTS, layer['pieces']) if piece[LOSS]]
    dots = [[DARK_GLASS] * width for _ in range(height)]
    for y in range(height):
        for x in range(width):
            worn = _worn_near(x * burn.UPRIGHT_WIDTH // width, y * burn.UPRIGHT_HEIGHT // height,
                              burn.UPRIGHT_WIDTH // width, boxes)
            if worn > FAINTEST_WEAR:
                strength = min(1, .35 + worn / 160) * light
                dots[y][x] = tuple(int(value * strength) for value in WORN)
    return dots


def _thumbnail(layer, width, height, light):
    """A little picture of what a layer holds, as lines of colors."""
    if is_built_in(layer):
        return _built_in_thumbnail(layer, width, height, light)
    dots = [[DARK_GLASS] * width for _ in range(height)]
    for piece in kept(layer):
        color = tuple(int(value * light) for value in piece[COLOR])
        for y, start, end, _ in piece[RUNS]:
            if 0 <= y < GAME_HEIGHT:
                first = max(0, start) * width // GAME_WIDTH
                last = max(first + 1, min(GAME_WIDTH, end) * width // GAME_WIDTH)
                for x in range(first, last):
                    dots[y * height // GAME_HEIGHT][min(x, width - 1)] = color
    return dots


class LayerList:
    """The switch for the whole fix, and below it a little picture for each layer and a plus."""

    def __init__(self, keys):
        self.keys = keys
        self.stage = Stage(keys)
        self.layers = load_layers()
        self.on = int(burn.load_settings()[2] > 0)
        self.first = self.state()
        self.at = 0                                     # the marked layer. One more than there are = the plus
        self.on_switch = True
        self.note = None
        self.thumbnails = {}
        self.touched = 0

    def state(self):
        """To see if anything was changed."""
        return json.dumps([self.layers, self.on])

    def places(self):
        return len(self.layers) + (len(self.layers) < MOST_LAYERS)

    # -- what it looks like

    def draw(self):
        if self.on_switch:
            items = [('play', 'CHANGE')]
        else:
            items = [('LR', 'NEXT/PREVIOUS'), ('play', 'ADD A SCREEN' if self.at == len(self.layers) else 'OPEN')]
        dots = ui.frame('SCREEN BURN', 3, items + [('back', 'BACK')], self.note)
        if self.on_switch:
            ui.box(dots, 67, 98)
        ui.text(dots, 'BURN-IN FIX', 14, 73, 1, ui.C['white'])
        ui.text(dots, ui.named(ui.ONOFF, self.on), 14, 84, 2, ui.C['yellow' if self.on_switch else 'teal'])
        ui.text(dots, 'SCREENS', 14, 118, 1, ui.C['white'])
        count = self.places()
        width = min(WIDEST, (ROOM - GAP * (count - 1)) // count)
        for i in range(count):
            self.draw_place(dots, i, LEFT_EDGE + i * (width + GAP), width)
        ui.draw(dots)

    def draw_place(self, dots, i, x, width):
        marked = i == self.at and not self.on_switch
        if i < len(self.layers):
            lines = self.thumbnail(self.layers[i], width, width * 4 // 3)
        else:
            lines = [[PLUS_GLASS] * width for _ in range(width)]
            middle, arm = width // 2, width // 4
            color = ui.C['yellow' if marked else 'white']
            for along in range(middle - arm, middle + arm + 1):
                for across in (middle - 1, middle):
                    lines[along][across] = lines[across][along] = color
        for y, line in enumerate(lines, PICTURES_TOP):
            dots[y * ui.W + x:y * ui.W + x + width] = line
        self.draw_edge(dots, x, width, len(lines), marked)

    @staticmethod
    def draw_edge(dots, x, width, height, marked):
        """A line around a little picture, two for the marked one."""
        thick = 2 if marked else 1
        left, top, right, bottom = x - thick, PICTURES_TOP - thick, x + width + thick, PICTURES_TOP + height + thick
        for y in range(top, bottom):
            inside = PICTURES_TOP <= y < PICTURES_TOP + height
            for start, end in ((left, x), (x + width, right)) if inside else ((left, right),):
                dots[y * ui.W + start:y * ui.W + end] = [ui.C['yellow'] if marked else EDGE] * (end - start)

    def thumbnail(self, layer, width, height):
        """Takes a moment, so it is only drawn again when something it shows was changed."""
        shown = [piece[LOSS] > 0 for piece in layer['pieces']] if is_built_in(layer) else layer['pieces']
        key = json.dumps([shown, layer['on'], self.on, width])
        if key not in self.thumbnails:
            light = 1 if layer['on'] and self.on else SWITCHED_OFF
            self.thumbnails[key] = _thumbnail(layer, width, height, light)
        return self.thumbnails[key]

    # -- what the buttons do

    def run(self):
        self.touched = time.time()
        changed = True
        while time.time() - self.touched < IDLE_SECONDS:
            self.at = min(self.at, self.places() - 1)
            if changed:
                self.draw()
                changed = False
            for code, state in self.keys.read(READ_SECONDS):
                if state != 1 and not (state == HELD and code in (ui.LEFT, ui.RIGHT)):
                    continue
                if code == ui.YELLOW:
                    return
                self.touched = time.time()
                changed = True
                self.note = None
                if code in (ui.RED, ui.START):
                    self.press()
                    self.touched = time.time()
                    break                               # another page was open: what came with this press is old
                self.move(code)

    def move(self, code):
        if code in (ui.UP, ui.DOWN):
            self.on_switch = code == ui.UP
        elif code in (ui.LEFT, ui.RIGHT) and not self.on_switch:
            self.at = (self.at + (1 if code == ui.RIGHT else -1)) % self.places()

    def press(self):
        if self.on_switch:
            values = [value for value, _ in ui.ONOFF]
            chosen = ui.choose(self.keys, 'BURN-IN FIX', [words for _, words in ui.ONOFF], values.index(self.on))
            if chosen is not None:
                self.on = values[chosen]
        elif self.at < len(self.layers):
            self.note = self.open(self.layers[self.at])
        else:
            self.note = self.add()

    def open(self, layer):
        """The page of one layer. A note for this one"""
        try:
            ui.page(self.keys, layer['name'], lambda: self.rows(layer))
        except LayerRemoved:
            return 'LAYER REMOVED'
        return None

    def rows(self, layer):
        """The settings of a layer, the way ui.page wants them."""
        def switch(on):
            layer['on'] = on

        def drop_parts(_):
            answer = self.drop_parts(layer)
            return answer if isinstance(answer, str) else None

        def move(_):
            PlacePage(self.stage, layer, together(self.layers, layer)).run()
            save_layers(self.layers)

        def change_strength(_):
            StrengthPage(self.stage, layer, together(self.layers, layer)).run()
            save_layers(self.layers)

        def remove(keys):
            if ui.choose(keys, 'REMOVE THIS LAYER?', ['YES', 'NO']) == 0:
                self.layers.remove(layer)
                save_layers(self.layers)
                raise LayerRemoved

        losses = sorted({piece[LOSS] for piece in kept(layer)})
        strength = '%.0f' % losses[0] if len(losses) == 1 else '%.0f TO %.0f' % (losses[0], losses[-1])
        rows = [ui.setting('THIS LAYER', ui.ONOFF, layer['on'], switch)]
        if layer['file'] and not is_built_in(layer):
            rows.append(('PARTS', '%d OF %d USED' % (len(kept(layer)), len(layer['pieces'])), drop_parts))
        rows += [('PLACE', '%g, %g' % tuple(layer['place'][:2]), move),
                 ('STRENGTH OF EACH PART', strength, change_strength)]
        if not is_built_in(layer):
            rows.append(('REMOVE THIS LAYER', '', remove))
        return rows

    def drop_parts(self, layer, picture=None):
        """The page where parts are dropped. Its answer, or a note"""
        if picture is None:
            ui.say('ONE MOMENT')
            try:
                picture = read_game_picture(layer['file'], layer.get('turned', 0))
            except UNREADABLE:
                return 'THE PICTURE IS NOT HERE ANY MORE'
        before = [dict(piece) for piece in layer['pieces']]
        answer = PiecesPage(self.stage, picture, _info_of(layer), layer['pieces'], 'DROP THE EXTRAS').run()
        if answer is None:
            layer['pieces'] = before
        if not kept(layer):
            layer['pieces'] = before
            return 'KEEP AT LEAST ONE PART'
        save_layers(self.layers)
        return answer

    def add(self):
        """A new layer, one page after the other. A note, or None if somebody changed their mind"""
        picked = PicturePage(self.stage).run()
        if not picked:
            return None
        ui.say('LOOKING FOR', 'WORDS AND SHAPES')
        pieces = find_pieces(picked.picture)
        if not pieces:
            return 'NOTHING TO SEE ON THAT PICTURE'
        layer = self.new_layer(picked, pieces)
        if self.drop_parts(layer, picked.picture) is not True:
            return None
        self.layers.append(layer)
        others = together(self.layers, layer)
        if PlacePage(self.stage, layer, others).run():
            StrengthPage(self.stage, layer, others).run()
        save_layers(self.layers)
        return 'ADDED AS A LAYER'

    def new_layer(self, picked, pieces):
        """Another screen of the same game lies in the same place, and words they share are needed only once."""
        info = picked.info or {}
        siblings = [layer for layer in self.layers if info and not is_built_in(layer)
                    and (_info_of(layer) or {}).get('game') == info['game']]
        there = [piece for layer in siblings for piece in kept(layer)]
        for piece in pieces:
            piece[KEEP] = int(not is_among(piece, there))
        if not any(piece[KEEP] for piece in pieces):
            pieces[0][KEEP] = 1
        name = picked.name[:LONGEST_NAME]
        namesakes = sum(1 for layer in self.layers if layer['name'].startswith(name))
        place = siblings[0]['place'] if siblings else info.get('place') or first_place(picked.path, picked.turned)
        return {'name': name + (' %d' % (namesakes + 1) if namesakes else ''), 'file': picked.path,
                'turned': picked.turned, 'on': 1, 'place': [float(value) for value in place], 'pieces': pieces}


def configure(keys):
    """The whole visit. Returns a note for the settings page"""
    page = LayerList(keys)
    saved = None
    try:
        page.run()
    finally:                                            # also when something went wrong: keep what was done so far
        if page.state() != page.first:
            ui.say('SAVING')
            saved = finish(page.layers, page.on)
            burn.make_overlay(ui.ROT)
    if saved is None:
        return None
    return 'SAVED' if saved else 'IT COULD NOT BE SAVED'


def main(_, keys):
    """The old way in, until settings.py is changed: it passes its ui module along."""
    return configure(keys)
