"""The text console under our screens.

The buttons also type letters, which must not show up between the pictures.
"""
import termios
import tty

STDIN = 0
LOCAL_FLAGS = 3


class Console:
    """Keeps the letters off the screen and puts everything back later. Does nothing without a real console."""

    def __init__(self):
        self._usual = None

    def quiet(self):
        try:
            if self._usual is None:
                self._usual = termios.tcgetattr(STDIN)
            tty.setcbreak(STDIN)
            settings = termios.tcgetattr(STDIN)
            settings[LOCAL_FLAGS] &= ~termios.ECHO
            termios.tcsetattr(STDIN, termios.TCSANOW, settings)
        except termios.error:
            # Not a console, such as when it is started over the network.
            pass

    def usual(self):
        """the way it was before, for another program"""
        if self._usual is not None:
            termios.tcsetattr(STDIN, termios.TCSANOW, self._usual)

    def close(self):
        """forgets the letters that nobody has read, and puts everything back"""
        if self._usual is not None:
            termios.tcflush(STDIN, termios.TCIFLUSH)
        self.usual()
