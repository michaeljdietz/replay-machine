"""Where everything is on the cabinet.

Every place can be moved with an environment variable. The tests use that to run the programs in a folder of their own.
"""
import os

KIT = os.path.dirname(os.path.abspath(__file__))


def _place(variable, usual):
    return os.environ.get(variable, usual)


# The network folder "all": settings, updates, logs. It survives every update.
SHARE = _place('CAB_BURN', '/opt/retropie/configs/all')
SETTINGS = _place('CAB_SETTINGS', SHARE + '/cab-settings.txt')
# How loud the games are. The menu has a file of its own next to it.
VOLUME_FILE = _place('CAB_VOL', SHARE + '/cab-volume.txt')
# The owner's pictures of games, for the burn-in fix.
BURN_PICTURES = _place('CAB_SHOTS', SHARE + '/burn-in')

HOME = _place('CAB_HOME', '/home/pi')
MENU = _place('CAB_MENU', '/home/pi/cabmenu')
ROMS = _place('CAB_ROMS', '/home/pi/RetroPie/roms/arcade')
BIOS = _place('CAB_BIOS', os.path.expanduser('~pi') + '/RetroPie/BIOS')
CLIPS = _place('CAB_CLIPS', '/home/pi/cabclips')
# Lists of the pictures that can be fetched.
PICTURE_LISTS = _place('CAB_LISTS', HOME + '/.cab-shots')
# Not in the network folder: the PIN protects the settings.
PIN_FILE = _place('CAB_LOCK', '/home/pi/cab-lock.txt')

# Memory only: gone after a restart.
SHM = _place('CAB_SHM', '/dev/shm')
# Which menu runs: 'full', or 'simple' with only the favorites.
MENU_MODE = _place('CAB_MODE', SHM + '/cab-mode')
# There while attract mode is wanted or runs.
ATTRACT_FLAG = _place('CAB_ATFLAG', SHM + '/cab-attract-open')
# There from the shortcut until the settings are closed.
SETTINGS_OPEN = SHM + '/cab-settings-open'
# The menu's sounds, as loud as they are set.
MENU_SOUNDS = _place('CAB_SND', SHM + '/cab-snd')

# RetroPie, its menu program and RetroArch.
ARCADE_CONFIGS = _place('CAB_ARCADE', '/opt/retropie/configs/arcade')
EMULATORS = _place('CAB_EMU', '/opt/retropie/configs/arcade/emulators.cfg')
EMULATIONSTATION = _place('CAB_ESDIR', SHARE + '/emulationstation')
EMULATIONSTATION_SETTINGS = _place('CAB_ESSET', SHARE + '/emulationstation/es_settings.cfg')
RETROARCH = _place('CAB_RA_BIN', '/opt/retropie/emulators/retroarch/bin/retroarch')
RETROARCH_CONFIGS = _place('CAB_RACFG', SHARE + '/retroarch/config')
RETROARCH_SETTINGS = _place('CAB_RA', SHARE + '/retroarch.cfg')
RETROARCH_ARCADE_SETTINGS = _place('CAB_RA_CFG', '/opt/retropie/configs/arcade/retroarch.cfg')
RETROARCH_PORT = int(_place('CAB_RAPORT', '55355'))
RUNCOMMAND_SETTINGS = _place('CAB_RC', SHARE + '/runcommand.cfg')

# The system: buttons, network, screen.
INPUT_DEVICES = _place('CAB_EV', '/dev/input/event*')
ETC = _place('CAB_ETC', '/etc')
DHCP_CONFIG = _place('CAB_DHCP', '/etc/dhcpcd.conf')
RESOLV_CONF = _place('CAB_RESOLV', '/etc/resolv.conf')
FRAMEBUFFER = _place('CAB_FB', '/dev/fb0')
FRAMEBUFFER_INFO = _place('CAB_FBINFO', '/sys/class/graphics/fb0')


def font_file():
    """The small letters. A cabinet can have letters of its own."""
    own = KIT + '/font-own.json'
    return own if os.path.exists(own) else KIT + '/font.json'
