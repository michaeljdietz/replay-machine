#!/usr/bin/env python3
"""Wi-Fi, address and the cabinet's name.

A change is only kept once it is proven to work, otherwise everything goes back to how it was.
net.py watch = runs in the background and gets the cabinet back on Wi-Fi when it drops off and doesn't come back.
"""
import collections
import hashlib
import ipaddress
import os
import re
import socket
import struct
import subprocess
import sys
import time

from files import read_text
from paths import DHCP_CONFIG, ETC, RESOLV_CONF, SETTINGS_OPEN

INTERFACE = os.environ.get('CAB_IF', 'wlan0')

CONNECTED = 'COMPLETED'
CONNECTING = ('ASSOCIATING', 'ASSOCIATED', '4WAY_HANDSHAKE', 'GROUP_HANDSHAKE', 'AUTHENTICATING')
SCAN_SECONDS = 4
BARS = ((-55, 4), (-67, 3), (-78, 2))  # stronger than so many dBm = so many bars

# Our own lines in the settings of the DHCP client.
BEGIN, END = '# cab address begin', '# cab address end'

LONGEST_NAME = 15  # what the network neighborhood of Windows can show

RESTART_SECONDS = 40
WATCH_PAUSE = 30
RECONNECT_AFTER = 60
RESTART_AFTER, RESTART_EVERY = 300, 900

# number = how wpa_supplicant calls it, name = bytes, as in all of this file: a network name can be anything
Network = collections.namedtuple('Network', 'number name flags')

# address = with its size, like 192.0.2.20/24. '' and [] where there is none
Address = collections.namedtuple('Address', 'address router dns')
AUTOMATIC = Address('', '', [])


def _run(command, seconds=12, data=None):
    """(exit code, what it printed)"""
    try:
        done = subprocess.run(command, input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=seconds)
    except (OSError, subprocess.SubprocessError):
        return 1, ''
    return done.returncode, done.stdout.decode('utf-8', 'ignore').strip()


def _wifi(*command):
    """Asks wpa_supplicant, which does the Wi-Fi."""
    return _run(['sudo', 'wpa_cli', '-i', INTERFACE] + list(command))[1]


# ---- networks

def _name_bytes(printed):
    r"""A network name the way wpa_cli prints it (\xNN, \" and so on) as its real bytes."""
    special = {'n': b'\n', 'r': b'\r', 't': b'\t', 'e': b'\x1b'}
    name = bytearray()
    i = 0
    while i < len(printed):
        escaped = printed[i + 1:i + 2] if printed[i] == '\\' else ''
        if escaped == 'x' and re.match('[0-9a-fA-F]{2}', printed[i + 2:i + 4]):
            name.append(int(printed[i + 2:i + 4], 16))
            i += 4
        elif escaped:
            name += special.get(escaped, escaped.encode())
            i += 2
        else:
            name += printed[i].encode()
            i += 1
    return bytes(name)


def _status():
    """What wpa_supplicant says about the connection: wpa_state, ssid, ip_address and more. {} if there is no Wi-Fi."""
    return dict(line.split('=', 1) for line in _wifi('status').split('\n') if '=' in line)


def _is_usable(address):
    """An address that starts with 169.254 is one the cabinet gave itself, because nobody else did."""
    return bool(address) and not address.startswith('169.254.')


def current():
    """The name of the network it is on, or None."""
    status = _status()
    return _name_bytes(status['ssid']) if status.get('wpa_state') == CONNECTED and 'ssid' in status else None


def known():
    """The remembered networks, as [Network]."""
    networks = []
    for line in _wifi('list_networks').split('\n'):
        fields = line.split('\t')  # number, name, access point, flags
        if len(fields) > 1 and fields[0].isdigit():
            networks.append(Network(fields[0], _name_bytes(fields[1]), fields[3] if len(fields) > 3 else ''))
    return networks


def _kind(flags):
    if 'PSK' in flags:
        return 'psk'
    if 'SAE' in flags or 'OWE' in flags:
        return 'new'
    if 'EAP' in flags or 'WEP' in flags:
        return 'no'
    return 'open'


def scan():
    """The networks around: [(name, strength 1-4, kind)], strongest first.

    kind: 'psk' with a password, open, new = only the newest kind of password, no = for companies, or very old kinds.
    The last two don't work on this cabinet.
    """
    _wifi('scan')
    time.sleep(SCAN_SECONDS)
    best = {}
    for line in _wifi('scan_results').split('\n'):
        fields = line.split('\t')  # access point, frequency, signal, flags, name
        if len(fields) < 5 or not re.match(r'-?\d+$', fields[2]):
            continue
        name, signal = _name_bytes(fields[4]), int(fields[2])
        if name.strip(b'\0') and (name not in best or signal > best[name][0]):
            best[name] = signal, _kind(fields[3])
    strongest_first = sorted(best.items(), key=lambda item: -item[1][0])
    return [(name, next((bars for above, bars in BARS if signal > above), 1), kind)
            for name, (signal, kind) in strongest_first]


def _wait_for(name, number=None, seconds=40):
    """'' = on this network, with an address, for three seconds in a row. Otherwise what went wrong.

    With the network's number it also notices when the password is refused.
    """
    good = 0
    tried = linked = False
    began = time.time()
    while time.time() < began + seconds:
        status = _status()
        state = status.get('wpa_state', '')
        on_it = state == CONNECTED and _name_bytes(status.get('ssid', '')) == name
        good = good + 1 if on_it and _is_usable(status.get('ip_address')) else 0
        if good >= 3:
            return ''
        linked = linked or on_it
        tried = tried or state in CONNECTING
        if number and any(network.number == number and 'TEMP-DISABLED' in network.flags for network in known()):
            return 'password'
        if not (tried or linked) and time.time() > began + 25:
            return 'missing'
        time.sleep(1)
    return 'address' if linked else 'password' if tried else 'missing'


def _go_back(name):
    """Returns to the network it was on. None = it wasn't on any."""
    numbers = [network.number for network in known() if network.name == name]
    if numbers:
        _wifi('select_network', numbers[-1])
    _wifi('enable_network', 'all')
    if not numbers:
        _wifi('reassociate')
    if name:
        _wait_for(name, seconds=30)


def _highest_priority():
    priorities = [_wifi('get_network', network.number, 'priority') for network in known()]
    return max([int(priority) for priority in priorities if priority.isdigit()] or [0])


def _new_network_options(name, password):
    options = [('ssid', name.hex()), ('scan_ssid', '1')]
    if not password:
        return options + [('key_mgmt', 'NONE')]
    # The scrambled form of the password: any character works, and the password itself is not stored on the card.
    return options + [('psk', hashlib.pbkdf2_hmac('sha1', password.encode(), name, 4096, 32).hex())]


def _connect(name, number, options):
    """Sets the options, goes to the network and remembers it. '' or what went wrong"""
    if not all(_wifi('set_network', number, *option) == 'OK' for option in options):
        return 'off'
    _wifi('select_network', number)
    problem = _wait_for(name, number)
    if not problem:
        for network in known():
            if network.name == name and network.number != number:  # an older password of the same network
                _wifi('remove_network', network.number)
        _wifi('enable_network', 'all')
        _wifi('save_config')
    return problem


def join(name, password=None, saved=None):
    """'' = on the new network and it is remembered, else 'password', 'missing', 'address' or 'off' (no Wi-Fi).

    saved = the number of a network it already knows.
    """
    old_name, old_address = current(), fixed_address()
    leaves_address = bool(old_address.address) and old_name != name
    if leaves_address:  # a fixed address belongs to the old network
        if not _write_address(None):
            return 'off'
        _restart_network()
        _wait_for(old_name, seconds=30)
    number = saved or _wifi('add_network').split('\n')[-1]
    if not number.isdigit():
        return 'off'
    options = [('priority', str(_highest_priority() + 1))]
    if saved:
        old_priority = _wifi('get_network', number, 'priority')
    else:
        options += _new_network_options(name, password)
    problem = _connect(name, number, options)
    if not problem:
        return ''
    if not saved:
        _wifi('remove_network', number)
    elif old_priority.isdigit():
        _wifi('set_network', number, 'priority', old_priority)
    if leaves_address:
        _write_address(old_address)
        _restart_network()
    _go_back(old_name)
    return problem


def forget(name):
    for network in known():
        if network.name == name:
            _wifi('remove_network', network.number)
    return _wifi('save_config') == 'OK'


# ---- address: from the router (the usual way) or fixed

def fixed_address():
    """The Address as set on the cabinet. Empty = whatever the router says."""
    text = read_text(DHCP_CONFIG)
    text = text[text.index(BEGIN):text.index(END)] if BEGIN in text and END in text else ''

    def value(key):
        found = re.search(r'(?m)^static %s=(.*)$' % key, text)
        return found[1].strip() if found else ''

    return Address(value('ip_address'), value('routers'), value('domain_name_servers').split())


def _write_address(new):
    """Sets a fixed Address, or None for the router's. False if it can't be saved."""
    try:
        with open(DHCP_CONFIG) as file:
            text = file.read()
    except OSError:
        return False
    if BEGIN in text and END in text:
        text = text[:text.index(BEGIN)] + text[text.index(END) + len(END):].lstrip('\n')
    text = text.rstrip('\n') + '\n'
    address, router, dns = new or AUTOMATIC
    if address or dns:
        lines = [BEGIN, 'interface ' + INTERFACE]
        if address:
            lines += ['static ip_address=' + address, 'static routers=' + router]
        lines += ['static domain_name_servers=' + ' '.join(dns or [router]), END]
        text += '\n'.join(lines) + '\n'
    temporary = DHCP_CONFIG + '.new'
    return (_run(['sudo', 'tee', temporary], data=text.encode())[0] == 0
            and _run(['sudo', 'mv', temporary, DHCP_CONFIG])[0] == 0)


def _restart_network():
    _run(['sudo', 'systemctl', 'restart', 'dhcpcd'], RESTART_SECONDS)


def address_in_use():
    """The Address the cabinet has right now."""
    address = re.search(r'inet (\S+)', _run(['ip', '-4', '-o', 'addr', 'show', 'dev', INTERFACE, 'scope', 'global'])[1])
    router = re.search(r'default via (\S+)', _run(['ip', '-4', 'route', 'show', 'dev', INTERFACE])[1])
    dns = re.findall(r'(?m)^nameserver (\d+\.\d+\.\d+\.\d+)', read_text(RESOLV_CONF))
    return Address(address[1] if address else '', router[1] if router else '', dns)


def _without_size(address):
    return address.split('/')[0]


def _is_there(ip):
    """Is a device at this address? It can ignore a ping, but not the question who owns the address."""
    if _run(['ping', '-c', '2', '-i', '0.3', '-W', '1', ip], 6)[0] == 0:
        return True
    return re.search(r'lladdr \S+ (?!.*FAILED)', _run(['ip', '-4', 'neigh', 'show', ip])[1]) is not None


def _name_server_answers(ip):
    """Any answer counts, even that there is no such name."""
    number, recursive, questions, host_address, internet = 4242, 0x100, 1, 1, 1
    question = (struct.pack('>HHHHHH', number, recursive, questions, 0, 0, 0)
                + b'\x0braspberrypi\x03org\0' + struct.pack('>HH', host_address, internet))
    for _ in range(2):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as server:
            server.settimeout(2.5)
            try:
                server.sendto(question, (ip, 53))
                return server.recv(512)[:2] == question[:2]
            except OSError:
                pass  # no answer in time: ask once more
    return False


def _is_ip(text):
    return bool(re.match(r'\d{1,3}(\.\d{1,3}){3}$', text)) and all(int(number) < 256 for number in text.split('.'))


def _is_for_one_device(interface):
    """Not the network itself, not everybody on it, and none of the special ranges."""
    ip, network = interface.ip, interface.network
    return not (ip in (network.network_address, network.broadcast_address) or ip.is_loopback or ip.is_multicast
                or ip.is_link_local or int(ip) >> 24 == 0)


def check_address(address, router, dns):
    """'' or what is wrong with these numbers"""
    if address:
        if not _is_ip(_without_size(address)):
            return 'THE ADDRESS IS NOT RIGHT'
        try:
            interface = ipaddress.ip_interface(address)
        except ValueError:
            return 'THE MASK IS NOT RIGHT'
        if not 8 <= interface.network.prefixlen <= 30:
            return 'THE MASK IS NOT RIGHT'
        if not _is_for_one_device(interface):
            return "THAT ADDRESS CAN'T BE USED"
        if not _is_ip(router):
            return "THE ROUTER'S ADDRESS IS NOT RIGHT"
        if ipaddress.ip_address(router) not in interface.network:
            return 'THE ROUTER IS ON ANOTHER NETWORK'
        if ipaddress.ip_address(router) == interface.ip:
            return "THAT IS THE ROUTER'S OWN ADDRESS"
    return '' if all(map(_is_ip, dns)) else 'A DNS ADDRESS IS NOT RIGHT'


def _try_address(address, dns, network):
    """'' = everything works with the new settings, or what doesn't"""
    if _wait_for(network, seconds=45):
        return 'NO CONNECTION THAT WAY'
    now = address_in_use()
    if address and _without_size(now.address) != _without_size(address):
        return 'THE ADDRESS WAS NOT TAKEN'
    if not now.router or not (_is_there(now.router) or _is_there(now.router)):
        return 'THE ROUTER DOES NOT ANSWER'
    if dns and not any(map(_name_server_answers, dns)):
        return 'THE DNS DOES NOT ANSWER'
    return ''


def set_address(address, router, dns):
    """Uses these numbers, or the router's for the empty ones.

    '' = works and is kept. Otherwise what went wrong, and the old ones are back.
    """
    problem = check_address(address, router, dns)
    if problem:
        return problem
    old, network = fixed_address(), current()
    if not network:
        return 'JOIN A WI-FI NETWORK FIRST'
    ip = _without_size(address)
    if ip and ip != _without_size(address_in_use().address) and _is_there(ip):
        return 'ANOTHER DEVICE HAS THAT ADDRESS'
    if not _write_address((address, router, dns)):
        return 'COULD NOT BE SAVED'
    _restart_network()
    problem = _try_address(address, dns, network)
    if problem:
        _write_address(old)
        _restart_network()
        _wait_for(network, seconds=45)
    return problem


# ---- the cabinet's name

def cab_name():
    return socket.gethostname()


def clean_name(name):
    """The name as a network allows it: small letters, digits and single dashes. '' if nothing is left"""
    name = re.sub(r'[^a-z0-9-]', '-', name.lower())
    return re.sub(r'-+', '-', name).strip('-')[:LONGEST_NAME].strip('-')


def rename(name):
    """The name the network sees. The old one stays known to the cabinet itself, so nothing on it is confused."""
    name, old = clean_name(name), cab_name()
    if not name:
        return False
    try:
        with open(ETC + '/hosts') as file:
            lines = file.read().rstrip('\n').split('\n')
    except OSError:
        return False
    lines = [line for line in lines if not line.startswith('127.0.1.1')]
    lines.append('127.0.1.1\t' + (name if name == old else name + ' ' + old))
    for path, text in ((ETC + '/hosts', '\n'.join(lines) + '\n'), (ETC + '/hostname', name + '\n')):
        if _run(['sudo', 'tee', path], data=text.encode())[0] != 0:
            return False
    worked = _run(['sudo', 'hostname', name])[0] == 0
    _run(['sudo', 'systemctl', 'try-restart', 'avahi-daemon', 'nmbd', 'smbd'], RESTART_SECONDS)
    _run(['sudo', 'dhcpcd', '-n', INTERFACE], 20)  # tells the router
    return worked


# Old names, until every caller is changed.
now = address_in_use
fixed = fixed_address
check = check_address
address = set_address
name = cab_name
clean = clean_name


# ---- keeps it connected

class Watcher:
    """check() every half minute gets the cabinet back on Wi-Fi."""

    def __init__(self):
        self.connected = None  # None = not known yet
        self.down_since = None
        self.last_restart = 0

    def check(self):
        if os.path.exists(SETTINGS_OPEN):  # somebody may be changing the network
            self.down_since = None
            return
        now = time.time()
        status = _status()
        if not status:  # no Wi-Fi at all
            self.down_since = None
        elif status.get('wpa_state') == CONNECTED and _is_usable(status.get('ip_address')):
            self._is_up(status)
        else:
            self._is_down(status, now)

    def _is_up(self, status):
        if not self.connected:
            # Its power saving makes connections slow, and drop.
            _run(['sudo', 'iw', 'dev', INTERFACE, 'set', 'power_save', 'off'])
            print('Wi-Fi: connected, address', status['ip_address'], flush=True)
        self.connected = True
        self.down_since = None

    def _is_down(self, status, now):
        if self.connected:
            print('Wi-Fi: dropped,', status.get('wpa_state'), flush=True)
        self.connected = False
        self.down_since = self.down_since or now
        if now - self.down_since > RESTART_AFTER and now - self.last_restart > RESTART_EVERY:
            self.last_restart = now
            print('Wi-Fi: starting it again', flush=True)
            _restart_network()
        elif now - self.down_since > RECONNECT_AFTER:
            _wifi('enable_network', 'all')
            _wifi('reassociate')


def main():
    if sys.argv[1:] != ['watch']:
        sys.exit('net.py watch')
    watcher = Watcher()
    while True:
        watcher.check()
        time.sleep(WATCH_PAUSE)


if __name__ == '__main__':
    main()
