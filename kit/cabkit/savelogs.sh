#!/bin/bash
# savelogs.sh game | quit: keeps what happened last, and puts a copy on a USB stick if one is plugged in.
#   game = after a game, quit = after the menu stopped
SHARE=/opt/retropie/configs/all
LOGS=$SHARE/cab-logs
mkdir -p "$LOGS"

if [ -f /dev/shm/runcommand.log ]; then
  cp /dev/shm/runcommand.info "$LOGS/game-info.txt" 2> /dev/null
  tail -c 200000 /dev/shm/runcommand.log > "$LOGS/game.txt"
fi
if [ "$1" = game ] && [ ! -f "$LOGS/first-game.txt" ]; then
  cp "$LOGS/game.txt" "$LOGS/first-game.txt" 2> /dev/null
fi

cp "$SHARE/cab-log.txt" "$LOGS/" 2> /dev/null
tail -c 100000 "$SHARE/emulationstation/es_log.txt" > "$LOGS/menu.txt" 2> /dev/null
[ "$1" = quit ] && cp "$LOGS/menu.txt" "$LOGS/menu-quit.txt"

dmesg | tail -150 > "$LOGS/system.txt"
# shellcheck disable=SC2012  # dates and sizes are the point here, and names of games are plain
ls -la /home/pi/RetroPie/roms/arcade | head -2000 > "$LOGS/roms.txt"
cat /etc/pikeyd165.conf > "$LOGS/buttons.txt"
cat /boot/config.txt /boot/cmdline.txt | grep -v '^#' > "$LOGS/boot.txt"

# shellcheck source=usb.sh
. /home/pi/cabkit/usb.sh
if usb_open w; then
  mkdir -p "$USB/cab-logs"
  cp "$LOGS"/* "$USB/cab-logs/"
  usb_close
fi
