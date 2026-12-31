#!/bin/bash
# Keeps a helper running: if it ever stops, it starts again, and the log says why.
#   keep.sh volume           the shortcuts (1P Start + stick), the volume, updates
#   keep.sh web "sudo -n"    the page for phones. The second word is what to start it with
KIT=/home/pi/cabkit
LINES_IN_LOG=20
helper=${1:-volume}
read -ra start_with <<< "$2"
stops=0

while :; do
  "${start_with[@]}" python3 "$KIT/$helper.py" < /dev/null
  code=$?
  stops=$((stops + 1))
  if [ "$stops" -le "$LINES_IN_LOG" ]; then
    echo "$helper stopped with code $code at $(date +%T), starting it again"
  fi
  # Something that keeps failing must not keep the Pi busy.
  if [ "$stops" -lt 10 ]; then
    sleep 2
  else
    sleep 30
  fi
done
