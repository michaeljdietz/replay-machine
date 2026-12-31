#!/usr/bin/env python3
"""Makes the update files of the version in kit/cabkit/version.

pack.py OUTFOLDER [--full] [--whole FILE.zip]
  cab-update-0.69.1.zip       only what changed since the version before (the newest list in kit/sent)
  cab-update-0.69.0-full.zip  with --full: every file of the program
  FILE.zip                    with --whole: that, and the files named in kit/mine.txt, the owner's own data for his own
                              cabinet. Never publish it

Only files on the list kit/tools/public.txt are published. all.json names these and no others, so an update doesn't say
what else is on a cabinet.

kit/upd/apply.sh has to work from every older version: several versions are put in with one run of the newest one.
"""
import argparse
import glob
import hashlib
import json
import os
import sys
import zipfile

TOOLS = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(TOOLS)
PROGRAM = KIT + '/cabkit'
SENT = KIT + '/sent'

LISTED_PROGRAM = 'kit/cabkit/'
# These are in every update.
ALWAYS = ('apply.sh', 'version')


def read_list(path):
    """The lines of a list, without empty ones and comments."""
    with open(path, encoding='utf-8') as file:
        lines = [line.strip() for line in file]
    return [line for line in lines if line and not line.startswith('#')]


def public_files():
    """{name in the update: path}"""
    paths = {'apply.sh': KIT + '/upd/apply.sh', 'version': PROGRAM + '/version'}
    for name in read_list(TOOLS + '/public.txt'):
        if name.startswith(LISTED_PROGRAM):
            name = name[len(LISTED_PROGRAM):]
            paths['files/' + name] = PROGRAM + '/' + name
    return paths


def describe(path):
    """(size, fingerprint)"""
    with open(path, 'rb') as file:
        data = file.read()
    return len(data), hashlib.sha256(data).hexdigest()


def write_zip(path, files, contents, with_start_script=False):
    """files: {name in the update: path}, contents: the text of all.json"""
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        if with_start_script:
            # Unpacked by hand into the share, it also works on a cabinet whose start script knows nothing of updates.
            archive.write(PROGRAM + '/autostart.sh', 'autostart.sh')
        for name, source in files.items():
            archive.write(source, 'cab-update/' + name)
        archive.writestr('cab-update/all.json', contents)
    print(os.path.basename(path), len(files), 'files', round(os.path.getsize(path) / 1e6, 2), 'MB')


def newest_sent(build):
    """The list of the last version before this build, or None."""
    builds = [int(os.path.basename(path)[:-len('.json')]) for path in glob.glob(SENT + '/*.json')]
    older = [number for number in builds if number < build]
    if not older:
        return None
    with open('%s/%d.json' % (SENT, max(older)), encoding='utf-8') as file:
        return json.load(file)


def main():
    parser = argparse.ArgumentParser(description='Makes the update files of the version in kit/cabkit/version.')
    parser.add_argument('folder', help='where the files go')
    parser.add_argument('--full', action='store_true', help='also one with every file of the program')
    parser.add_argument('--whole', metavar='FILE.zip', help="also one with the owner's own files. Never publish it")
    options = parser.parse_args()

    with open(PROGRAM + '/version', encoding='utf-8') as file:
        build, _, version = file.read().split()
    files = public_files()
    described = {name: describe(path) for name, path in files.items()}
    contents = json.dumps(described, separators=(',', ':'))
    before = newest_sent(int(build))

    if options.full:
        write_zip('%s/cab-update-%s-full.zip' % (options.folder, version), files, contents)
    elif before is None:
        sys.exit('the first one has to be a full one')
    if before is not None:
        changed = {name: path for name, path in files.items()
                   if name in ALWAYS or before.get(name) != list(described[name])}
        write_zip('%s/cab-update-%s.zip' % (options.folder, version), changed, contents)
    if options.whole:
        with open(KIT + '/mine.txt', encoding='utf-8') as file:
            own = [name for name in file.read().split('\n') if name and 'files/' + name not in files]
        everything = dict(files, **{'files/' + name: PROGRAM + '/' + name for name in own})
        write_zip(options.whole, everything, contents, with_start_script=bool(own))

    os.makedirs(SENT, exist_ok=True)
    with open('%s/%s.json' % (SENT, build), 'w', encoding='utf-8') as file:
        file.write(contents)


if __name__ == '__main__':
    main()
