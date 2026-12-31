#!/bin/bash
# usb_roms.sh ROTATE: copies games from a USB stick that has a folder named cab-roms, and takes the Wi-Fi details from
# cab-wifi.txt on it (two lines: NAME=... and PASSWORD=...).
KIT=/home/pi/cabkit
ROMS=/home/pi/RetroPie/roms/arcade
SAMPLES=/home/pi/RetroPie/BIOS/mame2003-plus/samples
WIFI_CONFIG=/etc/wpa_supplicant/wpa_supplicant.conf
WIFI_USED=/opt/retropie/configs/all/cab-wifi.sum
ROTATE=${1:-3}
KEEP_FREE=500000000
# Copies what is missing or different (size or date), so a half-copied or older game gets replaced.
COPY_ZIPS=(rsync -t --modify-window=2 --include='*.zip' --include='*.ZIP' --exclude='*')

say() {
  python3 "$KIT/show.py" "$ROTATE" "$@"
}

bytes_to_copy() {
  "${COPY_ZIPS[@]}" -rn --stats "$USB/cab-roms/" "$ROMS/" |
    sed -n 's/^Total transferred file size: \([0-9,.]*\).*/\1/p' | tr -d ',.'
}

copy_games() {
  local needed free
  say "COPYING GAMES" "FROM THE USB STICK" "teal:THIS CAN TAKE MINUTES" "teal:LEAVE THE POWER ON"
  mkdir -p "$ROMS" "$SAMPLES"
  needed=$(bytes_to_copy)
  free=$(df -B1 --output=avail "$ROMS" | tail -1 | tr -d ' ')
  echo "Games to copy: ${needed:-?} bytes, free: $free"
  if [ "${needed:-0}" -gt $((free - KEEP_FREE)) ]; then
    say "NOT ENOUGH ROOM" "FOR ALL THE GAMES" "teal:NOTHING WAS COPIED"
    sleep 10
    return
  fi
  "${COPY_ZIPS[@]}" -r "$USB/cab-roms/" "$ROMS/"
  echo "Game copy finished with code $?"
  if [ -d "$USB/cab-roms/samples" ]; then
    "${COPY_ZIPS[@]}" -r "$USB/cab-roms/samples/" "$SAMPLES/"
  fi
}

wifi_detail() {
  tr -d '\r' < "$USB/cab-wifi.txt" 2> /dev/null | sed -n "s/^$1=//p" | head -1
}

set_wifi() {
  local name password sum
  name=$(wifi_detail NAME)
  password=$(wifi_detail PASSWORD)
  # Only if the file on the stick is new or changed: a network that was picked on the cabinet must not be undone by a
  # stick that was left in.
  sum=$(printf '%s|%s' "$name" "$password" | md5sum)
  if [ -z "$name" ] || [ ${#password} -lt 8 ] || [ "$sum" = "$(cat "$WIFI_USED" 2> /dev/null)" ]; then
    return
  fi
  echo "$sum" > "$WIFI_USED"
  {
    printf 'country=US\nctrl_interface=DIR=/var/run/wpa_supplicant GROUP=netdev\nupdate_config=1\n'
    wpa_passphrase "$name" "$password" | grep -v '#psk'
  } > /tmp/wpa.new
  if grep -q 'psk=' /tmp/wpa.new && ! sudo cmp -s /tmp/wpa.new "$WIFI_CONFIG"; then
    sudo install -m 600 /tmp/wpa.new "$WIFI_CONFIG"
    sudo rfkill unblock wifi
    sudo wpa_cli -i wlan0 reconfigure > /dev/null 2>&1
  fi
  rm -f /tmp/wpa.new
}

ls /dev/sd? > /dev/null 2>&1 || exit 0
# shellcheck source=usb.sh
. "$KIT/usb.sh"
usb_open r || exit 0
if [ -d "$USB/cab-roms" ]; then
  copy_games
fi
set_wifi
usb_close
