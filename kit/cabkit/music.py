#!/usr/bin/env python3
"""Plays a game's own sound while somebody rests on it in the menu.

The menus write the name of the game's picture into a pipe, an empty line means quiet. This program waits a moment,
fades the sound of the game's clip in, plays it once and fades it out. While there is nothing to play it sleeps, and the
sound output is closed.

Off until it is turned on. cab-music.txt: how loud (0-10), how many seconds to wait.
"""
import ctypes
import os
import select
import sys
import time

import files
import paths

FILE = paths.SHARE + '/cab-music.txt'
PIPE = paths.SHM + '/cab-music'
LOUDEST = 10
# Seconds to wait, as the settings offer them.
WAIT = [.5, 1, 1.5, 2, 3, 5]
USUAL_WAIT = 1

# In seconds. A step is the time between two changes of the volume.
STEP = .04
FADE_IN = .7
FADE_OUT = .16
# In milliseconds, like everything that comes from VLC: out before the clip is.
FADE_BEFORE_END = 900
# The part of the full volume that is used at LOUDEST: about as loud as a game.
SCALE = .9
MOST_ERRORS = 3


def load():
    """how loud, seconds to wait"""
    try:
        loudness, wait = files.read_text(FILE).split()[:2]
        loudness, wait = int(loudness), float(wait)
    except ValueError:
        return 0, USUAL_WAIT
    return max(0, min(LOUDEST, loudness)), wait if wait in WAIT else USUAL_WAIT


def save(loudness, wait):
    try:
        files.write_text(FILE, '%d %g\n' % (loudness, wait))
    except OSError as error:
        print('game music not saved:', error, file=sys.stderr)


def say(name):
    """For the menus: somebody rests on this game, or '' = quiet. Nothing happens if the player isn't running."""
    try:
        pipe = os.open(PIPE, os.O_WRONLY | os.O_NONBLOCK)
    except OSError:
        return
    try:
        os.write(pipe, (name + '\n').encode())
    except OSError:
        # The pipe is full or the player has just stopped: this sound isn't worth waiting for.
        pass
    finally:
        os.close(pipe)


def clip(name):
    """the owner's own sound for this game, or the game's clip"""
    for ending in ('mp3', 'm4a', 'ogg', 'wav'):
        path = '%s/library/music/%s.%s' % (paths.SHARE, name, ending)
        if os.path.exists(path):
            return path
    return '%s/%s.mp4' % (paths.CLIPS, name)


class Player:
    """VLC's library. The menu program uses it too, so it is always there."""

    OPTIONS = [b'--no-video', b'--no-spu', b'--no-osd', b'--no-lua', b'--quiet', b'--file-caching=300']
    # libvlc_state_t: stopped, ended, error
    OVER = (5, 6, 7)
    LONG = 99999

    def __init__(self):
        self._vlc = ctypes.CDLL('libvlc.so.5')
        self._declare()
        options = self.OPTIONS + os.environ.get('CAB_VLC', '').encode().split()
        self._library = self._vlc.libvlc_new(len(options), (ctypes.c_char_p * len(options))(*options))
        self._player = None
        if not self._library:
            raise OSError('VLC does not start')

    def _declare(self):
        """Without this ctypes would cut pointers down to 32 bits."""
        pointer, number, long_number = ctypes.c_void_p, ctypes.c_int, ctypes.c_int64
        functions = {
            'new': (pointer, [number, ctypes.POINTER(ctypes.c_char_p)]),
            'media_new_path': (pointer, [pointer, ctypes.c_char_p]),
            'media_release': (None, [pointer]),
            'media_player_new_from_media': (pointer, [pointer]),
            'media_player_play': (number, [pointer]),
            'media_player_stop': (None, [pointer]),
            'media_player_release': (None, [pointer]),
            'media_player_get_state': (number, [pointer]),
            'media_player_get_time': (long_number, [pointer]),
            'media_player_get_length': (long_number, [pointer]),
            'audio_set_volume': (number, [pointer, number]),
        }
        for name, (result, arguments) in functions.items():
            function = getattr(self._vlc, 'libvlc_' + name)
            function.restype = result
            function.argtypes = arguments

    def set_volume(self, volume):
        """0 to 1. VLC's own scale is a cube."""
        self._vlc.libvlc_audio_set_volume(self._player, int(100 * max(0, volume) ** (1 / 3)))

    def start(self, path):
        media = self._vlc.libvlc_media_new_path(self._library, path.encode())
        self._player = self._vlc.libvlc_media_player_new_from_media(media)
        self._vlc.libvlc_media_release(media)
        self.set_volume(0)
        self._vlc.libvlc_media_player_play(self._player)

    def left(self):
        """milliseconds to the end, None = over"""
        if self._vlc.libvlc_media_player_get_state(self._player) in self.OVER:
            return None
        length = self._vlc.libvlc_media_player_get_length(self._player)
        if length <= 0:
            return self.LONG
        return length - self._vlc.libvlc_media_player_get_time(self._player)

    def stop(self):
        if self._player:
            self._vlc.libvlc_media_player_stop(self._player)
            self._vlc.libvlc_media_player_release(self._player)
            self._player = None


class Jukebox:
    """Listens to the pipe and plays what the menus ask for."""

    def __init__(self):
        self._pipe = self._make_pipe()
        self._unread = b''
        self._player = None
        self._playing = False
        self._errors = 0
        # The game to play next, and when.
        self._wanted = None
        self._due = 0
        # The volume now, where it is going, and what it is when the sound is all there.
        self._volume = self._goal = self._full = 0.

    @staticmethod
    def _make_pipe():
        if os.path.lexists(PIPE):
            os.unlink(PIPE)
        os.mkfifo(PIPE)
        # Open for writing as well, or it would count as closed whenever no menu has it open.
        return os.open(PIPE, os.O_RDWR | os.O_NONBLOCK)

    def _timeout(self):
        if self._playing:
            return STEP
        if self._wanted is None:
            return None
        return max(0, self._due - time.monotonic())

    def _listen(self):
        """Only the last line counts: the one before it is a game that somebody just passed by."""
        self._unread += os.read(self._pipe, 4096)
        *lines, self._unread = self._unread.split(b'\n')
        if not lines:
            return
        name = lines[-1].decode('ascii', 'ignore').strip()
        loudness, wait = load()
        self._full = (loudness / LOUDEST) ** 1.5 * SCALE
        self._goal = 0.
        possible = name and loudness and '/' not in name and os.path.exists(clip(name))
        self._wanted = name if possible else None
        self._due = time.monotonic() + wait

    def _fade(self):
        """one step closer to the volume it should have"""
        left = self._player.left()
        if self._goal > self._volume:
            self._volume = min(self._goal, self._volume + self._full * STEP / FADE_IN)
        else:
            self._volume = max(self._goal, self._volume - max(self._full, .05) * STEP / FADE_OUT)
        if left is not None and left < FADE_BEFORE_END:
            self._goal = 0.
            self._volume = min(self._volume, self._full * left / FADE_BEFORE_END)
        if left is None or self._goal == 0 and self._volume <= 0:
            self._player.stop()
            self._playing = False
        else:
            self._player.set_volume(self._volume)

    def _start(self):
        name, self._wanted = self._wanted, None
        try:
            if self._player is None:
                self._player = Player()
            self._player.start(clip(name))
        except (OSError, AttributeError) as error:  # no VLC here, or another version of it
            self._errors += 1
            print('game music:', error, file=sys.stderr)
            sys.stderr.flush()
            return
        self._playing = True
        self._volume = 0.
        self._goal = self._full

    def run(self):
        while self._errors <= MOST_ERRORS:
            if select.select([self._pipe], [], [], self._timeout())[0]:
                self._listen()
            if self._playing:
                self._fade()
            elif self._wanted is not None and time.monotonic() >= self._due:
                self._start()


def main():
    Jukebox().run()


if __name__ == '__main__':
    main()
