# Changing the program
Using ReplayMachine needs none of this.

## Branches
- `main`: the program.
- `cab`: the update files, one per version. Cabinets read this branch. Written by `kit/tools/pack.py`.

## Folders
- `kit/cabkit/`: what goes on the cabinet. `kit/upd/apply.sh` puts it in place after an update.
- `kit/tools/`: `ver.py` raises the version, `pack.py` makes the update files, `check.py` checks everything before it is published.
- `kit/sent/`: the file list of every version sent.
- `kit/hold/`, `kit/coreopts/`: source of the two small programs in `kit/cabkit/bin`.
- `es/`: our changes to the menu program EmulationStation.

## What may be published
Only files named in `kit/tools/public.txt`. A cabinet's own things (list of games, pictures, wiring, games) stay in `kit/cabkit` on the owner's computer and on the cabinet, and never get here. `check.py` runs before every push: `git config core.hooksPath .githooks`.

## A new version
1. `python3 kit/tools/ver.py feature|fix|major "what is new"`
2. `python3 kit/tools/pack.py FOLDER` (`--full` now and then), FOLDER = a checkout of the branch `cab`
3. Commit and push both branches.

## The menu program
Needs `gcc-9-arm-linux-gnueabihf` and `g++-9-arm-linux-gnueabihf`. Clone https://github.com/RetroPie/EmulationStation with submodules, check out the commit in `es/BASE`, apply `es.patch`, copy `es/new/*` over it, build with `-DCMAKE_TOOLCHAIN_FILE=es/tc.cmake`.

## Tests
`python3 -m unittest discover -s tests` starts the programs on a made-up cabinet in a temporary folder. No Raspberry Pi and no games needed. GitHub runs them with Python 3.7, the version of RetroPie 4.8.
