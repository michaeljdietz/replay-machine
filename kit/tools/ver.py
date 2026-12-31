#!/usr/bin/env python3
"""Makes the next version:  ver.py feature|fix|major ["what is new" ...]

kit/cabkit/version holds the build number, the time and the version. People see the version (0.67.1). Cabinets compare
only the build number, which always goes up by one, so every cabinet ever updated understands every new file.
"""
import os
import sys
import time

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERSION = KIT + '/cabkit/version'
CHANGELOG = KIT + '/CHANGELOG.md'
PLACES = {'major': 0, 'feature': 1, 'fix': 2}


def read(path):
    with open(path, encoding='utf-8') as file:
        return file.read()


def write(path, text):
    with open(path, 'w', encoding='utf-8') as file:
        file.write(text)


def next_version(version, kind):
    """'0.67.1', 'feature' -> '0.68.0'"""
    numbers = [int(number) for number in version.split('.')]
    place = PLACES[kind]
    numbers[place] += 1
    numbers[place + 1:] = [0] * (len(PLACES) - 1 - place)
    return '.'.join(map(str, numbers))


def add_to_changelog(version, news):
    """The newest version goes on top, below the introduction."""
    introduction, older = read(CHANGELOG).split('\n## ', 1)
    heading = '%s (%s)' % (version, time.strftime('%b %-d, %Y'))
    lines = '\n'.join('- ' + line for line in news)
    write(CHANGELOG, '%s\n## %s\n%s\n\n## %s' % (introduction, heading, lines, older))


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in PLACES:
        sys.exit(__doc__)
    build, _, version = read(VERSION).split()
    build = int(build) + 1
    version = next_version(version, sys.argv[1])
    write(VERSION, '%d %d %s\n' % (build, time.time(), version))
    print('build', build, 'version', version)
    if sys.argv[2:]:
        add_to_changelog(version, sys.argv[2:])


if __name__ == '__main__':
    main()
