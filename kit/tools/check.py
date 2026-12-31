#!/usr/bin/env python3
"""Runs before anything is published:  check.py [REPOSITORY]

Every file in every commit has to be on the list tools/public.txt, and nothing in them may look like a password, a key
or an address. Words that only the owner knows (names, places) can be in ~/.replaymachine-words, one on each line: they
may not appear either.
"""
import io
import os
import re
import subprocess
import sys
import zipfile

OWN_WORDS = os.path.expanduser('~/.replaymachine-words')
UPDATE = re.compile(r'cab-update-[\d.]+(-full)?\.zip$')
ZIP_MAGIC = b'PK\3\4'
DEEPEST_ZIP = 4                # zips within zips
AROUND = 30                    # how much of the text around a problem is shown
MOST_SHOWN = 40
LONGEST_SHOWN = 220

SUSPICIOUS = {
    'Wi-Fi': rb'(?i)(ssid|psk|passphrase)["\']?\s*[=:]\s*["\']?[^\s"\',;)$]{3,}',
    'key': rb'BEGIN [A-Z ]*PRIVATE KEY|ghp_\w{20}|github_pat_\w{10}',
    'PIN or password': rb'(?i)\b(pin|password|passwd|secret)["\']?\s*[=:]\s*["\']?'
                       rb'(\d{4,8}\b|(?=[\w!@#$%]*\d)[\w!@#$%]{6,})',
    'home network': rb'\b(192\.168|10\.\d{1,3}|172\.(1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b',
    'device': rb'(?i)\b([0-9a-f]{2}:){5}[0-9a-f]{2}\b',
}


def read_lines(path):
    with open(path, encoding='utf-8') as file:
        return [line.strip() for line in file if line.strip()]


def git(repository, *words):
    return subprocess.run(['git', *words], cwd=repository, stdout=subprocess.PIPE, check=True).stdout


class Search:
    """Looks through files, and into the zips among them."""

    def __init__(self, words):
        self.patterns = {kind: re.compile(pattern) for kind, pattern in SUSPICIOUS.items()}
        for word in words:
            pattern = rb'(?i)(?<![a-z])' + re.escape(word.encode()) + rb'(?![a-z])'
            self.patterns['word ' + word] = re.compile(pattern)
        self.problems = set()
        self.files = 0

    def look(self, name, data, depth=0):
        self.files += 1
        if data[:len(ZIP_MAGIC)] == ZIP_MAGIC and depth < DEEPEST_ZIP:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                for inner in archive.namelist():
                    if not inner.endswith('/'):
                        self.look(name + ' > ' + inner, archive.read(inner), depth + 1)
            return
        for kind, pattern in self.patterns.items():
            for match in pattern.finditer(data):
                context = data[max(0, match.start() - AROUND):match.end() + AROUND]
                self.problems.add('%s: %s: %r' % (kind, name, context))


def files_in_history(repository):
    """(path, content) of every version of every file"""
    for line in git(repository, 'rev-list', '--objects', '--all').decode().split('\n'):
        item, _, path = line.partition(' ')
        if path and git(repository, 'cat-file', '-t', item).strip() == b'blob':
            yield path, git(repository, 'cat-file', 'blob', item)


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    repository = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(here))
    listed = {line for line in read_lines(repository + '/kit/tools/public.txt') if not line.startswith('#')}
    words = read_lines(OWN_WORDS) if os.path.exists(OWN_WORDS) else []

    search = Search(words)
    for path, data in files_in_history(repository):
        if path not in listed and not UPDATE.match(path):
            search.problems.add('not on the list: ' + path)
        search.look(path, data)

    print(search.files, 'files looked at,', len(words), 'own words,', len(search.problems), 'problems')
    for problem in sorted(search.problems)[:MOST_SHOWN]:
        print('  ', problem[:LONGEST_SHOWN])
    # Nothing looked at is a problem too: then this is not the repository.
    sys.exit(bool(search.problems) or not search.files)


if __name__ == '__main__':
    main()
