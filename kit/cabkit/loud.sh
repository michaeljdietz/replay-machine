#!/bin/bash
# loud.sh game | menu: games and the menu each have their own volume. The menu is as loud as the games until it is
# changed.
SHARE=/opt/retropie/configs/all
USUAL=45

file=$SHARE/cab-volume.txt
if [ "$1" = menu ] && [ -s "$SHARE/cab-menu-volume.txt" ]; then
  file=$SHARE/cab-menu-volume.txt
fi
volume=$({ tr -cd 0-9 < "$file"; } 2> /dev/null | head -c3)

# The first of these that this sound card has.
for control in Headphone PCM Master; do
  amixer -q -M set "$control" "${volume:-$USUAL}%" unmute 2> /dev/null && break
done
