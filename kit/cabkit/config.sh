#!/bin/bash
# Changes single settings in the files of RetroPie and RetroArch. Other scripts load this:
#   set_option FILE NAME VALUE     a line  NAME = "VALUE"
#   set_retroarch NAME VALUE       the same in retroarch.cfg, where a setting may also be there as a comment

RETROARCH_CFG=/opt/retropie/configs/all/retroarch.cfg

set_option() {
  sed -i "/^$2 /d" "$1"
  echo "$2 = \"$3\"" >> "$1"
}

set_retroarch() {
  sed -i "/^#\? *$1 = /d" "$RETROARCH_CFG"
  echo "$1 = \"$2\"" >> "$RETROARCH_CFG"
}
