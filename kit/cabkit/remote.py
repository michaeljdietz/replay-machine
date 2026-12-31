"""Could somebody watch and play from another screen without the games suffering?

This measures it on the cabinet itself: up to three games, each once plain and once while the emulator also sends its
picture and sound (to nobody but this program). The result goes to cab-remote-test.txt in the network share.
"""
import contextlib
import os
import re
import shlex
import socket
import subprocess
import sys
import threading
import time

import simple
from files import read_json, read_text
from paths import ARCADE_CONFIGS, KIT, SHARE

RESULT_FILE = SHARE + '/cab-remote-test.txt'
STREAM_CONFIG = '/tmp/cab-stream.cfg'
GAME_CONFIG = '/tmp/cab-stream.cfg2'
EMULATOR_LOG = '/tmp/cab-remote.log'

FRAMES = int(os.environ.get('CAB_FRAMES', 2400))
FRAMES_PER_SECOND = 60
PORT = 56400
RECEIVE_BUFFER = 1 << 21
TICKS_PER_SECOND = os.sysconf('SC_CLK_TCK')

NOT_LATE = .7  # seconds
# Bits of `vcgencmd get_throttled`: weak power, processor clock capped, slowed down, too warm. The low four bits are for
# right now, the high four for any time since the start.
SLOWED_DOWN = 0xF000F

STREAM_SETTINGS = '''\
vcodec = mpeg1video
acodec = mp2
format = mpegts
pix_fmt = yuv420p
threads = 1
sample_rate = 44100
video_b = 1500000
audio_b = 96000
video_bf = 0
video_g = 60
video_strict = -2
'''
GAME_SETTINGS = '''\
config_save_on_exit = "false"
video_gpu_record = "false"
video_font_enable = "false"
history_list_enable = "false"
'''


def _output(*command):
    try:
        done = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return ''
    return done.stdout.decode('utf-8', 'ignore').strip()


def _first_number(text):
    found = re.search(r'-?\d+(\.\d+)?', text)
    return float(found[0]) if found else 0.


# ---- the processor

def _temperature():
    return _first_number(_output('vcgencmd', 'measure_temp'))


def _megahertz():
    return _first_number(_output('vcgencmd', 'measure_clock', 'arm').split('=')[-1]) / 1e6


def _throttled():
    try:
        return int(_output('vcgencmd', 'get_throttled').split('=')[-1], 16)
    except ValueError:
        return 0


def _thread_ticks(process_id):
    """{thread number: processor time it has used}"""
    ticks = {}
    folder = '/proc/%d/task' % process_id
    for thread in os.listdir(folder):
        try:
            with open('%s/%s/stat' % (folder, thread)) as file:
                fields = file.read().rsplit(')', 1)[1].split()  # the name before the bracket can hold spaces
            ticks[thread] = int(fields[11]) + int(fields[12])
        except (OSError, IndexError):
            pass  # the thread has just ended
    return ticks


# ---- one game

def _emulator_command(rom):
    """What the menu would start for this game."""
    rom = os.path.realpath(rom)
    game = re.sub(r'[^\w-]', '', os.path.basename(rom)[:-4])
    commands = {}
    with open(ARCADE_CONFIGS + '/emulators.cfg') as file:
        for line in file:
            entry = re.match(r'\s*([\w.+-]+)\s*=\s*"(.*)"', line)
            if entry:
                commands[entry[1]] = entry[2]
    own = re.search(r'(?m)^arcade_%s\s*=\s*"([^"]+)"' % re.escape(game), read_text(SHARE + '/emulators.cfg'))
    command = own and commands.get(own[1]) or commands[commands['default']]
    return [rom if word == '%ROM%' else word for word in shlex.split(command)]


class _Receiver:
    """Takes what the emulator sends, and counts it."""

    def __init__(self):
        self.bytes = 0
        self._stop = threading.Event()
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, RECEIVE_BUFFER)
        self._socket.bind(('127.0.0.1', PORT))
        self._socket.settimeout(.2)
        self._thread = threading.Thread(target=self._receive, daemon=True)
        self._thread.start()

    def _receive(self):
        while not self._stop.is_set():
            with contextlib.suppress(OSError):  # nothing came for a moment
                self.bytes += len(self._socket.recv(65536))

    def close(self):
        self._stop.set()
        self._thread.join()
        self._socket.close()


class _Load:
    """How much of the processor each thread of the emulator needs."""

    def __init__(self):
        self.first = self.last = None
        self.first_time = self.last_time = 0
        self.clocks = []

    def measure(self, process_id):
        now = time.time()
        try:
            ticks = _thread_ticks(process_id)
        except OSError:
            return  # the emulator has just ended
        if not ticks:
            return
        if self.first is None:
            self.first, self.first_time = ticks, now
        self.last, self.last_time = dict(self.last or {}, **ticks), now
        self.clocks.append(_megahertz())

    def result(self, process_id):
        """Percent of one core: the game's own thread, all others together, and the busiest of those"""
        clock = sum(self.clocks) / len(self.clocks) if self.clocks else 0
        result = dict(clock=clock, main=0, rest=0, top=0)
        seconds = self.last_time - self.first_time
        if self.first and seconds > 1:
            percent = {thread: (ticks - self.first.get(thread, 0)) / TICKS_PER_SECOND / seconds * 100
                       for thread, ticks in self.last.items()}
            result['main'] = percent.pop(str(process_id), 0)
            result['rest'] = sum(percent.values())
            result['top'] = max(percent.values(), default=0)
        return result


def _write(path, text):
    with open(path, 'w') as file:
        file.write(text)


def _read_log():
    with open(EMULATOR_LOG, errors='ignore') as file:
        return file.read()


def _play(rom, sending, stop):
    """One round: a fixed number of frames as fast as the game normally runs. None = stopped by a button."""
    _write(STREAM_CONFIG, STREAM_SETTINGS)
    _write(GAME_CONFIG, GAME_SETTINGS)
    command = _emulator_command(rom) + ['--appendconfig', GAME_CONFIG, '--verbose', '--max-frames=%d' % FRAMES]
    if sending:
        command += ['--record', 'udp://127.0.0.1:%d?pkt_size=1316' % PORT, '--recordconfig', STREAM_CONFIG]
    load = _Load()
    receiver = _Receiver()
    began = time.time()
    try:
        with open(EMULATOR_LOG, 'w') as log:
            emulator = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
        normal_seconds = FRAMES / FRAMES_PER_SECOND
        warm_up = min(12, normal_seconds * .3)  # loading, and the game's own start-up test
        while emulator.poll() is None and time.time() - began < normal_seconds * 2 + 40:
            if stop():
                emulator.terminate()
                emulator.wait()
                return None
            if time.time() - began > warm_up:
                load.measure(emulator.pid)
        too_slow = emulator.poll() is None
        if too_slow:
            emulator.terminate()
        emulator.wait()
    finally:
        receiver.close()
    seconds = time.time() - began
    screen = re.search(r'Average monitor Hz: [^\n]*', _read_log())
    return dict(
        load.result(emulator.pid),
        seconds=seconds,
        finished=emulator.returncode == 0 and not too_slow,
        megabits=receiver.bytes * 8 / 1e6 / max(1, seconds),
        screen=screen[0] if screen else '',
    )


# ---- the whole test

def _pick_games(here):
    """Easy, medium and hard work for the Pi: from each row of remote.json the first game that is on the card."""
    rows = read_json(KIT + '/remote.json', [])
    picked = [next((game for game in row if game in here), None) for row in rows]
    picked = [game for game in picked if game]
    if picked:
        return picked
    games = sorted(here)
    return [games[i * (len(games) - 1) // 2] for i in range(3)] if len(games) > 2 else games


def _describe_round(name, sending, result):
    text = '%s, %s: %.1f s for %d frames%s' % (
        name, 'sending' if sending else 'plain', result['seconds'], FRAMES,
        '' if result['finished'] else ' (DID NOT FINISH)')
    text += ', game thread %.0f%% of a core, other threads %.0f%% together, busiest %.0f%%' % (
        result['main'], result['rest'], result['top'])
    text += ', %.0f MHz, %.1f C' % (result['clock'], _temperature())
    if sending:
        text += ', %.1f Mbit/s' % result['megabits']
    return [text] + (['    ' + result['screen']] if result['screen'] else [])


def _describe_game(name, plain, sending):
    """Three lines for the screen."""
    late = sending['seconds'] - plain['seconds']
    if plain['finished'] and sending['finished']:
        load = 'teal:GAME %.0f%% TO %.0f%%, SENDING +%.0f%%' % (
            plain['main'], sending['main'], max(0, sending['rest'] - plain['rest']))
    else:
        load = 'red:DID NOT FINISH'
    color = 'teal' if late < NOT_LATE else 'red'
    return [name.upper()[:26], load, '%s:%.1f SECONDS LATE' % (color, max(0, late))]


def _measure_wifi():
    """(words for the file, milliseconds to the router and back or None)"""
    network = _output('iwgetid', '-r')
    route = _output('ip', 'route', 'show', 'default').split()
    router = route[2] if len(route) > 2 else ''
    ping = _output('ping', '-c', '40', '-i', '0.2', '-q', router) if router else ''
    times = re.search(r'= ([\d.]+)/([\d.]+)/([\d.]+)', ping)  # shortest, average, longest
    signal = re.search(r'Signal level=(\S+)', _output('iwconfig', 'wlan0'))
    words = 'Wi-Fi%s: signal %s dBm, to the router and back %s ms (average), %s ms (slowest)' % (
        ' ' + network if network else '', signal[1] if signal else '?',
        times[2] if times else '?', times[3] if times else '?')
    return words, times and times[2]


def test(tell, stop):
    """tell(lines) shows something on the screen, stop() = a button was pushed. Lines for the screen, or None."""
    here = simple.games()
    games = _pick_games(here)
    if not games:
        return ['NO GAMES TO TRY']
    version = read_text(KIT + '/version').split()[0]
    report = ['Remote play test, %s, version %s' % (time.strftime('%Y-%m-%d %H:%M'), version), '']
    screen = ['DONE']
    first_temperature = _temperature()
    for i, game in enumerate(games):
        name, rom = here[game]
        results = []
        for sending in (False, True):
            tell(['REMOTE TEST', '%d OF %d' % (2 * i + sending + 1, 2 * len(games)), 'teal:' + name.upper()[:28]])
            time.sleep(1)
            result = _play(rom, sending, stop)
            if result is None:
                return None
            results.append(result)
            report += _describe_round(name, sending, result)
        screen += _describe_game(name, *results)
    throttled = _throttled()
    slowed = throttled & SLOWED_DOWN
    wifi, milliseconds = _measure_wifi()
    report += [
        '',
        'Processor heat: %.1f C before, %.1f C after. Slowed down for heat or weak power: %s (%x)' % (
            first_temperature, _temperature(), 'YES' if slowed else 'no', throttled),
        wifi,
    ]
    try:
        _write(RESULT_FILE, '\n'.join(report) + '\n')
    except OSError as error:
        print('remote test not saved:', error, file=sys.stderr)
    screen.append('%.0f C' % _temperature() + (', WI-FI %s MS' % milliseconds if milliseconds else '')
                  + (', SLOWED BY HEAT' if slowed else ''))
    return screen
