#!/bin/bash
# The cabinet is switched off at the wall, so nothing may sit unsaved for long. And the emulator's options that every
# cabinet needs.
# shellcheck source=config.sh
. /home/pi/cabkit/config.sh
OPTIONS=/opt/retropie/configs/all/retroarch-core-options.cfg

# High scores are saved while playing, not only when a game is left.
set_option "$OPTIONS" mame2003-plus_autosave_hiscore recursively

# Files go to the card within seconds.
printf '%s\n' \
  'vm.dirty_expire_centisecs = 500' \
  'vm.dirty_writeback_centisecs = 250' \
  'vm.swappiness = 1' | sudo tee /etc/sysctl.d/99-cab.conf > /dev/null
sudo sysctl -q -p /etc/sysctl.d/99-cab.conf 2> /dev/null

# Log files that nobody reads.
sudo systemctl disable rsyslog > /dev/null 2>&1

# Each button counts once: not also as a key of the keyboard.
set_option "$OPTIONS" mame2003-plus_input_interface retropad

# Games with line art are drawn at about the size this screen can show, so no stroke falls between two of its lines.
set_option "$OPTIONS" mame2003-plus_vector_resolution original
set_option "$OPTIONS" mame2003-plus_vector_antialias enabled
set_option "$OPTIONS" mame2003-plus_vector_beam_width 2.5
