"""The controls of the phone page: a second keyboard made with uinput.

The menus, the shortcuts and the games all take it, because the cabinet's button driver makes a keyboard too.
"""
import fcntl
import os
import struct
import threading
import time

from web_common import log

DEVICE = os.environ.get('CAB_UINPUT', '/dev/uinput')
IS_TEST = 'CAB_UINPUT' in os.environ  # then the device is an ordinary file

# From linux/uinput.h and linux/input.h
UI_SET_EVBIT, UI_SET_KEYBIT, UI_DEV_CREATE = 0x40045564, 0x40045565, 0x5501
EV_SYN, EV_KEY = 0, 1
BUS_USB = 3
VENDOR, PRODUCT, VERSION = 0x1209, 0xCAB, 1
AXIS_SETTINGS = 4 * 64 * 4  # bytes for the joystick axes, which a keyboard doesn't have
LAST_KEY = 248
EVENT = 'llHHi'  # seconds, microseconds, type, code, value

SHORTEST_TAP = .05  # a press has to last longer than a frame, or a game doesn't see it

LEAVE, ONE, TWO, COIN = 1, 2, 3, 6
PLAYER_1 = {'up': 103, 'down': 108, 'left': 105, 'right': 106, 'b0': 44, 'b1': 45, 'b2': 30,
            'start': ONE, 'start2': TWO, 'coin': COIN, 'leave': LEAVE}
# The other players' own keys, for games where all play at once. cab_sync.py tells the emulator about them.
MORE_PLAYERS = {
    2: {'up': 72, 'down': 80, 'left': 75, 'right': 77, 'b0': 79, 'b1': 81, 'b2': 76,
        'start': 71, 'coin': 73, 'leave': LEAVE},
    3: {'up': 18, 'down': 32, 'left': 31, 'right': 33, 'b0': 19, 'b1': 20, 'b2': 21,
        'start': 4, 'coin': 5, 'leave': LEAVE},
    4: {'up': 23, 'down': 50, 'left': 22, 'right': 51, 'b0': 52, 'b1': 53, 'b2': 39,
        'start': 8, 'coin': 9, 'leave': LEAVE},
}


def key_codes(names, player, at_once, playing, jobs):
    """The keys for the names of held buttons.

    Where players take turns everybody uses the first player's controls, like on the cabinet.
    at_once = the game is for several players at the same time, jobs: see controls.py.
    """
    names = set(names)
    if player > 1 and playing:
        if at_once:
            keys = MORE_PLAYERS[player]
            return {keys[name] for name in names if name in keys}
        if 'start' in names:
            names = names - {'start'} | {'start2'}
    if not playing:
        names -= {'leave', 'coin', 'start2'}
    codes = {PLAYER_1[name] for name in names if name in PLAYER_1}
    if playing and 'start' in names:
        codes = _shortcuts(codes, names, jobs)
    return codes


def _shortcuts(codes, names, jobs):
    """1P Start with a button or the stick: on the cabinet the button driver makes one key of the two."""
    leave = 'b%d' % jobs['exit']
    if leave in names:
        codes = codes - {ONE, PLAYER_1[leave]} | {LEAVE}
    coin = {'U': 'up', 'D': 'down'}.get(jobs['coin'])
    if coin in names:
        codes = codes - {ONE, PLAYER_1[coin]} | {COIN}
    return codes


class Keyboard:
    """The keys that are down are worked out again from everybody's buttons each time.

    So nothing can stay down when somebody goes away.
    """

    def __init__(self, device=DEVICE):
        self.device = None
        self.held = {}  # who: codes
        self._down = {}  # code: since when
        self._lock = threading.RLock()
        try:
            self.device = self._open(device)
        except OSError as error:
            log('no controls:', error)

    @staticmethod
    def _open(path):
        device = os.open(path, os.O_WRONLY | os.O_NONBLOCK)
        if not IS_TEST:
            fcntl.ioctl(device, UI_SET_EVBIT, EV_KEY)
            # All the usual keys, or the system doesn't take it for a keyboard.
            for code in range(1, LAST_KEY + 1):
                fcntl.ioctl(device, UI_SET_KEYBIT, code)
            os.write(device, struct.pack('80sHHHHi', b'Cab phone', BUS_USB, VENDOR, PRODUCT, VERSION, 0)
                     + bytes(AXIS_SETTINGS))
            fcntl.ioctl(device, UI_DEV_CREATE)
        return device

    def hold(self, who, codes):
        """From now on `who` holds exactly these keys."""
        with self._lock:
            if codes:
                self.held[who] = set(codes)
            else:
                self.held.pop(who, None)
            self.update()

    def update(self):
        now = time.monotonic()
        wanted = set().union(*self.held.values())
        events = []
        for code in list(self._down):
            if code in wanted:
                continue
            lasted = now - self._down[code]
            if lasted < SHORTEST_TAP:
                threading.Timer(SHORTEST_TAP + .005 - lasted, self._update_later).start()
                continue
            del self._down[code]
            events.append((code, 0))
        for code in wanted:
            if code not in self._down:
                self._down[code] = now
                events.append((code, 1))
        if events and self.device is not None:
            self._send(events)

    def release_all(self):
        """For the very end: without the lock, because a signal can come while it is taken."""
        self.held.clear()
        self.update()

    def _update_later(self):
        with self._lock:
            self.update()

    def _send(self, events):
        data = b''.join(struct.pack(EVENT, 0, 0, EV_KEY, code, value) for code, value in events)
        try:
            os.write(self.device, data + struct.pack(EVENT, 0, 0, EV_SYN, 0, 0))
        except OSError as error:
            log('controls:', error)
