#!/bin/bash
# RetroPie runs this before every game: runcommand-onstart.sh SYSTEM EMULATOR FILE COMMAND
KIT=/home/pi/cabkit
STICK=/opt/retropie/configs/all/cab-stick.txt
WAYS=/home/pi/cabmenu/ways.txt

# Before the game makes a sound.
bash "$KIT/loud.sh" game

# If this is another version of a game (gameset.py), the settings of the game itself count.
rom=$(basename "$3" .zip)
game=$(sed -n "s/.*\"game\": \"\([^\"]*\)\", \"version\": \"$rom\".*/\1/p" /dev/shm/cab-version 2> /dev/null)
game=${game:-$rom}

if grep -qx "$game" "$KIT/tweaks.txt" 2> /dev/null; then
  python3 "$KIT/tweaks.py" "$game" 2> /dev/null
fi

# 4-way or 8-way joystick: what the game had, unless Settings > Controls > Joystick says it is always the same.
way=$(sed -n "s/^$game //p" "$WAYS" 2> /dev/null | head -1)
way=${way:-8}
case "$(head -c1 "$STICK" 2> /dev/null)" in
  4) way=4 ;;
  8) way=8 ;;
esac
# It switches while the game loads.
(
  # One at a time: the script for the end of the last game may still be running.
  flock 9
  if [ "$(cat /dev/shm/cab-way 2> /dev/null)" != "$way" ]; then
    sudo python3 "$KIT/servostik.py" "$way" && echo "$way" > /dev/shm/cab-way
  fi
) 9> /dev/shm/cab-way.lock > /dev/null 2>&1 &
