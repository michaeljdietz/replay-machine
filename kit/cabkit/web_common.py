"""What all parts of the phone page need: the log, and what the owner allows phones to do."""
import files
from paths import SHARE

SWITCH = SHARE + '/cab-phone.txt'
RIGHTS = SHARE + '/cab-remote.txt'
BUTTON_PLACES = SHARE + '/cab-layout.txt'

NOTHING, WATCH, PLAY = 0, 1, 2  # what a phone may do with the cabinet's picture and controls


def log(*words):
    print('Phone page:', *words, flush=True)


def is_on():
    """Is there a phone page at all? autostart.sh reads the same file."""
    return files.read_text(SWITCH, '1').strip() != '0'


def switch(on):
    files.write_numbers(SWITCH, bool(on))


def rights():
    word = files.read_text(RIGHTS).strip()
    return int(word) if word in ('0', '1', '2') else PLAY


def set_rights(value):
    files.write_numbers(RIGHTS, value)


def _are_places(places):
    # type() and not isinstance(): True is not a number here
    return isinstance(places, list) and len(places) == 3 and all(
        isinstance(place, list) and len(place) == 3 and all(
            type(part) in (int, float) and .05 <= part <= .95 for part in place)
        for place in places)


def button_places():
    """Where the three buttons are on this cabinet: [[across, down, size]], as parts of the space they have.

    None = nobody has said it yet.
    """
    places = files.read_json(BUTTON_PLACES)
    return places if _are_places(places) else None


def set_button_places(places):
    """Places that can't be right are not saved."""
    if _are_places(places):
        files.write_json(BUTTON_PLACES, places)
