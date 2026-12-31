#!/bin/bash
# play.sh FILE: starts a game and waits for its end.
KIT=/home/pi/cabkit
SHARE=/opt/retropie/configs/all

# The menu points at links. The emulator needs the real folder, so it can find parent and BIOS zips.
game=$(readlink -f "$1")

# Features that were picked for this game.
if [ -s "$SHARE/cab-games.json" ] || [ -s /dev/shm/cab-once ]; then
  with_features=$(python3 "$KIT/gameset.py" start "$game" 2>> "$SHARE/cab-log.txt")
  [ -e "$with_features" ] && game=$with_features
fi

/opt/retropie/supplementary/runcommand/runcommand.sh 0 _SYS_ arcade "$game"
code=$?
[ -f /dev/shm/cab-version ] && python3 "$KIT/gameset.py" end
exit "$code"
