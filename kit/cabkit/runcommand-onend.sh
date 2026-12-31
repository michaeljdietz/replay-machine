#!/bin/bash
# RetroPie runs this after every game. Nothing here may hold up the menu.
KIT=/home/pi/cabkit
STICK=/opt/retropie/configs/all/cab-stick.txt

bash "$KIT/loud.sh" menu

# The menu wants a 4-way joystick, unless the settings say it is always 8-way.
way=4
[ "$(head -c1 "$STICK" 2> /dev/null)" = 8 ] && way=8
(
  # One at a time: the script for the start of the next game may already be running.
  flock 9
  if [ "$(cat /dev/shm/cab-way 2> /dev/null)" != "$way" ]; then
    sudo python3 "$KIT/servostik.py" "$way" && echo "$way" > /dev/shm/cab-way
  fi
) 9> /dev/shm/cab-way.lock > /dev/null 2>&1 &

nohup bash "$KIT/savelogs.sh" game > /dev/null 2>&1 &
# High scores and settings go to the card now: the power can go at any moment.
sync &
