"""A made-up cabinet in a temporary folder: no Raspberry Pi, no buttons and no games needed."""
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

KIT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'kit', 'cabkit')

SCREEN = {'virtual_size': '1280,240', 'bits_per_pixel': '32', 'stride': '5120'}
SCREEN_BYTES = 1280 * 240 * 4


class Cabinet:
    """Use it as `with Cabinet() as cabinet:`"""

    def __init__(self):
        self.top = tempfile.mkdtemp(prefix='cabinet-')
        self.kit = self.top + '/kit'
        shutil.copytree(KIT, self.kit, ignore=shutil.ignore_patterns('__pycache__'))
        for name in ('share', 'roms', 'menu', 'configs', 'shm', 'screen', 'home', 'clips'):
            os.mkdir(self.path(name))
        for name, value in SCREEN.items():
            self.write('screen/' + name, value)
        self.write('screen/raw', '\0' * SCREEN_BYTES)
        self.write('share/cab-settings.txt', 'ROTATE=3\nDOTS=1280\n')
        self.environment = dict(
            os.environ, PYTHONDONTWRITEBYTECODE='1', CAB_BURN=self.path('share'), CAB_ROMS=self.path('roms'),
            CAB_MENU=self.path('menu'), CAB_RACFG=self.path('configs'), CAB_SHM=self.path('shm'),
            CAB_SETTINGS=self.path('share/cab-settings.txt'), CAB_FB=self.path('screen/raw'),
            CAB_FBINFO=self.path('screen'), CAB_HOME=self.path('home'), CAB_CLIPS=self.path('clips'),
            CAB_LOCK=self.path('home/pin.txt'), CAB_METAURL='http://127.0.0.1:9/', CAB_EV=self.path('no-buttons*'))

    def __enter__(self):
        return self

    def __exit__(self, *error):
        shutil.rmtree(self.top)

    def path(self, name):
        return os.path.join(self.top, name)

    def write(self, name, text):
        with open(self.path(name), 'w', encoding='utf-8') as file:
            file.write(text)

    def read(self, name):
        with open(self.path(name), encoding='utf-8') as file:
            return file.read()

    def screen(self):
        with open(self.path('screen/raw'), 'rb') as file:
            return file.read()

    def add_game(self, name):
        with zipfile.ZipFile(self.path('roms/%s.zip' % name), 'w') as game:
            game.writestr('program.bin', 'not a real game')

    def run(self, program, *arguments, **options):
        """The finished process. Fails the test if the program does."""
        done = subprocess.run([sys.executable, program] + list(arguments), cwd=self.kit, env=self.environment,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=120,
                              **options)
        if done.returncode:
            raise AssertionError('%s ended with %s:\n%s' % (program, done.returncode, done.stderr[-2000:]))
        return done
