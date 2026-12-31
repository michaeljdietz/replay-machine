#!/usr/bin/env python3
"""Fetches short clips of the games on this cabinet for attract mode, a piece at a time in the background.

They come from archive.org/details/mame-arcade-snaps, the most popular games first. clips.txt has a line for each:
picture name, name there, size, md5. A clip only counts when its md5 is right.
"""
import hashlib
import http.client
import os
import shutil
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request

import simple
from paths import CLIPS, KIT

URL = os.environ.get('CAB_CLIPURL', 'https://archive.org/download/mame-arcade-snaps/%s.mp4')
KEEP_FREE = 2e9  # bytes on the card that are never used
TRIES = 3
TIMEOUT = 30
PAUSE = float(os.environ.get('CAB_PAUSE', 1))  # seconds between two clips
SHORTEST_WAIT, LONGEST_WAIT = 5, 900
PARTIAL_CONTENT = 206


def _listed():
    """[[picture name, name there, size, md5]]"""
    try:
        with open(KIT + '/clips.txt') as file:
            return [line.split() for line in file if line.strip()]
    except OSError:
        return []  # no list of clips here


def path(picture):
    return CLIPS + '/' + picture + '.mp4'


def _wanted():
    """The clips of games that are on the card."""
    here = simple.games()
    return [clip for clip in _listed() if clip[0] in here]


def _is_here(clip):
    return os.path.exists(path(clip[0]))


def status():
    """(how many are here, how many there are for the games on the card)"""
    clips = _wanted()
    return sum(map(_is_here, clips)), len(clips)


def _somebody_plays():
    return subprocess.call(['pgrep', '-f', 'runcommand.sh|attract.py'], stdout=subprocess.DEVNULL) == 0


def _open(request):
    try:
        return urllib.request.urlopen(request, timeout=TIMEOUT)
    except urllib.error.URLError as error:
        if not isinstance(getattr(error, 'reason', None), ssl.SSLError):
            raise
        # An old cabinet may not know today's certificates. The md5 still has to match.
        return urllib.request.urlopen(request, timeout=TIMEOUT, context=ssl._create_unverified_context())


def _download(name, part, have):
    """The rest of a file of which the first `have` bytes are here already."""
    headers = {'User-Agent': 'arcade cabinet, personal use'}
    if have:
        headers['Range'] = 'bytes=%d-' % have
    reply = _open(urllib.request.Request(URL % name, headers=headers))
    with reply, open(part, 'ab' if have and reply.status == PARTIAL_CONTENT else 'wb') as file:
        shutil.copyfileobj(reply, file, 1 << 16)


def _md5(filename):
    digest = hashlib.md5()
    with open(filename, 'rb') as file:
        for block in iter(lambda: file.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def fetch(picture, name, size, md5):
    """One clip, going on where it stopped the last time. False = it came, but it is damaged."""
    size = int(size)
    part = path(picture) + '.part'
    have = os.path.getsize(part) if os.path.exists(part) else 0
    if have > size:
        os.remove(part)
        have = 0
    if have < size:
        _download(name, part, have)
    if os.path.getsize(part) < size:
        raise OSError('cut off, goes on from here')
    if _md5(part) != md5:
        os.remove(part)
        return False
    os.replace(part, path(picture))
    return True


def main():
    os.makedirs(CLIPS, exist_ok=True)
    failed = {}  # picture name: how many times
    wait = SHORTEST_WAIT
    while True:
        missing = [clip for clip in _wanted() if not _is_here(clip) and failed.get(clip[0], 0) < TRIES]
        if not missing:
            print('clips: %d of %d here' % status())
            return
        clip = missing[0]
        picture, name, size, _ = clip
        if shutil.disk_usage(CLIPS).free < KEEP_FREE + int(size):
            print('clips: stopped, the card is getting full. %d of %d here' % status())
            return
        while _somebody_plays():
            time.sleep(20)
        try:
            if fetch(*clip):
                wait = SHORTEST_WAIT
            else:
                failed[picture] = failed.get(picture, 0) + 1
        except urllib.error.HTTPError as error:
            failed[picture] = failed.get(picture, 0) + 1
            print('clips:', name, error)
        except (OSError, http.client.HTTPException) as error:  # no network right now
            print('clips: waiting,', repr(error)[:120])
            time.sleep(wait)
            wait = min(wait * 2, LONGEST_WAIT)
        sys.stdout.flush()
        time.sleep(PAUSE)


if __name__ == '__main__':
    main()
