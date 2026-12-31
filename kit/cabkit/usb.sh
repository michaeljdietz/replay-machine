#!/bin/bash
# Finds the USB stick. Other scripts load this:
#   usb_open r | w    to read or to write. USB is its folder then. Fails if there is no stick
#   usb_close         lets go of it

# RetroPie copies games from a stick by itself, and that goes first.
wait_for_retropie() {
  local seconds
  for ((seconds = 0; seconds < 90; seconds++)); do
    pgrep -f 'share/usbmount/usbmount' > /dev/null || return
    sleep 1
  done
}

mount_to_read() {
  sudo mount -o ro "$1" "$USB" 2> /dev/null
}

# Sticks without owners (FAT) get ours, others don't know these options.
mount_to_write() {
  sudo mount -o uid=1000,gid=1000 "$1" "$USB" 2> /dev/null || sudo mount "$1" "$USB" 2> /dev/null
}

usb_open() {
  local device
  wait_for_retropie
  for device in /dev/sd?? /dev/sd?; do
    [ -b "$device" ] || continue
    USB=$(findmnt -nro TARGET "$device" | head -1)
    USB_IS_OURS=
    if [ -n "$USB" ]; then
      [ "$1" = w ] && sudo mount -o remount,rw "$USB" 2> /dev/null
      return 0
    fi
    USB=/tmp/cabusb
    mkdir -p "$USB"
    if [ "$1" = w ]; then
      mount_to_write "$device" || continue
    else
      mount_to_read "$device" || continue
    fi
    USB_IS_OURS=1
    return 0
  done
  return 1
}

usb_close() {
  sync
  [ -n "$USB_IS_OURS" ] && sudo umount "$USB"
}
