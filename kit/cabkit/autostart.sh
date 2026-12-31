#!/bin/bash
# Starts everything the cabinet needs, then the menu. RetroPie runs this after every start of the Pi, as
# /opt/retropie/configs/all/autostart.sh. The order of the steps matters.
KIT=/home/pi/cabkit
SHARE=/opt/retropie/configs/all
LOG=$SHARE/cab-log.txt
SYNC_LOG=$SHARE/cab-sync.txt
SETTINGS=$SHARE/cab-settings.txt
# Memory only: gone after a restart. The other programs leave their requests for this script here.
MEMORY=/dev/shm

# A cabinet's own values come from the settings file.
ROTATE=3
DOTS=1280

echo "Cab started $(date)" > $LOG

# ---- updates

# Finds complete updates wherever they landed and puts the newest one together in cab-update. This works with nothing
# but Python itself: it has to find its way before the new files are in place.
python3 - $SHARE >> $LOG 2>&1 << 'END_OF_PYTHON'
"""An update is a zip or a folder named cab-update, maybe a folder too deep, maybe a second copy of it."""
import glob
import hashlib
import json
import os
import shutil
import sys
import zipfile

SHARE = sys.argv[1]
CURRENT = SHARE + '/cab-update'                # the newest one that was put together, usually the one in use
UNPACKED = SHARE + '/cab-update.new'           # the next one is put together in here
NEXT = UNPACKED + '/cab-update'
COMPLETE = SHARE + '/cab-update.ok'            # only while one takes the place of the other
IN_ZIP = 'cab-update/'
LIST = 'all.json'                              # every file of a version: {name: [size, fingerprint]}
DEEPEST = 4                                    # how many folders deep an update may be

# For the rest of the script: a version is missing in between, there is a complete update.
GAP = '/dev/shm/cab-update-gap'
GOOD = '/dev/shm/cab-update-good'

# Without these it can't be an update.
ESSENTIAL = ('apply.sh', 'version', 'files/autostart.sh', 'files/cab_sync.py', 'files/show.py',
             'files/bin/emulationstation')


def fingerprint(path):
    with open(path, 'rb') as file:
        return hashlib.sha256(file.read()).hexdigest()


def note_gap():
    with open(GAP, 'w'):
        pass


def copy(source, target):
    os.makedirs(os.path.dirname(target), exist_ok=True)
    shutil.copyfile(source, target)


def names(folder):
    """What the list of an update says"""
    try:
        with open(folder + '/' + LIST) as file:
            return json.load(file)
    except (OSError, ValueError):
        return {}


def has_size(path, size):
    return os.path.exists(path) and os.path.getsize(path) == size


def here(name):
    """A file from an update that was just unpacked, or else from the one that is here already"""
    path = NEXT + '/' + name
    return path if os.path.exists(path) else CURRENT + '/' + name


def fits(archive):
    """The zip of a version holds only what changed since the one before. Its list names every file of that version:
    whatever is not in the zip has to be here already
    """
    in_zip = set(archive.namelist())
    if IN_ZIP + LIST not in in_zip:
        return True
    listed = json.loads(archive.read(IN_ZIP + LIST).decode())
    return all(IN_ZIP + name in in_zip or has_size(here(name), size) for name, (size, _) in listed.items())


def keep_own_files(folder):
    """Files that are on no list belong to this cabinet alone (its own games list, pictures, wiring ...): an update
    never knows them and never loses them
    """
    known = set(names(CURRENT)) | set(names(folder))
    kept = 0
    for place, _, files in os.walk(CURRENT + '/files'):
        for file in files:
            path = place + '/' + file
            name = path[len(CURRENT) + 1:]
            if name not in known and not os.path.exists(folder + '/' + name):
                copy(path, folder + '/' + name)
                kept += 1
    print("the cab's own files kept:", kept)


def fill(folder):
    """Completes an update: what didn't change comes from the one that is here, and every single file is checked against
    the list. If one is missing or different, the update isn't used
    """
    if not os.path.exists(folder + '/' + LIST):
        return
    wrong = 0
    for name, (size, wanted) in names(folder).items():
        path = folder + '/' + name
        if not os.path.exists(path) and has_size(CURRENT + '/' + name, size):
            copy(CURRENT + '/' + name, path)
        if not os.path.exists(path) or fingerprint(path) != wanted:
            wrong += 1
    if wrong:
        print('updates not used: %d files are not right' % wrong)
        shutil.rmtree(folder)
        note_gap()
        return
    keep_own_files(folder)


def num(folder):
    """The build number of an update, 0 = something is missing in it"""
    try:
        if any(not os.path.getsize(folder + '/' + name) for name in ESSENTIAL):
            return 0
        if any(os.path.getsize(folder + '/' + name) != size for name, (size, _) in names(folder).items()):
            return 0
        with open(folder + '/version') as file:
            return int(file.read().split()[0])
    except Exception:  # whatever is wrong with it, it isn't complete
        return 0


def is_update(archive):
    """Is it undamaged, and nothing in it that would go somewhere else?"""
    return archive.testzip() is None and all(
        name == 'autostart.sh' or name.startswith(IN_ZIP) and '..' not in name for name in archive.namelist())


def find_zips():
    """[(build number, path)] of all updates in the share, oldest first"""
    found = []
    for path in glob.glob(SHARE + '/cab-update*.zip'):
        try:
            with zipfile.ZipFile(path) as archive:
                if is_update(archive):
                    found.append((int(archive.read(IN_ZIP + 'version').split()[0]), path))
        except Exception as error:  # a damaged file must not stop the start of the cabinet
            print('update zip not used:', path, error)
    return sorted(found)


def unpack(zips):
    """Every version that is missing here, one over the other"""
    now = num(CURRENT)
    for build, path in zips:
        name = os.path.basename(path)
        # A full one is a base for the small ones after it, even if it is not newer itself.
        is_base = path.endswith('-full.zip') and zips[-1][0] > now
        try:
            with zipfile.ZipFile(path) as archive:
                if build <= now and not is_base:
                    print('already here:', name)
                elif fits(archive):
                    archive.extractall(UNPACKED)
                    print('version', archive.read(IN_ZIP + 'version').decode().strip(), 'from', name)
                else:
                    print('not used, a version before it is missing:', name)
                    note_gap()
            os.remove(path)
        except Exception as error:  # the same
            print('update zip not used:', path, error)


def find_folders():
    """[(build number, folder)] of all updates in the share that are unpacked, oldest first"""
    folders = [os.path.dirname(path) for depth in range(1, DEEPEST + 1)
               for path in glob.glob(SHARE + '/*' * depth + '/apply.sh')]
    return sorted((num(folder), folder) for folder in folders)


def use_newest():
    found = find_folders()
    print('updates found:', [(build, folder[len(SHARE):]) for build, folder in found])
    if found and found[-1][0] > num(CURRENT):
        # It may be inside of the old one, so it moves out before that is deleted.
        shutil.rmtree(COMPLETE, ignore_errors=True)
        os.rename(found[-1][1], COMPLETE)
        shutil.rmtree(CURRENT, ignore_errors=True)
        os.rename(COMPLETE, CURRENT)


shutil.rmtree(UNPACKED, ignore_errors=True)
unpack(find_zips())
fill(NEXT)
use_newest()
shutil.rmtree(UNPACKED, ignore_errors=True)
with open(GOOD, 'w') as good:
    good.write('1' if num(CURRENT) else '')
END_OF_PYTHON

# say LINE ...: a message on the screen, the first line is the big one
say() {
  python3 $KIT/show.py $ROTATE "$@" 2>> $LOG
}

if [ -f $MEMORY/cab-update-gap ]; then
  rm -f $MEMORY/cab-update-gap
  clear
  say "UPDATE NOT USED" "" "teal:AN EARLIER ONE IS MISSING"
  sleep 6
fi
# Also when the program itself is incomplete.
if [ -s $MEMORY/cab-update-good ] &&
  { ! cmp -s $SHARE/cab-update/version $KIT/version || [ ! -f $KIT/driver.sh ]; }; then
  clear
  say "UPDATING" "TO $(cut -d" " -f3 $SHARE/cab-update/version)" "teal:LEAVE THE POWER ON"
  bash $SHARE/cab-update/apply.sh >> $LOG 2>&1
fi

# ---- settings, and what the owner asks for with files in the share

# A settings file dropped on the boot drive replaces the current one.
if [ -f /boot/cab-settings.txt ]; then
  cp /boot/cab-settings.txt $SETTINGS && sudo mv /boot/cab-settings.txt /boot/cab-settings-used.txt
fi
# Only lines like NAME=1, so nothing else in the file can run.
if [ -f $SETTINGS ]; then
  # shellcheck source=/dev/null
  . <(tr -d '\r' < $SETTINGS | grep -E '^[A-Z_]+=[0-9]+$')
fi

tput civis
clear
say "REPLAYMACHINE" "LOADING"

# Forgot the password or the PIN: a folder or a file with that name in the share.
if compgen -G "$SHARE/cab-forget-password*" > /dev/null || compgen -G "$SHARE/cab-forget-web*" > /dev/null; then
  python3 $KIT/web.py forget >> $LOG 2>&1
  rm -rf $SHARE/cab-forget-password* $SHARE/cab-forget-web*
fi
if compgen -G "$SHARE/cab-forget-pin*" > /dev/null; then
  python3 $KIT/lock.py forget >> $LOG 2>&1
  rm -rf $SHARE/cab-forget-pin*
fi

# ---- the hardware

sudo rfkill unblock wifi 2> /dev/null
# Pictures for the burn-in maker go in burn-in.
mkdir -p $SHARE/burn-in $SHARE/frames
sudo modprobe uinput
sudo chmod a+rw /dev/uinput

driver() {
  # No buttons on the Pi's own pins: a USB encoder needs no driver.
  [ -f $KIT/pikeyd165.conf ] || return 0
  if [ -f $KIT/driver.sh ]; then
    bash $KIT/driver.sh 2>> $LOG
    return
  fi
  # Parts are missing: start the buttons the plain way.
  python3 $KIT/buttons.py apply $SHARE/cab-buttons.txt /tmp/pikeyd.conf 2>> $LOG &&
    sudo cp /tmp/pikeyd.conf /etc/pikeyd165.conf
  sudo pikeyd165 -k > /dev/null 2>&1
  sleep .5
  sudo env LD_PRELOAD=$KIT/bin/hold.so CAB_START_LOG=$SHARE/cab-start.txt pikeyd165 -smi -ndb -d > /dev/null 2>&1
}
# A test of the updates cuts the script after the next line.
driver
if pgrep pikeyd165 > /dev/null; then
  echo "Joystick and buttons: driver running" >> $LOG
else
  echo "Joystick and buttons: DRIVER NOT RUNNING" >> $LOG
fi
sed -i "s/^video_rotation = .*/video_rotation = \"$(((4 - ROTATE) % 4))\"/" $SHARE/retroarch.cfg

# ---- helpers in the background, while the screen says LOADING

make_menu() {
  python3 $KIT/cab_sync.py >> $SYNC_LOG 2>&1
}

# The menu wants a 4-way joystick, unless the settings say it is always 8-way.
set_stick() {
  local way=4
  [ "$(head -c1 $SHARE/cab-stick.txt 2> /dev/null)" = 8 ] && way=8
  sudo python3 $KIT/servostik.py $way && echo $way > $MEMORY/cab-way
}

# is_off FILE: is a feature switched off, or was it never set? The first number in its settings says so.
is_off() {
  case "$(cut -c1-2 "$1" 2> /dev/null)" in
    "" | "0 ") return 0 ;;
    *) return 1 ;;
  esac
}

start_clips() {
  case "$(cut -c1-2 $SHARE/cab-attract.txt 2> /dev/null)$(cut -c1-2 $SHARE/cab-music.txt 2> /dev/null)" in
    "" | "0 " | "0 0 ") ;;
    *) (setsid nice -n 15 python3 $KIT/clips.py < /dev/null >> $LOG 2>&1 &) ;;
  esac
}

# With a USB stick in, the games on it come first and the menu is made after that.
stick=
ls /dev/sd? > /dev/null 2>&1 && stick=1
: > $SYNC_LOG
if [ -z "$stick" ]; then
  make_menu &
fi
set_stick >> $SYNC_LOG 2>&1 &

# The menu's sounds, as loud as they are set.
python3 $KIT/sounds.py >> $LOG 2>&1
# Automatic updates: the key this cabinet reads them with.
(python3 $KIT/online.py key >> $LOG 2>&1 &)
# Gets the cabinet back on Wi-Fi after a drop.
pkill -f "$KIT/net.py watch"
(setsid nice python3 $KIT/net.py watch < /dev/null >> $LOG 2>&1 &)

rm -f $MEMORY/cab-{play,again,config-game,once,version,at,eye,update-now,menu-did-it,settings-open,attract-open} \
  $MEMORY/cab-attract-open-broken

# Clips for attract mode and the game sound.
pkill -f $KIT/clips.py
start_clips

# The volume, and the shortcuts with 1P Start and the stick.
pkill -f $KIT/keep.sh
pkill -f $KIT/volume.py
sudo pkill -f $KIT/web.py
if [ -f $KIT/volume.py ]; then
  (setsid bash $KIT/keep.sh volume < /dev/null >> $LOG 2>&1 &)
else
  amixer -q -M set Headphone 40% unmute 2> /dev/null
fi

# ---- questions before the menu

# Button setup: the first time, or whenever 1P Start is held while this shows.
say "REPLAYMACHINE" "LOADING" "teal:HOLD {S} TO" "teal:SET UP THE BUTTONS"
if [ "$(wc -w < $SHARE/cab-buttons.txt 2> /dev/null)" != 4 ] || python3 $KIT/buttons.py held 2>> $LOG; then
  sleep 1
  if [ -f $KIT/driver.sh ]; then
    bash $KIT/driver.sh setup $ROTATE >> $LOG 2>&1
  else
    python3 $KIT/buttons.py ask $ROTATE $SHARE/cab-buttons.txt >> $LOG 2>&1
    driver
  fi
fi

if [ -n "$stick" ]; then
  say "REPLAYMACHINE" "LOADING"
  bash $KIT/usb_roms.sh $ROTATE >> $LOG 2>&1
  say "REPLAYMACHINE" "LOADING"
  make_menu
fi

# For the list of games and the joystick.
wait
cat $SYNC_LOG >> $LOG
echo "Ready for the menu after $(cut -d. -f1 /proc/uptime) seconds. Network: $(hostname -I)" >> $LOG
if ! compgen -G "/home/pi/RetroPie/roms/arcade/*zip*" > /dev/null; then
  say "NO GAMES YET" "PUT CAB-ROMS ON A" "USB STICK, PLUG IT IN" "AND RESTART" "teal:$(hostname -I)"
  sleep 12
fi

# ---- the menu, for as long as the cabinet is on

export ES_XSCALE=$((DOTS / 320)) TTY=1
# How often in a row the menu stopped right after its start.
quick=0
QUICK_SECONDS=12
MOST_QUICK=4

# Button pictures around the games, if something changed.
(setsid nice python3 $KIT/controls.py frames < /dev/null >> $LOG 2>&1 &)
# All games, or just the favorites (Settings > Game Menu).
python3 $KIT/simple.py start 2>> $LOG

# Is something waiting that has to happen before the menu comes back? The start of the loop does it.
has_request() {
  [ -f $MEMORY/cab-update-now ] || [ -s $MEMORY/cab-play ] || [ -s $MEMORY/cab-config-game ] ||
    [ -f $MEMORY/cab-again ]
}

is_simple() {
  [ "$(cat $MEMORY/cab-mode 2> /dev/null)" = simple ]
}

# fresh.py saw an update in the share.
restart_for_update() {
  say "UPDATE FOUND" "" "teal:RESTARTING"
  echo "Restarting for an update" >> $LOG
  sync
  sudo reboot
  sleep 60
  rm -f $MEMORY/cab-update-now
}

# The page for phones at home.
keep_phone_page() {
  if [ "$(head -c1 $SHARE/cab-phone.txt 2> /dev/null)" = 0 ]; then
    pkill -f "$KIT/keep.sh web"
    sudo pkill -f $KIT/web.py
  elif ! pgrep -f "$KIT/keep.sh web" > /dev/null; then
    (setsid bash $KIT/keep.sh web "sudo -n" < /dev/null >> $LOG 2>&1 &)
  fi
}

# The sound of the game you rest on.
keep_music() {
  if is_off $SHARE/cab-music.txt; then
    pkill -f $KIT/music.py
  elif ! pgrep -f $KIT/music.py > /dev/null; then
    (setsid nice -n 5 python3 $KIT/music.py < /dev/null >> $LOG 2>&1 &)
  fi
}

open_settings() {
  python3 $KIT/settings.py $ROTATE 2>> $LOG
  rm -f $MEMORY/cab-settings-open
}

open_attract_mode() {
  python3 $KIT/attract.py $ROTATE 2>> $LOG
  bash $KIT/loud.sh menu
  rm -f $MEMORY/cab-attract-open
}

# The features of one game: 1P Start + play in the menu.
configure_game() {
  local game
  game=$(head -1 $MEMORY/cab-config-game)
  rm -f $MEMORY/cab-config-game
  echo "$game" > $MEMORY/cab-at
  python3 $KIT/gameset.py page $ROTATE "$game" 2>> $LOG
  [ -s $MEMORY/cab-play ] || say "REPLAYMACHINE" "LOADING"
}

play_game() {
  local game
  game=$(head -1 $MEMORY/cab-play)
  rm -f $MEMORY/cab-play
  say "REPLAYMACHINE" "LOADING"
  if [ -e "$game" ]; then
    echo "Started from the phone: $game" >> $LOG
    bash $KIT/play.sh "$game"
  fi
}

run_favorites_menu() {
  local code
  python3 $KIT/simple.py $ROTATE 2>> $LOG
  code=$?
  echo "Favorites menu stopped with code $code after $((SECONDS - started)) seconds" >> $LOG
  has_request && return
  if [ -f $MEMORY/cab-settings-open ]; then
    open_settings
  elif [ -f $MEMORY/cab-attract-open ]; then
    open_attract_mode
  elif [ $code != 0 ] || is_simple; then
    # No favorites, or it had a problem: the full menu.
    echo full > $MEMORY/cab-mode
  fi
  is_simple || say "REPLAYMACHINE" "LOADING"
}

run_full_menu() {
  local code
  # Details and hints at the top or the bottom, brightness.
  python3 $KIT/look.py 2>> $LOG
  /opt/retropie/supplementary/emulationstation/emulationstation.sh --resolution 320 240 --screensize 240 320 \
    --screenrotate $ROTATE --no-splash 2>> $LOG
  code=$?
  echo "Menu stopped with code $code after $((SECONDS - started)) seconds" >> $LOG
  clear
  if [ -f $MEMORY/cab-menu-did-it ]; then
    rm -f $MEMORY/cab-menu-did-it
    echo "The menu opened that itself, volume.py did not" >> $LOG
  fi
}

# The menu stopped by itself, and nobody asked for it. If that keeps happening, somebody has to look at the logs.
menu_stopped() {
  bash $KIT/savelogs.sh quit > /dev/null 2>&1
  if [ $((SECONDS - started)) -lt $QUICK_SECONDS ]; then
    quick=$((quick + 1))
  else
    quick=0
  fi
  if [ $quick -ge $MOST_QUICK ]; then
    say "MENU PROBLEM" "THE REASON IS SAVED ON" "THE USB STICK" "teal:FOLDER CAB-LOGS"
    sleep 600
    quick=0
  fi
  say "REPLAYMACHINE" "LOADING"
}

while :; do
  started=$SECONDS
  if [ -f $MEMORY/cab-update-now ]; then
    restart_for_update
  fi
  keep_phone_page
  # Asked for from the phone while something else was on.
  if [ -f $MEMORY/cab-settings-open ]; then
    open_settings
    quick=0
    say "REPLAYMACHINE" "LOADING"
  fi
  # Something changed from the phone.
  if [ -f $MEMORY/cab-again ]; then
    if grep -q games $MEMORY/cab-again; then
      say "REPLAYMACHINE" "NEW GAMES"
      make_menu
    fi
    rm -f $MEMORY/cab-again
    quick=0
    say "REPLAYMACHINE" "LOADING"
  fi
  if [ -s $MEMORY/cab-config-game ]; then
    configure_game
    quick=0
  fi
  if [ -s $MEMORY/cab-play ]; then
    play_game
    quick=0
    continue
  fi
  keep_music
  if is_simple; then
    run_favorites_menu
    continue
  fi

  run_full_menu
  has_request && continue
  if [ -f $MEMORY/cab-settings-open ]; then
    open_settings
  elif [ -f $MEMORY/cab-attract-open ]; then
    # Nobody was there for a while.
    open_attract_mode
  elif ! is_simple; then
    menu_stopped
    continue
  fi
  # The settings, attract mode, or 1P Start + up for the favorites: no problem of the menu.
  quick=0
  say "REPLAYMACHINE" "LOADING"
done
