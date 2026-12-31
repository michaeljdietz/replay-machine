"""Fast controls: less time between a push of the stick and the picture, at the price of less room for heavy games."""
import re

import files
import paths

# The emulator's settings for this: (normal, fast).
KEYS = {
    'video_threaded': ('true', 'false'),
    'video_max_swapchain_images': ('3', '2'),
}


def _read(path):
    # Other programs write these files too: whatever is in there has to survive.
    with open(path, encoding='utf-8', errors='surrogateescape') as file:
        return file.read()


def _write(path, text):
    files.write_text(path, text, errors='surrogateescape')


def _with_setting(text, key, value):
    """the text of a settings file with this one line in it once, as the last"""
    without = re.sub(r'(?m)^\s*%s\s*=.*\n?' % key, '', text)
    return '%s\n%s = "%s"\n' % (without.rstrip('\n'), key, value)


def on():
    try:
        return re.search(r'(?m)^\s*video_threaded\s*=\s*"?false', _read(paths.RETROARCH_SETTINGS)) is not None
    except OSError:
        return False


def put(fast):
    try:
        text = _read(paths.RETROARCH_SETTINGS)
        for key, values in KEYS.items():
            text = _with_setting(text, key, values[bool(fast)])
        _write(paths.RETROARCH_SETTINGS, text)
        # Full processor speed while a game runs, or the shorter queue makes games stutter.
        governor = 'performance' if fast else ''
        _write(paths.RUNCOMMAND_SETTINGS, _with_setting(_read(paths.RUNCOMMAND_SETTINGS), 'governor', governor))
    except OSError as error:
        print('fast controls not set:', error)
