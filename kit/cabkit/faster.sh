#!/bin/bash
# Quicker start: the Pi doesn't wait for the network, and skips services that the cabinet has no use for.
# shellcheck source=config.sh
. /home/pi/cabkit/config.sh
SERVICES=(
  hciuart bluetooth triggerhappy triggerhappy.socket rpi-eeprom-update nfs-client.target rsync
  apt-daily.timer apt-daily-upgrade.timer man-db.timer
)

sudo rm -f /etc/systemd/system/dhcpcd.service.d/wait.conf
for service in "${SERVICES[@]}"; do
  sudo systemctl disable "$service" > /dev/null 2>&1
done

# No gamepad helper before each game.
set_option /opt/retropie/configs/all/runcommand.cfg disable_joystick 1

# Full speed while starting. The Pi can't start without config.txt, so the new one is only used if it is complete.
if ! grep -q '^initial_turbo=' /boot/config.txt; then
  sudo cp /boot/config.txt /boot/config.bak && {
    cat /boot/config.txt
    printf '\n[all]\n# full speed while starting\ninitial_turbo=30\nboot_delay=0\n'
  } | sudo tee /boot/config.new > /dev/null && sync
  if [ "$(wc -c < /boot/config.new)" -gt "$(wc -c < /boot/config.txt)" ]; then
    sudo mv /boot/config.new /boot/config.txt
  fi
fi
sync
