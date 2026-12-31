#!/bin/bash
# The driver of the joystick and the buttons.
#   driver.sh                 (re)starts it
#   driver.sh setup ROTATE    asks which button is which, then restarts it
KIT=/home/pi/cabkit
SHARE=/opt/retropie/configs/all
BUTTONS=$SHARE/cab-buttons.txt

# No buttons on the Pi's own pins: a USB encoder needs no driver.
[ -f "$KIT/pikeyd165.conf" ] || exit 0

restart_driver() {
  python3 "$KIT/buttons.py" apply "$BUTTONS" /tmp/pikeyd.conf && sudo cp /tmp/pikeyd.conf /etc/pikeyd165.conf
  sudo pikeyd165 -k > /dev/null 2>&1
  sleep .5
  sudo env LD_PRELOAD="$KIT/bin/hold.so" CAB_START_LOG="$SHARE/cab-start.txt" pikeyd165 -smi -ndb -d > /dev/null 2>&1
}

ask_buttons() {
  # Without the answers the driver uses the plain wiring, which is what the questions are about.
  [ -f "$BUTTONS" ] && mv "$BUTTONS" "$BUTTONS.old"
  restart_driver
  sleep 1
  if ! python3 "$KIT/buttons.py" ask "$1" "$BUTTONS"; then
    [ -f "$BUTTONS.old" ] && mv "$BUTTONS.old" "$BUTTONS"
  fi
}

if [ "$1" = setup ]; then
  ask_buttons "$2"
fi
restart_driver
