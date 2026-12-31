"""The buttons, as the cabinet's button driver sends them: like the keys of a keyboard."""
import glob
import os
import re
import select
import struct
import subprocess
import time

from paths import INPUT_DEVICES

# Key codes of Linux for what never changes its job. What the colored buttons send is in controls.py.
START, COIN = 2, 6
UP, DOWN, LEFT, RIGHT = 103, 108, 105, 106

# What comes with a key code.
RELEASED, PRESSED, REPEATED = 0, 1, 2

EVENT_FORMAT = 'llHHi'  # struct input_event: seconds, microseconds, type, code, value
EVENT_SIZE = struct.calcsize(EVENT_FORMAT)
EVENTS_AT_ONCE = 64
KEY_EVENT = 1

SCAN_SECONDS = 3
CONSOLE_DELAY = .04

CONSOLE_LETTER = re.compile(r'\x1b[\[O][ABCD]|.')
CONSOLE_CODES = {
    '\x1b[A': UP, '\x1b[B': DOWN, '\x1b[C': RIGHT, '\x1b[D': LEFT,
    'z': 44, 'x': 45, 'a': 30, '1': START, '5': COIN,
}


def _device_name(path):
    try:
        with open('/sys/class/input/%s/device/name' % os.path.basename(path)) as file:
            return file.read().strip()
    except OSError:
        return '?'


def _presses_in_letters(letters):
    presses = []
    for letter in CONSOLE_LETTER.findall(letters):
        code = CONSOLE_CODES.get(letter.replace('O', '['))
        if code:
            presses += [(code, PRESSED), (code, RELEASED)]
    return presses


class Keys:
    """Reads the presses, and keeps working when the driver restarts.

    A screen that owns the console (settings, favorites) gives its number as `tty`: if the driver can't be read, the
    letters that the buttons also type are used instead. `log` gets lines about what is found, for cab-log.txt.
    """

    def __init__(self, tty=None, log=None):
        self._devices = {}  # open file number: path
        self._next_scan = 0
        self._driver_works = False
        self._tty = tty if tty is not None and os.isatty(tty) else None
        self._log = log

    def scan_now(self):
        """Look for devices at the next read already, for example after a long wait."""
        self._next_scan = 0

    # Old name: `keys.scan = 0`, until every caller uses scan_now().
    scan = property(None, lambda self, when: setattr(self, '_next_scan', when))

    def read(self, seconds):
        """Waits up to `seconds` and returns [(key code, PRESSED, REPEATED or RELEASED)]."""
        if time.monotonic() > self._next_scan:  # not the clock: that one jumps when the network sets it
            self._next_scan = time.monotonic() + SCAN_SECONDS
            self._open_new_devices()
        waiting_for = list(self._devices)
        if self._tty is not None:
            waiting_for.append(self._tty)
        ready = select.select(waiting_for, [], [], seconds)[0]
        presses = []
        if self._tty is not None and self._tty in ready:
            ready.remove(self._tty)
            letters = os.read(self._tty, 256).decode('ascii', 'ignore')
            if not self._driver_works:
                if not ready:  # normally both come at once
                    ready = select.select(list(self._devices), [], [], CONSOLE_DELAY)[0]
                if not ready:
                    presses += _presses_in_letters(letters)
        for device in ready:
            presses += self._read_device(device)
        return presses

    def _open_new_devices(self):
        for path in glob.glob(INPUT_DEVICES):
            if path in self._devices.values():
                continue
            try:
                self._devices[os.open(path, os.O_RDONLY | os.O_NONBLOCK)] = path
                self._say('listening to %s (%s)' % (os.path.basename(path), _device_name(path)))
            except OSError as error:
                self._say('can not listen to %s: %s' % (os.path.basename(path), error))
                if isinstance(error, PermissionError):  # then it works at the next scan
                    subprocess.call(['sudo', '-n', 'chmod', 'a+r', path], stderr=subprocess.DEVNULL)

    def _read_device(self, device):
        try:
            data = os.read(device, EVENT_SIZE * EVENTS_AT_ONCE)
        except BlockingIOError:
            return []
        except OSError:
            data = b''
        if not data:  # the driver is gone. Nobody can tell anymore whether 1P Start is still held
            os.close(device)
            del self._devices[device]
            return [(START, RELEASED)]
        whole = data[:len(data) // EVENT_SIZE * EVENT_SIZE]
        presses = [(code, value) for _, _, kind, code, value in struct.iter_unpack(EVENT_FORMAT, whole)
                   if kind == KEY_EVENT]
        self._driver_works = self._driver_works or bool(presses)
        return presses

    def _say(self, text):
        if self._log:
            self._log(text)
