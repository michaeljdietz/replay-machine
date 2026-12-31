"""Settings > Network"""
import ipaddress
import os
import subprocess
import time

import net as wifi
import remote
import ui
import web
import web_common

NO_ADDRESS = 'NOT CONNECTED'
ANSWER_LASTS = 5                        # seconds until the phone page is asked again whether it is there
JOIN_PROBLEMS = dict(password='CHECK THE PASSWORD', missing='THAT NETWORK DID NOT ANSWER',
                     address='ON IT, BUT GOT NO ADDRESS', off='WI-FI IS NOT RUNNING')
NO_SIGNAL = (80, 58, 86)                # the bars a weak network doesn't have
REMOTE_PLAY = [(2, 'WATCH AND PLAY'), (1, 'WATCH ONLY'), (0, 'OFF')]

_phone_page = dict(asked=0., port=0)


def command_output(*command):
    """What a command prints. Nothing if it isn't there or fails: that must not close the settings."""
    try:
        done = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return ''
    return done.stdout.decode('utf-8', 'ignore').strip()


def own_address():
    """The first IPv4 address of the cabinet."""
    return next((word for word in command_output('hostname', '-I').split() if ':' not in word), NO_ADDRESS)


def phone_address():
    """The address to type on a phone, or that the page isn't there: never an address that doesn't work."""
    if not web_common.is_on():
        return 'OFF'
    if time.time() - _phone_page['asked'] > ANSWER_LASTS:
        _phone_page['port'] = web.answers()
        _phone_page['asked'] = time.time()
    port = _phone_page['port']
    if not port:
        return 'NOT RUNNING'
    return 'HTTP://' + own_address().split(' ')[0] + (':8080' if port == 8080 else '')


# ---- Wi-Fi

def join(keys, name, kind, saved):
    """Password, try, and again until it works or they give up.

    saved = its number if the network is remembered. Returns a line of news, None = gave up, False = nobody is there.
    """
    password = ''
    wifi.current()                      # the answer isn't used: this line can go when the test recordings are renewed
    while True:
        if not saved and kind != 'open':
            empty = ', OR NONE AT ALL' if kind == 'hidden' else ''
            password = ui.picker(keys, 'WI-FI PASSWORD', password, ui.PASSWORD_LETTERS, 8, 63, empty)
            if password is None or password is False:
                return password
        ui.say('JOINING', 'teal:' + ui.printable(name)[:22], 'teal:UP TO A MINUTE')
        problem = wifi.join(name, password, saved)
        ui.forget_presses(keys)
        if not problem:
            return 'JOINED ' + ui.printable(name)[:28]
        now = wifi.current()
        where = ['teal:BACK ON', 'teal:' + ui.printable(now)[:22]] if now else ['teal:NOT CONNECTED NOW']
        ui.say('NO LUCK', 'teal:' + JOIN_PROBLEMS[problem], *where)
        time.sleep(5)
        keys.read(.2)
        if problem != 'password' or kind == 'open':
            return JOIN_PROBLEMS[problem]
        saved = None                    # what it remembers is wrong: ask


class WifiPage(ui.Screen):
    """The networks around, strongest first, and a way to type a hidden one.

    The cabinet only keeps a network that works. Lines are (name, strength 1 to 4, kind), see net.scan(), or only words.
    """
    MOST = 8
    HIDDEN = 'HIDDEN NETWORK: TYPE ITS NAME'

    def __init__(self, keys):
        super().__init__(keys)
        self.look()

    def look(self):
        ui.say('LOOKING FOR WI-FI')
        networks = wifi.scan()
        self.look_up_known()
        self.again = 'LOOK AGAIN' if networks else 'NOTHING FOUND. LOOK AGAIN'
        self.lines = networks[:self.MOST] + [self.HIDDEN, self.again]
        self.at = 0
        self.resume()

    def look_up_known(self):
        self.now = wifi.current()
        self.saved = {name: number for number, name, _ in wifi.known()}

    def can_forget(self, line):
        return line[0] in self.saved and line[0] != self.now

    def draw(self):
        picked = self.lines[self.at]
        if isinstance(picked, str):
            items = [('play', 'GO')]
        else:
            items = [('play', 'JOIN')] + ([('fav', 'FORGET')] if self.can_forget(picked) else [])
        picture = ui.frame('WI-FI', 3, items + [('back', 'BACK')], self.note)
        for number, line in enumerate(self.lines):
            y = 72 + number * 20
            if number == self.at:
                ui.box(picture, y - 5, y + 13)
            if isinstance(line, str):
                ui.text(picture, line, 14, y, 1, ui.COLORS['yellow' if number == self.at else 'teal'])
            else:
                self._draw_network(picture, line, y, ui.COLORS['yellow' if number == self.at else 'white'])
        ui.draw(picture)

    def _draw_network(self, picture, network, y, color):
        name, strength, _ = network
        teal = ui.COLORS['teal']
        ui.text(picture, ui.printable(name)[:26], 14, y, 1, color, False)
        state = 'ON' if name == self.now else 'SAVED' if name in self.saved else ''
        ui.text(picture, state, 201 - ui.text_width(state), y, 1, teal)
        for bar in range(4):
            x = 208 + bar * 5
            ui.fill(picture, x, y + 6 - 2 * bar, x + 3, y + 8, teal if bar < strength else NO_SIGNAL)

    def handle(self, key):
        picked = self.lines[self.at]
        if key in (ui.UP, ui.DOWN):
            self.at = (self.at + (1 if key == ui.DOWN else -1)) % len(self.lines)
        elif key == ui.YELLOW:
            self.close()
        elif key == ui.BLUE and not isinstance(picked, str) and self.can_forget(picked):
            wifi.forget(picked[0])
            self.saved.pop(picked[0])
            self.note = 'FORGOT ' + ui.printable(picked[0])[:28]
        elif key in (ui.RED, ui.START):
            self._pick(picked)

    def _pick(self, picked):
        if picked == self.again:
            self.look()
        elif picked == self.HIDDEN:
            name = ui.picker(self.keys, 'HIDDEN NETWORK', '', ui.PASSWORD_LETTERS, 1, 32)
            if name is False:
                self.close()
            else:
                self._joined(join(self.keys, name.encode(), 'hidden', None) if name else None)
        elif picked[0] == self.now:
            self.note = 'ALREADY ON THIS ONE'
        elif picked[2] in ('new', 'no'):
            self.note = "THE CAB CAN'T USE THIS KIND"
        else:
            self._joined(join(self.keys, picked[0], picked[2], self.saved.get(picked[0])))

    def _joined(self, news):
        if news is False:
            self.close()
        elif news and news.startswith('JOINED'):
            self.close(news)
        else:
            self.note = news
            self.look_up_known()
            self.resume()


# ---- address, router and DNS

def split_address(address):
    """'192.0.2.7/24' as the address and its mask"""
    address, size = (address.split('/') + ['24'])[:2]
    return address, mask(size)


def mask(size):
    """24 as 255.255.255.0"""
    return str(ipaddress.ip_network('0.0.0.0/%s' % size).netmask)


class AddressPage(ui.Screen):
    """Address, mask, router and DNS: from the router, or typed. They are tried first and only kept if they work."""
    SET_UP, TRY = 0, 6                  # the first and the last line. Between them: the numbers
    NAMES = ['ADDRESS', 'MASK', 'ROUTER', 'DNS 1', 'DNS 2']
    FROM_ROUTER = 3                     # this many of them come from the router, unless somebody picks them
    OFF = (110, 88, 116)

    def __init__(self, keys):
        super().__init__(keys)
        address, router, dns = wifi.fixed()
        self.in_use = wifi.now()
        self.is_fixed = bool(address)
        self.values = [*split_address(address or self.in_use[0]), router or self.in_use[1], *(dns + ['', ''])[:2]]
        self.at = 0
        self.touched = time.time()

    def is_locked(self, line):
        return not self.is_fixed and self.SET_UP < line <= self.FROM_ROUTER

    def draw(self):
        if self.at == self.TRY:
            item = ('play', 'TRY IT')
        elif self.is_locked(self.at):
            item = (None, 'THE ROUTER PICKS THIS')
        else:
            item = ('play', 'CHANGE')
        picture = ui.frame('ADDRESS', 3, [item, ('back', 'BACK')], self.note)
        for line in range(self.TRY + 1):
            y = 74 + line * 28
            if line == self.at:
                ui.box(picture, y - 6, y + 19)
            if line == self.TRY:
                ui.text(picture, 'TRY IT', 14, y, 2, ui.COLORS['yellow' if line == self.at else 'white'])
            else:
                self._draw_value(picture, line, y)
        ui.draw(picture)

    def _draw_value(self, picture, line, y):
        color = self.OFF if self.is_locked(line) else ui.COLORS['yellow' if line == self.at else 'teal']
        if line == self.SET_UP:
            name, value = 'SET UP', 'I PICK' if self.is_fixed else 'AUTOMATIC'
        else:
            name = self.NAMES[line - 1]
            value = self.values[line - 1] or ('SAME AS ROUTER' if name == 'DNS 1' else 'NONE')
        ui.text(picture, name, 14, y + 3, 1, ui.COLORS['white'])
        ui.text(picture, value, -1, y, 2, color)

    def handle(self, key):
        if key in (ui.UP, ui.DOWN):
            self.at = (self.at + (1 if key == ui.DOWN else -1)) % (self.TRY + 1)
        elif key == ui.YELLOW:
            self.close()
        elif key in (ui.RED, ui.START):
            if self.at == self.SET_UP:
                self._set_up()
            elif self.at == self.TRY:
                self._try()
            elif self.is_locked(self.at):
                self.note = 'SET UP SAYS AUTOMATIC'
            else:
                self._type()

    def _set_up(self):
        picked = ui.choose(self.keys, 'SET UP', ['AUTOMATIC', 'I PICK'], int(self.is_fixed))
        self.touched = time.time()
        if picked is not None:
            self.is_fixed = bool(picked)
        if not self.is_fixed:
            self.values[:self.FROM_ROUTER] = [*split_address(self.in_use[0]), self.in_use[1]]

    def _type(self):
        may_be_empty = self.at > self.FROM_ROUTER
        typed = ui.picker(self.keys, self.NAMES[self.at - 1], self.values[self.at - 1], ['0123456789.'], 7, 15,
                          ', OR NONE AT ALL' if may_be_empty else '')
        if typed is False:
            self.close()
            return
        if typed is not None:
            self.values[self.at - 1] = typed
        self.resume()

    def _try(self):
        address = router = ''
        if self.is_fixed:
            sizes = {mask(size): size for size in range(1, 33)}
            if self.values[1] not in sizes:
                self.note = 'THE MASK IS NOT RIGHT'
                return
            address, router = '%s/%d' % (self.values[0], sizes[self.values[1]]), self.values[2]
        wanted = address, router, [server for server in self.values[self.FROM_ROUTER:] if server]
        problem = wifi.check(*wanted)
        if problem:
            self.note = problem
            return
        ui.say('TRYING IT', 'teal:UP TO TWO MINUTES', 'teal:LEAVE THE POWER ON')
        problem = wifi.address(*wanted)
        ui.forget_presses(self.keys)
        if problem:
            self.note = problem
            self.resume()
        else:
            self.close('NEW ADDRESS ' + wifi.now()[0].split('/')[0])


# ---- the phone page and remote play

def remote_test(keys):
    """Plays games with and without sending the picture and says how much slower that is. See remote.py."""
    ui.say('REMOTE TEST', 'PLAYS 3 GAMES BY ITSELF', 'ABOUT 5 MINUTES', 'teal:{back} STOPS IT')
    time.sleep(4)
    keys.read(.1)

    def stopped():
        return any(key == ui.YELLOW and value == ui.PRESSED for key, value in keys.read(.5))

    lines = remote.test(lambda words: ui.say(*words), stopped)
    if lines is None:
        return 'STOPPED'
    _draw_result(lines[1:])
    end = time.time() + 600
    while time.time() < end:
        if any(value == ui.PRESSED and key in (ui.YELLOW, ui.RED, ui.START) for key, value in keys.read(.5)):
            return None
    return True


def _draw_result(lines):
    picture = ui.frame('RESULT', 3, [('back', 'BACK')], 'ALL OF IT: CAB-REMOTE-TEST.TXT')
    y = 72
    for line in lines:
        color, words = line.split(':', 1) if line.startswith(('teal:', 'red:')) else ('white', line)
        ui.text(picture, words, 14, y, 1, ui.COLORS[color])
        y += 14 if color == 'white' else 11
        if 'LATE' in words or 'NOT FINISH' in words:
            y += 8                      # the last line about a game
    ui.draw(picture)


def rename(name):
    if not wifi.clean(name):
        return 'THAT NAME WILL NOT WORK'
    if wifi.clean(name) == wifi.name():
        return None
    ui.say('CHANGING THE NAME')
    return 'NOW CALLED ' + wifi.clean(name).upper() if wifi.rename(name) else 'THE NAME COULD NOT BE CHANGED'


def set_web_pin(pin):
    web.choose(pin)
    return 'NEW PIN SET. PHONES SIGN IN AGAIN'


def ask_web_pin(keys):
    if web.load():
        picked = ui.choose(keys, 'WEB PIN', ['PICK A NEW ONE', 'FORGET IT: PICK ONE ON THE PHONE'])
        if picked is None:
            return None
        if picked == 1:
            if os.path.exists(web.FILE):
                os.remove(web.FILE)
            return 'THE NEXT PHONE PICKS A NEW ONE'
    pin = ui.pinpad(keys, 'A NEW PIN FOR THE WEB PAGE', 'NOT THE ONE OF YOUR PHONE OR BANK')
    return set_web_pin(pin) if pin else None


def set_web_server(on):
    web_common.switch(on)
    _phone_page['asked'] = 0.


def set_remote_play(level):
    web_common.set_rights(level)


def only_on_cabinet(action):
    """Without a form for the phone page: from the phone, this would cut off the phone."""
    return lambda keys: action(keys)


def rows():
    address = phone_address()
    is_on = web_common.is_on()
    answers = address.startswith('HTTP')
    tip = 'ON YOUR PHONE: ' + address if answers else None
    server = ui.Choice('WEB SERVER', ui.ON_OFF, int(is_on), set_web_server)
    web_pin = ui.TextEntry('WEB PIN', '', ['0123456789'], 4, 4, set_web_pin, secret=True)
    play = ui.Choice('REMOTE PLAY', REMOTE_PLAY, web_common.rights(), set_remote_play)
    return [
        ui.Row('WI-FI', command_output('iwgetid', '-r')[:20] or NO_ADDRESS, lambda keys: WifiPage(keys).run()),
        ui.Row('CAB NAME', wifi.name(),
               ui.TextEntry('CAB NAME', wifi.name().upper(), ui.NAME_LETTERS, 1, 15, rename)),
        ui.Row('IP ADDRESS', own_address(), lambda keys: AddressPage(keys).run()),
        ui.Row('WEB SERVER', 'OFF' if not is_on else 'ON' if answers else 'NOT RUNNING', only_on_cabinet(server), tip),
        ui.Row('WEB PIN', 'SET' if web.load() else 'NOT SET YET', ui.DifferentOnPhone(ask_web_pin, web_pin)),
        ui.Row('REMOTE PLAY', ui.named(REMOTE_PLAY, web_common.rights()) if is_on else 'NEEDS THE WEB SERVER',
               play if is_on else None, tip),
        ui.Row('REMOTE PLAY TEST', '5 MINUTES', remote_test, None, 'START'),
    ]
