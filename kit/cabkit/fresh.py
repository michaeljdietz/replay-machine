"""Notices an update that was just copied to the network share, so nobody has to start a game or switch the cabinet off.

volume.py asks every few seconds. Only finished, undamaged, newer files count (cab-update.zip, cab-update-0.68.1.zip),
and each copy only once: if it can't be installed, the cabinet must not restart forever.
"""
import glob
import os
import sys
import time
import zipfile

from files import read_text, write_bytes_synced
from paths import KIT, SHARE, SHM

FLAG = SHM + '/cab-update-now'  # tells autostart.sh to restart
SEEN_FILE = SHARE + '/cab-update-seen.txt'

STILL_SECONDS = 5
AGAIN_SECONDS = 30


def _mark(path):
    """What tells this copy from another one of the same name."""
    status = os.stat(path)
    return '%s %d %d' % (os.path.basename(path), status.st_size, status.st_mtime_ns)


def _build_number(version_file):
    return int(version_file.split()[0])


def _is_newer(path):
    """The same test autostart.sh does before it unpacks one, and a higher version than the one that is running."""
    with zipfile.ZipFile(path) as update:
        names = update.namelist()
        with open(KIT + '/version') as file:
            running = _build_number(file.read())
        if _build_number(update.read('cab-update/version')) <= running:
            return False
        return 'cab-update/apply.sh' in names and all(map(_is_allowed, names)) and update.testzip() is None


def _is_allowed(name):
    return name == 'autostart.sh' or name.startswith('cab-update/') and '..' not in name


class Watch:
    """Keeps an eye on the network share.

    A file has to stay the same for `still` seconds before it is opened, and one that is no good is tried again after
    `again` seconds.
    """

    def __init__(self, still=STILL_SECONDS, again=AGAIN_SECONDS):
        self.still = still
        self.again = again
        self._files = {}  # path: (mark, not to be opened before)
        self._reported = set()

    def any(self):
        """Nearly always no, and then nothing else is checked. Takes well under a thousandth of a second."""
        try:
            return any(name.startswith('cab-update') and name.endswith('.zip') for name in os.listdir(SHARE))
        except OSError:
            return False

    def look(self):
        """The path of an update that is ready to be installed, or None."""
        now = time.monotonic()
        self._files = self._list(now)
        if any(now < ready <= now + self.still for _, ready in self._files.values()):
            return None  # several at once: wait until the last one has arrived
        for path, (mark, ready) in list(self._files.items()):
            if now >= ready:
                self._files[path] = (mark, now + self.again)
                if self._is_good(path, mark):
                    return path
        return None

    def _list(self, now):
        files = {}
        for path in glob.glob(SHARE + '/cab-update*.zip'):
            try:
                mark = _mark(path)
            except OSError:
                continue
            known = self._files.get(path)
            files[path] = known if known and known[0] == mark else (mark, now + self.still)
        return files

    def _is_good(self, path, mark):
        try:
            return mark != read_text(SEEN_FILE).strip() and _is_newer(path) and _mark(path) == mark
        except Exception as error:  # still being copied, or not one of ours: a damaged zip fails in many ways
            if mark not in self._reported:
                self._reported.add(mark)
                print('%s is not an update: %r' % (path, error), file=sys.stderr)
            return False


def take(path):
    """Remembers this copy, then asks autostart.sh to restart. No restart if it can't be remembered."""
    write_bytes_synced(SEEN_FILE, (_mark(path) + '\n').encode())
    open(FLAG, 'w').close()
