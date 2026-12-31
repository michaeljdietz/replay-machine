#!/usr/bin/env python3
"""Automatic updates.

The branch `cab` of the project's repository holds one file per version, cab-update-0.68.1.zip, with only what changed
since the version before, and now and then a whole one, cab-update-0.68.0-full.zip.

online.py get [now] = looks there, fetches every one this cabinet doesn't have yet and puts them in the network share
                      together. fresh.py and autostart.sh do the rest, as with copied ones: all of them in order, every
                      file checked, one restart.
online.py key       = makes the key for a private repository, if automatic updates are on

Never during a game: volume.py starts this only while nobody is there and stops it at once when somebody comes (Auto).
What was fetched already is kept, and the next try goes on from there.

A public repository (https address) needs nothing more. For a private one (git@ address) the cabinet makes a key of its
own and the owner allows it to read, once.

online.txt: line 1 = address and branch, line 2 = the schedule a new cabinet starts with.
"""
import contextlib
import fcntl
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time

from files import read_json, read_text, write_bytes_synced, write_numbers, write_text
from paths import HOME, KIT, SHARE, SHM

SOURCE_FILE = KIT + '/online.txt'
KNOWN_HOSTS = KIT + '/online.keys'
SCHEDULE_FILE = SHARE + '/cab-online.txt'
KEY_NOTE = SHARE + '/cab-key.txt'
KEY = HOME + '/.ssh/cab-online'
WORK = HOME + '/cab-online'
REPOSITORY = WORK + '/git'
FETCHED = WORK + '/files'
STATE_FILE = WORK + '/state.json'
STATUS_FILE = SHM + '/cab-online'

OFF, WHEN_IDLE, AT_SET_TIME = 0, 1, 2
MODES = [(OFF, 'OFF'), (WHEN_IDLE, 'WHEN IDLE'), (AT_SET_TIME, 'AT A SET TIME')]
IDLE_MINUTES = [5, 10, 15, 30, 60]
FIRST_SCHEDULE = [OFF, 15, 3, 5]
SHORTEST_IDLE = 300  # seconds

NEXT_LOOK, NEXT_TRY = 3 * 3600, 1800  # seconds: after it worked, and after it didn't (no network, not allowed yet)
KEEP_FREE = 5e8  # bytes on the card that are never used
LOOK_SECONDS, GIT_SECONDS, DOWNLOAD_SECONDS = 60, 600, 3600

UPDATE_NAME = re.compile(r'cab-update-(\d+\.\d+\.\d+)(-full)?\.zip$')
WHOLE = '-full.zip'

FAILED = 'THE DOWNLOAD DID NOT WORK'
GIT_PROBLEMS = (
    ('NOT ALLOWED YET: SEE CAB-KEY.TXT', 'Permission denied|Repository not found'),
    ('NOT PUBLIC YET', 'could not read Username|Authentication failed'),
    ('NOT THE REAL GITHUB: STOPPED', 'Host key verification|certificate'),
    ('NO ANSWER FROM GITHUB', 'resolve host|timed out|[Cc]onnection|unreachable|early EOF|hung up'),
)

KEY_HELP = '''\
%s

This line lets the cab read its updates. Copy it, open
https://github.com/%s/settings/keys/new
paste it under Key, any title, leave "Allow write access" off, Add key.
'''


class UpdateError(Exception):
    """No update this time, for a reason people can read."""


def _source():
    """The two lines of online.txt."""
    lines = read_text(SOURCE_FILE).split('\n') + ['']
    return lines[0], lines[1]


# ---- when

def _schedule_in(text):
    """[mode, minutes without a touch, from this hour, until that hour], or None if these aren't good ones"""
    try:
        numbers = [int(word) for word in text.split()[:4]]
    except ValueError:
        return None
    if len(numbers) != 4:
        return None
    mode, idle, first, last = numbers
    good = mode in (OFF, WHEN_IDLE, AT_SET_TIME) and idle in IDLE_MINUTES and 0 <= first < 24 and 0 <= last < 24
    return numbers if good else None


def load():
    """The schedule: the owner's, or the one the cabinet came with. See _schedule_in."""
    return _schedule_in(read_text(SCHEDULE_FILE)) or _schedule_in(_source()[1]) or list(FIRST_SCHEDULE)


def save(schedule):
    write_numbers(SCHEDULE_FILE, *schedule)


def hour_name(hour):
    return '%d %s' % (hour % 12 or 12, 'AM' if hour < 12 else 'PM')


def clock_is_right():
    """The cabinet has no clock of its own: the time is only right once the network has set it."""
    command = ['timedatectl', 'show', '-p', 'NTPSynchronized', '--value']
    try:
        done = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return False
    return done.stdout.strip() == b'yes'


def _is_due(idle):
    """May it look now, after so many seconds without a touch?

    At a set time it also waits until nobody has been there for five minutes. The same hour twice = all day.
    """
    mode, minutes, first, last = load()
    if mode == WHEN_IDLE:
        return idle >= minutes * 60
    if mode != AT_SET_TIME or idle < SHORTEST_IDLE or not clock_is_right():
        return False
    hour = time.localtime().tm_hour
    if first < last:
        return first <= hour < last
    return first == last or hour >= first or hour < last  # over midnight


# ---- what happened

def _set_status(text):
    with contextlib.suppress(OSError):  # only the settings screen shows it
        write_text(STATUS_FILE, text)


def status():
    """What it is doing, or the last result, in words for the settings screen."""
    return read_text(STATUS_FILE)


def load_state():
    """What happened the last time, also after a restart.

    when, words   the time and the result
    same          [commit, version here] that had nothing new
    tried         [commit, version here] that was handed over, so that an update that can't be installed doesn't restart
                  the cabinet forever; name = its newest version, whole = started with a whole one
    """
    return read_json(STATE_FILE, {})


def _update_state(**changes):
    write_bytes_synced(STATE_FILE, json.dumps(dict(load_state(), **changes)).encode())


# ---- git

def make_key():
    """The cabinet's own key. The private half never leaves it, the other half is written to the share for the owner."""
    address = _source()[0]
    if address.startswith('https:'):
        return  # a public repository needs no key
    if not os.path.exists(KEY):
        os.makedirs(os.path.dirname(KEY), 0o700, exist_ok=True)
        subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-C', 'arcade-cab', '-f', KEY],
                       check=True, stdin=subprocess.DEVNULL)
    with open(KEY + '.pub') as file:
        public_half = file.read().strip()
    if public_half not in read_text(KEY_NOTE):
        project = re.match(r'git@github\.com:(.+?)(\.git)? ', address + ' ')
        write_text(KEY_NOTE, KEY_HELP % (public_half, project.group(1) if project else ''))


def _git(*command, seconds=GIT_SECONDS):
    """What git prints, as bytes. Raises UpdateError if it fails."""
    ssh = ('ssh -i %s -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=20 -o ServerAliveInterval=20'
           ' -o StrictHostKeyChecking=yes -o UserKnownHostsFile=%s' % (KEY, KNOWN_HOSTS))
    environment = dict(os.environ, GIT_SSH_COMMAND=os.environ.get('CAB_SSH', ssh), GIT_TERMINAL_PROMPT='0',
                       HOME=HOME, LC_ALL='C')
    git = ['git', '-c', 'protocol.version=2', '-c', 'gc.auto=0', '--git-dir', REPOSITORY]
    try:
        done = subprocess.run(git + list(command), env=environment, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=seconds)
    except subprocess.TimeoutExpired:
        raise UpdateError('THE NETWORK IS TOO SLOW') from None
    if done.returncode:
        errors = done.stderr.decode('utf-8', 'replace').strip()
        print('online: git', command[0], errors[-300:])
        raise UpdateError(next((words for words, sign in GIT_PROBLEMS if re.search(sign, errors)), FAILED))
    return done.stdout


def _open_repository(address):
    """An empty one, that gets only what is asked for."""
    shutil.rmtree(REPOSITORY, ignore_errors=True)
    subprocess.run(['git', 'init', '-q', '--bare', REPOSITORY], check=True)
    _git('config', 'core.repositoryformatversion', '1')
    _git('config', 'extensions.partialClone', 'origin')
    _git('config', 'remote.origin.url', address)


def _files_in(commit):
    """{file name: its fingerprint}. Fetches the names only, no contents."""
    _git('fetch', '-q', '--no-tags', '--depth', '1', '--filter=blob:none', 'origin', commit)
    files = {}
    for line in _git('ls-tree', '-z', commit).decode().split('\0'):
        if line:
            details, name = line.split('\t', 1)
            files[name] = details.split()[2]
    return files


def _fetch(fingerprint):
    path = FETCHED + '/' + fingerprint
    _git('fetch', '-q', '--no-tags', '--depth', '1', 'origin', fingerprint, seconds=DOWNLOAD_SECONDS)
    write_bytes_synced(path, _git('cat-file', 'blob', fingerprint))


# ---- versions

def _numbers(version):
    return tuple(int(number) for number in version.split('.'))


def _version_here():
    """The version of this cabinet, as 0.68.0"""
    with open(KIT + '/version') as file:
        words = file.read().split()
    return words[2] if len(words) > 2 else '0.0.%s' % words[0]


def _version_of(name):
    return UPDATE_NAME.match(name).group(1)


def _missing(names, version, whole=False):
    """The files to fetch, oldest first. names = what the repository has.

    Small ones only fit on the version before them. A cabinet older than the first whole one, or one where the small
    ones didn't go in (whole), starts with the newest whole one.
    """
    here = _numbers(version)
    updates = sorted((_numbers(_version_of(name)), name) for name in names if UPDATE_NAME.match(name))
    whole_ones = [update for update in updates if update[1].endswith(WHOLE)]
    small_ones = [update for update in updates if not update[1].endswith(WHOLE)]
    if not updates or updates[-1][0] <= here:
        return []
    first = []
    if whole_ones and (whole or here < whole_ones[0][0]):
        here, name = whole_ones[-1]
        first = [name]
    return first + [name for number, name in small_ones if number > here]


# ---- the update

def _hand_over(names, files):
    """Puts them in the share, where fresh.py sees them. A half copied one never has the right name."""
    part = SHARE + '/online.part'
    for name in names:
        shutil.copyfile(FETCHED + '/' + files[name], part)
        os.replace(part, SHARE + '/' + name)


def _get(forced):
    """The words for the settings screen. Raises UpdateError with the reason if it can't."""
    source = _source()[0].split()
    if len(source) < 2:
        raise UpdateError('NO ADDRESS FOR UPDATES')
    address, branch = source[:2]
    _set_status('LOOKING')
    os.makedirs(FETCHED, exist_ok=True)
    make_key()
    version = _version_here()
    found = _git('ls-remote', address, 'refs/heads/' + branch, seconds=LOOK_SECONDS).decode().split()
    if not found:
        raise UpdateError('NOTHING THERE YET')
    commit = found[0]
    state = load_state()
    if state.get('same') == [commit, version]:
        return 'UP TO DATE'
    failed_before = state.get('tried') == [commit, version]  # handed over, and still on the old version
    if failed_before and state.get('whole') and not forced:
        return 'VERSION %s DID NOT GO IN' % state.get('name', '?')

    _open_repository(address)
    files = _files_in(commit)
    names = _missing(files, version, whole=failed_before)
    if not names:
        _update_state(same=[commit, version])
        return 'UP TO DATE'
    for i, name in enumerate(names, 1):
        if os.path.exists(FETCHED + '/' + files[name]):
            continue
        _set_status('GETTING %s  (%d OF %d)' % (_version_of(name), i, len(names)))
        if shutil.disk_usage(HOME).free < KEEP_FREE:
            raise UpdateError('THE CARD IS TOO FULL')
        _fetch(files[name])  # git checks that what arrives fits the fingerprint
    newest = _version_of(names[-1])
    _update_state(tried=[commit, version], whole=failed_before or names[0].endswith(WHOLE), name=newest)
    _hand_over(names, files)
    shutil.rmtree(FETCHED, ignore_errors=True)
    shutil.rmtree(REPOSITORY, ignore_errors=True)
    print('online: fetched', ', '.join(names))
    return 'VERSION %s IS HERE' % newest


def _update(forced):
    """Looks for updates and says what came of it. The exit code: 0 = it worked"""
    os.makedirs(WORK, exist_ok=True)
    with open(WORK + '/lock', 'w') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return 0  # one at a time
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(3))
        code = 0
        try:
            words = _get(forced)
        except UpdateError as reason:
            words, code = str(reason), 1
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
            words, code = FAILED, 1
            print('online:', repr(error))
        if load_state().get('words') != words:
            print('online:', words)
        _update_state(when=time.time(), words=words)
        _set_status(words)
        return code


class Auto:
    """Automatic updates for volume.py, which calls tick() about once a second."""

    def __init__(self):
        self._process = None
        self._next_look = 0

    def running(self):
        return self._process is not None and self._process.poll() is None

    def tick(self, idle, busy):
        """idle = seconds since the last touch, busy() = a game is running or the settings are open"""
        now = time.monotonic()
        if self._process:
            code = self._process.poll()
            if code is not None:
                self._process = None
                self._next_look = now + (NEXT_LOOK if code == 0 else NEXT_TRY)
            elif idle < 3 or busy():
                self._stop()
                self._next_look = 0
        elif now > self._next_look and idle >= SHORTEST_IDLE and _is_due(idle) and not busy():
            self._process = subprocess.Popen(['nice', '-n', '15', 'python3', KIT + '/online.py', 'get'],
                                             stdin=subprocess.DEVNULL, start_new_session=True)

    def _stop(self):
        """Stops it together with git, which it has started."""
        if self.running():
            for how in (signal.SIGTERM, signal.SIGKILL):
                try:
                    os.killpg(self._process.pid, how)
                    self._process.wait(2)
                    break
                except ProcessLookupError:
                    break
                except subprocess.TimeoutExpired:
                    pass  # then the hard way
        self._process = None


# Old names, until every caller is changed.
IDLE = IDLE_MINUTES
clock = clock_is_right
hour = hour_name
makekey = make_key
said = status
state = load_state


def main():
    what = sys.argv[1:2]
    if what == ['get']:
        sys.exit(_update('now' in sys.argv))
    if what == ['key'] and load()[0] != OFF:
        make_key()  # so that it is in the share right away


if __name__ == '__main__':
    main()
