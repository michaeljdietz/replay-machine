"""Settings > Display: how bright it is, and the fix for burnt in pictures"""
import sys
import traceback

import burn
import burnin
import ui

DARKEST, BRIGHTEST, STEP = 40, 100, 5
LIGHT_FIELDS = (((200, 200, 205), 'CLOUD'), ((146, 144, 255), 'SKY'), ((255, 214, 90), 'SUN'))


def set_brightness(percent):
    burn.set_brightness(percent)
    burn.make_overlay(ui.ROT)                   # the picture that lies over the games has the brightness in it


class BrightnessPage(ui.Screen):
    """Ten steps of gray and white words on light colors, as bright as the games will be."""
    repeats = (ui.LEFT, ui.RIGHT)

    def __init__(self, keys):
        super().__init__(keys)
        self.percent = burn.brightness()

    def dim(self, color):
        return tuple(round(part * self.percent / 100) for part in color)

    def draw(self):
        white = self.dim((255, 255, 255))
        picture = [self.dim(ui.BACKGROUND)] * (ui.WIDTH * ui.HEIGHT)
        ui.text(picture, 'BRIGHTNESS %d%%' % self.percent, None, 24, 2, white)
        ui.text(picture, 'GO DARKER UNTIL YOU CAN READ', None, 50, 1, white)
        ui.text(picture, 'ALL THREE WORDS AND SEE 10 STEPS', None, 60, 1, white)
        for step in range(10):
            x = 10 + step * 22
            ui.fill(picture, x, 80, x + 22, 128, self.dim((25 * (step + 1) + 5,) * 3))
        for number, (color, word) in enumerate(LIGHT_FIELDS):
            y = 140 + number * 40
            ui.fill(picture, 10, y, 230, y + 34, self.dim(color))
            ui.text(picture, word, None, y + 9, 2, white)
        ui.hint(picture, [('L', 'DARKER'), ('R', 'BRIGHTER'), ('play', 'DONE')], white, bottom=290)
        ui.draw(picture, raw=True)

    def handle(self, key):
        if key in (ui.LEFT, ui.RIGHT):
            step = STEP if key == ui.RIGHT else -STEP
            self.percent = max(DARKEST, min(BRIGHTEST, self.percent + step))
        elif key in (ui.RED, ui.YELLOW, ui.START):
            ui.say('SAVING')
            set_brightness(self.percent)
            self.close()

    def timed_out(self):
        set_brightness(self.percent)


def brightness_slider():
    now = burn.brightness()
    steps = list(range(DARKEST, BRIGHTEST + 1, STEP))
    return ui.Slider('BRIGHTNESS', steps, now - now % STEP, lambda value: '%d%%' % value, set_brightness)


def burn_in(keys):
    try:
        news = burnin.main(ui, keys)
    except Exception:                   # it may never close the settings: people would see a half-made pattern
        print('burn-in settings:', file=sys.stderr)
        traceback.print_exc()
        news = 'THAT WENT WRONG. THE OLD FIX IS STILL ON'
    ui.forget_presses(keys)
    return news


def rows():
    return [
        ui.Row('BRIGHTNESS', '%d%%' % burn.brightness(),
               ui.DifferentOnPhone(lambda keys: BrightnessPage(keys).run(), brightness_slider())),
        ui.Row('SCREEN BURN', 'CONFIGURE', burn_in),
    ]
