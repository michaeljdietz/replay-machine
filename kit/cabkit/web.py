#!/usr/bin/env python3
"""The cabinet on a phone or computer at home: a page with the live picture and sound, the controls and the games.

    web.py          the server for the page
    web.py forget   forgets the PIN

It is only for addresses at home, with a PIN that is chosen on the first visit. The PIN crosses the network as plain
text, and the page says so. Forgot it: make a folder cab-forget-web-pin in the network folder "all" and switch the
cabinet off and on.

This file is the server: who may come in, and which question goes where. The rest:

    web_cab.py       what is running, the live picture and sound, who watches
    web_keyboard.py  the buttons of the page as a second keyboard
    web_settings.py  the settings
    web_library.py   games, categories and their pictures
    web_uploads.py   files from the phone
    web/             the page itself
"""
import base64
import faulthandler
import hashlib
import hmac
import ipaddress
import json
import os
import pwd
import re
import signal
import socket
import struct
import subprocess
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn

import files
import library
import web_uploads
from paths import KIT
from web_cab import Cab, Viewer
from web_common import log
from web_library import Catalog, picture_file
from web_settings import SettingsProgram

FILE = os.environ.get('CAB_WEBFILE', '/home/pi/cab-web.txt')  # the PIN, but only its hash
PIN_VERSION = 1  # a password from an older version doesn't count: the next phone picks a PIN
HASH_ROUNDS = 60000

PORT = int(os.environ.get('CAB_PORT', '80'))
SECOND_PORT = 8080
USER = 'pi'
STUCK = 40  # seconds the start may take
PHONE_IS_GONE = 4  # seconds without a message: the page says something every second

SMALL_REQUEST, BIG_REQUEST = 4096, 600000  # bytes
MOST_MESSAGE = 4096
WEB_SOCKET_ID = '258EAFA5-E914-47DA-95CA-C5AB0DC85B11'  # the same for every server, see RFC 6455
TEXT_FRAME, CLOSE_FRAME = 1, 8

TYPES = {
    'html': 'text/html; charset=utf-8',
    'css': 'text/css; charset=utf-8',
    'js': 'text/javascript',
    'png': 'image/png',
    'ttf': 'font/ttf',
    'json': 'application/json',
}
WEEK = 'max-age=604800'
# The files anybody at home may have: address: (file, kind, may the phone keep it). Nothing else is ever served by name.
STATIC = {
    '/': ('/web/index.html', 'html', False),
    '/app.css': ('/web/app.css', 'css', False),
    '/app.js': ('/web/app.js', 'js', False),
    '/library.js': ('/web/library.js', 'js', False),
    '/jsmpeg.js': ('/web/jsmpeg.min.js', 'js', True),
    '/font.ttf': ('/theme/art/PressStart2P.ttf', 'ttf', True),
}
HOME_NAME = re.compile(
    r'^(\d+\.\d+\.\d+\.\d+|[\w-]+(\.(local|lan|home|localdomain|fritz\.box))?)(:\d+)?$', re.I)


# ---- the four-digit PIN. The cookie is made from a secret that changes with the PIN

def load():
    """The salt, hash and secret of the PIN. None = there is no PIN yet."""
    pin = files.read_json(FILE)
    if not isinstance(pin, dict) or pin.get('pin') != PIN_VERSION:
        return None
    if not all(isinstance(pin.get(key), str) and pin[key] for key in ('salt', 'hash', 'secret')):
        return None
    return pin


def choose(pin):
    """Saves a new PIN. Every phone has to sign in again."""
    salt = os.urandom(16).hex()
    data = {'pin': PIN_VERSION, 'salt': salt, 'hash': _hash(salt, pin), 'secret': os.urandom(32).hex()}
    # Nobody else may read it, not even for a moment, so files.write_json won't do.
    descriptor = os.open(FILE + '.new', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, 'w') as file:
        json.dump(data, file)
    os.replace(FILE + '.new', FILE)


def forget():
    if os.path.exists(FILE):
        os.remove(FILE)


def _hash(salt, pin):
    return hashlib.pbkdf2_hmac('sha256', pin.encode(), bytes.fromhex(salt), HASH_ROUNDS).hex()


def _token():
    """What the cookie of a phone that knows the PIN has to be."""
    pin = load()
    return hmac.new(bytes.fromhex(pin['secret']), b'cab page', hashlib.sha256).hexdigest() if pin else None


class PinGuard:
    """Wrong PINs cost time, for everybody: five quick ones, then one a minute, after ten one every ten minutes."""

    def __init__(self):
        self._lock = threading.Lock()
        self._wrong = 0
        self._last_try = 0.

    def pause(self):
        """Seconds between two tries."""
        if self._wrong < 5:
            return 0
        return 60 if self._wrong < 10 else 600

    def check(self, pin):
        """True or False. None = it is too early for another try."""
        with self._lock:
            now = time.monotonic()
            if now - self._last_try < self.pause():
                return None
            saved = load()
            is_right = bool(saved) and hmac.compare_digest(_hash(saved['salt'], pin), saved['hash'])
            self._wrong = 0 if is_right else self._wrong + 1
            self._last_try = now
            return is_right

    def choose_first(self, pin):
        """The first visitor chooses the PIN. True = that was now."""
        with self._lock:
            if load() is not None:
                return False
            choose(pin)
            self._wrong = 0
            return True


# ---- the server

class Server(ThreadingMixIn, HTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 32

    def prepare(self):
        """Everything behind the page. After the port is taken, so a second server ends before it touches anything."""
        self.guard = PinGuard()
        self.cab = Cab()
        self.settings = SettingsProgram('3' if self.cab.upright else '1')
        self.catalog = Catalog(self.settings, self.cab)


class Page(BaseHTTPRequestHandler):
    """One question from a browser."""

    protocol_version = 'HTTP/1.1'
    server_version = 'Cab'
    sys_version = ''
    timeout = 30

    def log_message(self, *args):
        """Not every single question belongs in the log."""

    # ---- who may ask

    def _is_at_home(self):
        """No other web site can use the page through somebody's browser: host and origin must be this page too."""
        try:
            address = ipaddress.ip_address(self.client_address[0])
        except ValueError:
            return False
        origin = self.headers.get('Origin')
        host = self.headers.get('Host', '')
        return ((address.is_private or address.is_loopback) and bool(HOME_NAME.match(host))
                and (not origin or origin.split('://')[-1] == host))

    def _knows_pin(self):
        token = _token()
        cookie = re.search(r'(?:^|; )cab=([0-9a-f]{64})', self.headers.get('Cookie', ''))
        return bool(token and cookie and hmac.compare_digest(cookie[1], token))

    # ---- answers

    def _reply(self, code, data, kind='json', keep=False, headers=()):
        """data: bytes, or anything that can be JSON. keep = the browser may use it again for a week."""
        data = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(code)
        self.send_header('Content-Type', TYPES[kind])
        self.send_header('Content-Length', str(len(data)))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Cache-Control', WEEK if keep else 'no-store')
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def _refuse(self, code, reason):
        self._reply(code, {'no': reason})

    # ---- questions

    def do_GET(self):
        if not self._is_at_home():
            self._refuse(403, 'only at home')
            return
        path = self.path.split('?')[0]
        if path in STATIC:
            file, kind, keep = STATIC[path]
            self._reply(200, files.read_bytes(KIT + file), kind, keep)
        elif path == '/me':
            self._reply(200, {'first': load() is None, 'ok': self._knows_pin()})
        elif not self._knows_pin():
            self._refuse(401, 'PIN')
        elif path == '/ws':
            self._talk()
        else:
            self._get_data(path)

    def _get_data(self, path):
        server = self.server
        if path == '/settings':
            self._reply(200, server.settings.ask(do='all'))
        elif path == '/pictures':
            self._reply(200, web_uploads.screenshots())
        elif path == '/games':
            self._reply(200, [{key: value for key, value in game.items() if key != 'p'} for game in server.cab.games()])
        elif path == '/library':
            self._reply(200, server.catalog.overview())
        elif re.match(r'^/setup/[a-z0-9_-]{1,40}$', path):
            self._reply(200, server.catalog.setup({'do': 'setup', 'x': path[len('/setup/'):]}))
        else:
            self._get_picture(path)

    def _get_picture(self, path):
        screenshot = re.match(r'^/picture/(.*)$', path)
        found = re.match(r'^/found/([^/]+)$', path)
        picture = re.match(r'^/(logo|shot|tile|cat)/([\w-]+(?:\.[\w-]+)?)\.png$', path)
        data = None
        keep = True
        if screenshot:
            name = urllib.parse.unquote(screenshot[1])
            if name in web_uploads.screenshots():
                data = files.read_bytes(web_uploads.SCREENSHOTS + '/' + name)
            keep = False
        elif found:
            data = self.server.catalog.found_picture(urllib.parse.unquote(found[1]))
        elif picture:
            file = picture_file(picture[1], picture[2])
            if file and os.path.exists(file):
                data = files.read_bytes(file)
                # The page adds the time of the last change, so an own picture may be kept only with that.
                keep = '?' in self.path or not file.startswith(library.OWN)
        if data is not None:
            self._reply(200, data, 'png', keep)
        else:
            self._refuse(404, 'gone' if screenshot or found else 'nothing here')

    def _read_json(self):
        """What the browser sent, or nothing if that is too big or makes no sense."""
        try:
            size = int(self.headers.get('Content-Length', 0))
            limit = SMALL_REQUEST
            if self.path == '/library' and self._is_at_home() and self._knows_pin():
                limit = BIG_REQUEST  # it can be a picture
            request = json.loads(self.rfile.read(size)) if 0 < size < limit else {}
        except ValueError:
            return {}
        return request if isinstance(request, dict) else {}

    def do_POST(self):
        request = self._read_json()
        # Other web sites can't send JSON here without asking first, and nobody answers that.
        if not self._is_at_home() or 'json' not in self.headers.get('Content-Type', ''):
            self._refuse(403, 'only at home')
        elif self.path == '/library':
            if self._knows_pin():
                self._change_library(request)
            else:
                self._refuse(401, 'PIN')
        elif self.path == '/set' and self._knows_pin():
            self._change_setting(request)
        elif self.path == '/enter' and isinstance(request.get('pin'), str):
            self._enter(request['pin'])
        else:
            self._refuse(400, 'what?')

    def _change_library(self, request):
        catalog = self.server.catalog
        try:
            if request.get('do') in ('setup', 'default', 'standard'):
                answer = catalog.setup(request)
            elif request.get('do') == 'find':
                answer = catalog.find_pictures(request)
            else:
                answer = catalog.change(request)
        except Exception as error:  # whatever the page sent, it gets an answer
            log('library:', repr(error))
            self.close_connection = True
            answer = {'ok': False, 'note': 'That did not work.'}
        self._reply(200, answer)

    def _change_setting(self, request):
        what = request.get('what')
        if request.get('do') == 'power' and what in ('reboot', 'poweroff'):
            self._reply(200, {'ok': True})
            log(what, 'from the phone')
            subprocess.call(['sync'])
            subprocess.Popen(['sudo', what])
        elif request.get('do') == 'forget' and request.get('name') in web_uploads.screenshots():
            os.remove(web_uploads.SCREENSHOTS + '/' + request['name'])
            self._reply(200, {'ok': True})
        else:
            choice = {key: request[key] for key in ('page', 'row', 'at', 'text') if key in request}
            self._reply(200, self.server.settings.ask(do='set', **choice))

    def _enter(self, pin):
        guard = self.server.guard
        if not re.match(r'^[0-9]{4}$', pin):
            self._reply(200, {'no': 'Four digits, please.'})
            return
        if guard.choose_first(pin):
            log('PIN chosen from', self.client_address[0])
        is_right = guard.check(pin)
        if is_right is None:
            wait = 'ten minutes' if guard.pause() > 60 else 'a minute'
            self._reply(200, {'no': 'Too many wrong ones. Wait %s.' % wait})
        elif not is_right:
            self._reply(200, {'no': 'That is not the PIN.'})
        else:
            cookie = 'cab=%s; Max-Age=31536000; Path=/; HttpOnly; SameSite=Strict' % _token()
            self._reply(200, {'ok': True}, headers=[('Set-Cookie', cookie)])

    def do_PUT(self):
        """A file."""
        self.close_connection = True  # whatever is left of a refused file must not count as the next question
        address = re.match(r'^/put/(games|pictures|update|music)/(.+)$', self.path)
        try:
            size = int(self.headers.get('Content-Length', 0))
        except ValueError:
            size = 0
        if not self._is_at_home() or not self.headers.get('Origin'):
            self._refuse(403, 'only at home')
        elif not self._knows_pin():
            self._refuse(401, 'PIN')
        elif not address or size <= 0:
            self._refuse(400, 'what?')
        else:
            name = urllib.parse.unquote(address[2])
            try:
                answer = web_uploads.receive(address[1], name, size, self.rfile.read, self.server.catalog)
            except web_uploads.Refused as refusal:
                answer = {'ok': False, 'note': str(refusal)}
            self._reply(200, answer)

    # ---- the live connection: a WebSocket, see RFC 6455

    def _talk(self):
        key = self.headers.get('Sec-WebSocket-Key')
        if not key or self.headers.get('Upgrade', '').lower() != 'websocket' or not self.headers.get('Origin'):
            self._refuse(400, 'what?')
            return
        accept = base64.b64encode(hashlib.sha1((key + WEB_SOCKET_ID).encode()).digest()).decode()
        self.send_response(101)
        self.send_header('Upgrade', 'websocket')
        self.send_header('Connection', 'Upgrade')
        self.send_header('Sec-WebSocket-Accept', accept)
        self.end_headers()
        self.wfile.flush()
        self.close_connection = True

        cab = self.server.cab
        self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 65536)
        viewer = Viewer(self.connection)
        cab.join(viewer)
        # When the phone is gone, everything it held is let go.
        self.connection.settimeout(PHONE_IS_GONE)
        log('somebody is here,', self.client_address[0], '-', len(cab.viewers), 'watching')
        try:
            self._listen(cab, viewer)
        except (OSError, ValueError, EOFError, TypeError, AttributeError):
            pass  # gone, or it sent nonsense: that ends the connection too
        finally:
            cab.leave(viewer)
            viewer.close()
            log('somebody left,', len(cab.viewers), 'watching')

    def _listen(self, cab, viewer):
        while viewer.is_open:
            kind, data = self._read_frame()
            if kind == CLOSE_FRAME:
                return
            if kind == TEXT_FRAME:
                cab.receive(viewer, json.loads(data.decode()))

    def _read_frame(self):
        """(kind, data) of the next message."""
        first, second = self._read_exactly(2)
        size = second & 127
        if size == 126:
            size = struct.unpack('>H', self._read_exactly(2))[0]
        elif size == 127:
            size = struct.unpack('>Q', self._read_exactly(8))[0]
        is_masked = second & 128  # a browser always does that
        if not is_masked or size > MOST_MESSAGE:
            raise ValueError('not a message from the page')
        mask = self._read_exactly(4)
        data = bytes(byte ^ mask[i & 3] for i, byte in enumerate(self._read_exactly(size)))
        return first & 15, data

    def _read_exactly(self, count):
        data = self.rfile.read(count)
        if len(data) < count:
            raise EOFError
        return data


def answers():
    """The port where the page really is. 0 = it isn't there. For the settings."""
    for port in (80, SECOND_PORT):
        try:
            with socket.create_connection(('127.0.0.1', port), .3) as connection:
                connection.settimeout(.7)
                connection.sendall(b'GET /me HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n')
                if b'Server: Cab' in connection.recv(4096):
                    return port
        except OSError:  # nobody is there
            pass
    return 0


def _drop_root():
    """Root is only needed for the port and the keyboard.

    Before anything runs side by side: changing the user after that can get stuck.
    """
    user = pwd.getpwnam(USER)
    os.initgroups(USER, user.pw_gid)
    os.setgid(user.pw_gid)
    os.setuid(user.pw_uid)
    os.environ['HOME'] = user.pw_dir


def serve():
    log('starting')
    # Stuck: the log gets to know where, and keep.sh starts it again.
    faulthandler.dump_traceback_later(STUCK, exit=True)
    port = PORT
    try:
        server = Server(('0.0.0.0', port), Page)
    except OSError:
        port = SECOND_PORT
        server = Server(('0.0.0.0', port), Page)
    server.prepare()
    if os.getuid() == 0 and not os.environ.get('CAB_STAY'):
        _drop_root()
    server.cab.start()
    faulthandler.cancel_dump_traceback_later()
    log('open on', port)

    def stop(*_):
        server.cab.keyboard.release_all()
        os._exit(0)

    signal.signal(signal.SIGTERM, stop)
    server.serve_forever()


def main():
    if sys.argv[1:] == ['forget']:
        forget()
        log('password forgotten')
    else:
        serve()


if __name__ == '__main__':
    main()
