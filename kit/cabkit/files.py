"""Reading and writing small files.

The power can go at any moment, so a file is written next to the old one first and then takes its place in one step.
"""
import json
import os


def write_bytes(path, data):
    temporary = path + '.new'
    with open(temporary, 'wb') as file:
        file.write(data)
    os.replace(temporary, path)


def write_bytes_synced(path, data):
    """Like write_bytes, but waits until the data is on the card. For what must be right even after a power cut."""
    temporary = path + '.new'
    with open(temporary, 'wb') as file:
        file.write(data)
        file.flush()
        os.fsync(file.fileno())
    os.replace(temporary, path)


def write_text(path, text, encoding='utf-8', errors='strict'):
    write_bytes(path, text.encode(encoding, errors))


def write_json(path, data, **options):
    write_text(path, json.dumps(data, **options))


def write_numbers(path, *numbers):
    """Settings that are only numbers, such as "1 15 3": one line, easy to change by hand."""
    write_text(path, ' '.join(str(int(number)) for number in numbers) + '\n')


def read_text(path, default=''):
    try:
        with open(path, encoding='utf-8') as file:
            return file.read()
    except (OSError, UnicodeDecodeError):
        return default


def read_bytes(path):
    with open(path, 'rb') as file:
        return file.read()


def read_json(path, default=None):
    """What the file holds, or `default` if it is missing or damaged."""
    try:
        with open(path, encoding='utf-8') as file:
            return json.load(file)
    except (OSError, ValueError):
        return default


def read_numbers(path, most=None):
    """The numbers of a settings file, or only its first `most` words. An empty list if it is missing or damaged."""
    try:
        return [int(word) for word in read_text(path).split()[:most]]
    except ValueError:
        return []
