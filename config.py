# Copyright (c) 2021 Shiburizu. Licensed under the MIT License (see LICENSE).
import os
import sys
import logging

IS_FROZEN = getattr(sys, 'frozen', False)
BASE_DIR = os.path.dirname(os.path.abspath(
    sys.executable if IS_FROZEN else __file__
))
RESOURCE_DIR = os.path.abspath(getattr(sys, '_MEIPASS', BASE_DIR))


def resource_path(*parts):
    """Read-only assets shipped with Concerto (source or PyInstaller bundle)."""
    return os.path.join(RESOURCE_DIR, *parts)


def game_path(*parts):
    """Game files and writable configuration, next to MBAA.exe."""
    return os.path.join(GAME_DIR, *parts)


def find_game_directory():
    if IS_FROZEN:
        # Linux binary is installed beside MBAA.exe.
        candidates = [BASE_DIR]
    else:
        # accept a game directory or the full MBAA.exe path.
        explicit = next(
            (arg for arg in sys.argv[1:]
             if not arg.startswith('-') and not arg.lower().startswith('concerto://')),
            None
        )
        if explicit is not None:
            candidate = os.path.abspath(os.path.expanduser(explicit))
            if os.path.basename(candidate).lower() == 'mbaa.exe':
                candidate = os.path.dirname(candidate)
            candidates = [candidate]
        else:
            candidates = [os.getcwd(), BASE_DIR]

    for directory in candidates:
        if os.path.isfile(os.path.join(directory, 'MBAA.exe')):
            return directory

    raise FileNotFoundError(
        'MBAA.exe could not be found. Checked: ' + ', '.join(candidates)
        + '. In source mode, pass the MBAACC directory or MBAA.exe as an argument.'
    )


GAME_DIR = find_game_directory()

# Keep the original execution environment and legacy trailing-separator PATH.
PATH = GAME_DIR + os.sep
os.chdir(GAME_DIR)

logging.basicConfig(
    filename=game_path('concerto.log'),
    level=logging.DEBUG
)
logging.info('Concerto directory: %s', BASE_DIR)
logging.info('Game directory: %s', GAME_DIR)
logging.info('Resource directory: %s', RESOURCE_DIR)

# These must be set before importing Kivy, which otherwise may consume argv.
os.environ['KIVY_NO_ARGS'] = '1'
#os.environ['KIVY_AUDIO'] = 'sdl2'
# Configure audio before importing Kivy.
os.environ.setdefault("KIVY_AUDIO", "ffpyplayer")

import configparser
from kivy.config import Config
from kivy.resources import resource_add_path
resource_add_path(RESOURCE_DIR)
resource_add_path(GAME_DIR)
# Kivy app configs
Config.set('graphics', 'width', '600')
Config.set('graphics', 'height', '400')
Config.set('graphics', 'resizable', False)
Config.set('graphics', 'multisamples', 0)
Config.set('graphics', 'fullscreen', 0)
Config.set('kivy', 'desktop', 1)
Config.set('input', 'mouse', 'mouse,multitouch_on_demand')
Config.set('kivy', 'window_icon', resource_path('res', 'concertoicon.png'))
Config.set(
    "kivy",
    "default_font",
    [
        "Roboto",
        'data/fonts/Roboto-Regular.ttf', 
        'data/fonts/Roboto-Italic.ttf',
        'data/fonts/Roboto-Bold.ttf', 
        'data/fonts/Roboto-BoldItalic.ttf'
    ],
)
Config.write()
#CCCaster ini default settings
caster_config = None
caster_opt = {
        'alertOnConnect' : '3',
        'alertWavFile' : 'SystemDefault',
        'autoCheckUpdates' : '1',
        'defaultRollback' : '4',
        'displayName' : 'Concerto Player',
        'fullCharacterName' : '0',
        'heldStartDuration' : '1.5',
        'highCpuPriority' : '0',
        'lastMainMenuPosition' : '-1',
        'lastOfflineMenuPosition' : '-1',
        'lastUsedPort' : '-1',
        'maxRealDelay' : '254',
        'replayRollbackOn' : '1',
        'updateChannel' : '1',
        'versusWinCount' : '2',
        'autoReplaySave' : '1',
        'matchmakingRegion': 'NA West'
}
if os.path.exists(game_path('cccaster', 'config.ini')):
    clean = []
    with open(game_path('cccaster', 'config.ini')) as f:
        for i in f.readlines():
            for x in caster_opt:
                if x in i:
                    clean.append(x)
    for i in clean:
        try:
            del caster_opt[i]
        except KeyError:
            pass
    if len(caster_opt) != 0:
        with open(game_path('cccaster', 'config.ini'),'a') as f:
            for k,v in caster_opt.items():
                f.write('\n%s=%s' % (k,v))
            f.close()
    with open(game_path('cccaster', 'config.ini'), 'r') as f:
            config_string = f.read()
    caster_config = configparser.ConfigParser()
    caster_config.read_string('[settings]\n' + config_string)
else:
    if os.path.isdir(game_path('cccaster')):
        with open(game_path('cccaster', 'config.ini'), 'w') as f:
            for k,v in caster_opt.items():
                    f.write('\n%s=%s' % (k,v))
            f.close()
        with open(game_path('cccaster', 'config.ini'), 'r') as f:
            config_string = f.read()
        caster_config = configparser.ConfigParser()
        caster_config.read_string('[settings]\n' + config_string)

#Concerto ini default settings
opt = [
        'netplay_port',
        'mute_alerts',
        'mute_bgm',
        'discord',
        'write_scores',
        'caster_exe',
        'bgm_track'
]
if os.path.exists(game_path('concerto.ini')):
    with open(game_path('concerto.ini')) as f:
        for i in f.readlines():
            for x in opt:
                if x in i:
                    opt.remove(x)
    if len(opt) != 0:
        with open(game_path('concerto.ini'),'a') as f:
            for i in opt:
                if i == 'caster_exe':
                    f.write('\ncaster_exe=cccaster.v3.1.exe\n')
                elif i == 'bgm_track':
                    f.write('\nbgm_track=walkway\n')
                else:
                    f.write('\n%s=0\n' % i)
            f.close()
else:
    with open(game_path('concerto.ini'), 'w') as f:
        f.write('[settings]')
        for i in opt:
            if i == 'caster_exe':
                f.write('\ncaster_exe=cccaster.v3.1.exe\n')
            elif i == 'bgm_track':  
                f.write('\nbgm_track=walkway\n')
            else:
                f.write('\n%s=0\n' % i)
        f.close()
with open(game_path('concerto.ini'),'r') as f:
    config_string = f.read()
app_config = configparser.ConfigParser()
app_config.read_string(config_string)

# apparently fresh DVD installations are missing this file.
system_config = None
SYSTEM_DIR = next(
    (os.path.join(GAME_DIR, name) for name in ('System', 'system')
     if os.path.isdir(os.path.join(GAME_DIR, name))),
    game_path('System')
)
os.makedirs(SYSTEM_DIR, exist_ok=True)
SYSTEM_INI = os.path.join(SYSTEM_DIR, '_App.ini')
if not os.path.exists(SYSTEM_INI):
    with open(SYSTEM_INI,'w') as f:
        f.write('[System]\n')
        f.write('PosX= 1\n')
        f.write('PosY= 1\n')
        f.write('AspectRatio= 0\n')
        f.write('NoVsMovie= 1\n')
        f.write('Windowed= 1\n')
        f.write('ScreenW= 640\n')
        f.write('ScreenH= 480\n')
        f.write('Bpp= 32\n')
        f.close()
        
with open(SYSTEM_INI,'r') as f:
    config_string = f.read()
system_config = configparser.ConfigParser()
system_config.read_string(config_string)

LOBBYURL = "https://concerto-mbaacc.shib.live/l"
VERSIONURL = "https://concerto-mbaacc.shib.live/v"
CURRENT_VERSION = '1.04'
DEBUG_VERSION = '1.04-linux' # set to '' if not in use. This string is printed to logging to track specific test builds.
def find_img(file):
    custom = game_path(file)
    if os.path.isfile(custom):
        return custom
    return resource_path('res', file)


def img_credit(file, txt):
    return '' if os.path.isfile(game_path(file)) else txt


resolutions = [
    "640x480",
    "720x480",
    "720x576",
    "800x600",
    "1024x768",
    "1152x864",
    "1280x720",
    "1280x768",
    "1280x800",
    "1280x960",
    "1280x1024",
    "1360x768",
    "1366x768",
    "1440x1080",
    "1600x900",
    "1600x1024",
    "1680x1050",
    "1920x1080"
]