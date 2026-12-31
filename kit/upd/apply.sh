#!/bin/bash
# Puts an update in place. autostart.sh runs this once for each version, and it has to work from every older version.
SHARE=/opt/retropie/configs/all
KIT=/home/pi/cabkit
UPDATE=$SHARE/cab-update
RETROARCH_OPTIONS=$SHARE/retroarch-core-options.cfg
EMULATIONSTATION=/opt/retropie/supplementary/emulationstation/emulationstation

# Answers to the button setup from before this version can be wrong.
FIRST_WITH_GOOD_BUTTONS=20

copy_files() {
  cp -R "$UPDATE/files/." "$KIT/" &&
    sudo install -m 755 "$KIT/bin/emulationstation" "$EMULATIONSTATION" &&
    cp "$KIT/es_input.cfg" "$KIT/es_settings.cfg" "$SHARE/emulationstation/"
  chmod +x "$KIT"/*.sh "$KIT"/*.py "$KIT/bin/coreopts"
  cp "$KIT/runcommand-onstart.sh" "$KIT/runcommand-onend.sh" "$SHARE/"
  chmod +x "$SHARE"/runcommand-on*.sh
}

set_up_retroarch() {
  local name value
  set_retroarch log_verbosity true
  set_retroarch log_to_file false

  # 1P Start + a button in a game keeps a picture of the screen.
  mkdir -p "$SHARE/burn-in"
  set_retroarch network_cmd_enable true
  set_retroarch network_cmd_port 55355
  set_retroarch screenshot_directory "$SHARE/burn-in"
  set_retroarch video_gpu_screenshot false
  # The emulator keeps one sound converter for the speaker and the phone. With two qualities the speaker gets noise.
  set_retroarch audio_resampler_quality 3

  # The phone page (web.py): what the emulator sends while somebody watches, and the keys of players 2, 3 and 4.
  while read -r name value; do
    if [ -n "$name" ]; then
      set_retroarch "$name" "$value"
    fi
  done << 'END'
streaming_mode 4
video_stream_quality 9
video_gpu_record false
video_stream_config /home/pi/cabkit/web/stream.cfg
video_stream_url udp://127.0.0.1:56402?pkt_size=1316
path_stream_url udp://127.0.0.1:56402?pkt_size=1316
input_toggle_fullscreen nul
input_player2_up keypad8
input_player2_down keypad2
input_player2_left keypad4
input_player2_right keypad6
input_player2_b keypad1
input_player2_a keypad3
input_player2_y keypad5
input_player3_up e
input_player3_down d
input_player3_left s
input_player3_right f
input_player3_b r
input_player3_a t
input_player3_y y
input_player3_start num3
input_player3_select num4
input_player4_up i
input_player4_down m
input_player4_left u
input_player4_right comma
input_player4_b period
input_player4_a slash
input_player4_y semicolon
input_player4_start num7
input_player4_select num8
END

  set_option "$RETROARCH_OPTIONS" mame2003-plus_neogeo_bios us
}

allow_wifi() {
  local config=/etc/wpa_supplicant/wpa_supplicant.conf
  # Without a country the Pi keeps its Wi-Fi switched off.
  sudo grep -q '^country=' $config || sudo sed -i '1i country=US' $config
  sudo rfkill unblock wifi
}

# Start-up text: hidden, and upright if it ever shows. The Pi can't start without this line, so it is only replaced if
# the new one looks right.
quiet_boot() {
  local line
  grep -q 'fbcon=rotate' /boot/cmdline.txt && return
  line=$(head -1 /boot/cmdline.txt | tr -d '\r' | sed 's/console=tty1/console=tty3/')
  line="$line fbcon=rotate:3 logo.nologo vt.global_cursor_default=0"
  case "$line" in
    *root=*rootfstype=*)
      sudo cp /boot/cmdline.txt /boot/cmdline.bak &&
        echo "$line" | sudo tee /boot/cmdline.new > /dev/null &&
        sync &&
        [ "$(wc -l < /boot/cmdline.new)" = 1 ] &&
        sudo mv /boot/cmdline.new /boot/cmdline.txt
      ;;
  esac
}

echo "Applying update $(cat "$UPDATE/version")"
old_build=$(cut -d" " -f1 "$KIT/version" 2> /dev/null)
old_build=${old_build:-0}

copy_files
# shellcheck source=../cabkit/config.sh
. "$KIT/config.sh"
grep -q '^ROTATE=' "$SHARE/cab-settings.txt" 2> /dev/null ||
  printf 'ROTATE=3\nDOTS=1280\n' > "$SHARE/cab-settings.txt"
set_up_retroarch
allow_wifi
# The logo of the system: it would be sideways.
sudo systemctl disable asplashscreen > /dev/null 2>&1
quiet_boot
# What belongs to this cabinet alone.
[ -f "$KIT/mine.sh" ] && bash "$KIT/mine.sh"
bash "$KIT/faster.sh"
# The frames are as they came again. controls.py draws them once more if the buttons of this cabinet differ.
rm -rf "$KIT/framesig"
mkdir -p "$SHARE/frames"
bash "$KIT/safe.sh"
# The owner's times for the screen saver survive an update.
python3 "$KIT/saver.py"
[ "$old_build" -lt $FIRST_WITH_GOOD_BUTTONS ] 2> /dev/null && rm -f "$SHARE/cab-buttons.txt"

cmp -s "$KIT/autostart.sh" "$SHARE/autostart.sh" && same_autostart=1
# A new file in its place, so the one that is running is not disturbed.
cp "$KIT/autostart.sh" "$SHARE/autostart.sh.new" &&
  chmod +x "$SHARE/autostart.sh.new" &&
  mv "$SHARE/autostart.sh.new" "$SHARE/autostart.sh"
cp "$UPDATE/version" "$KIT/version"
sync
echo "Update done"
if [ -z "$same_autostart" ]; then
  # The old one is still running and doesn't know what is new.
  echo "New start-up script: restarting once"
  sync
  sudo reboot
  sleep 60
fi
