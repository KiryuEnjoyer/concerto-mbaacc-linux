# Copyright (c) 2021 Shiburizu. Licensed under the MIT License (see LICENSE).
import faulthandler

faulthandler.enable()

faulthandler.dump_traceback_later(
    10,
    repeat=True
)

import sys
from config import *  # App config functions
from gamedata import *
# System
import requests
import psutil
import threading
import subprocess

#Linux replacement for winreg
#import winreg
import os
from pathlib import Path

import ui.lang
import urllib.parse

# TODO Fix Rich presence
# Utility scripts
# Discord Rich Presence
#import presence

# Melty Blood CCCaster
from mbaacc import Caster
# Kivy
from kivy.uix.screenmanager import ScreenManager, FadeTransition
from kivy.app import App
from kivy.clock import Clock
# Internal UI objects
from ui import lobbyscreen, lobbylist, offlinescreen, onlinescreen, mainscreen, resourcescreen, optionscreen, aboutscreen, sound, buttons, lang

class Concerto(App):
    def __init__(self, **kwargs):
        # Let Kivy load the exact bundled KV file once, before build().
        kwargs.setdefault('kv_file', resource_path('Concerto.kv'))
        super(Concerto, self).__init__(**kwargs)
        self._monitor_stop = threading.Event()
        self.discord = False #Discord support flag
        self.mode = 'Menu' # current mode selection
        self.offline_mode = None #secondary Offline activity, mostly for lobby
        self.sm = ScreenManager(transition=FadeTransition(duration=0.10))
        self.game = Caster(CApp=self)  # expects Caster object
        self.player_name = 'Concerto Player' #static player name to use for online lobbies
        self.lang = ui.lang.current_lang

    def build(self):
        print("BUILD STARTED", flush=True)

        print("Initializing sound", flush=True)
        self.sound = sound.Sound()

        screens = [
            ("MainScreen", mainscreen.MainScreen),
            ("OnlineScreen", onlinescreen.OnlineScreen),
            ("OfflineScreen", offlinescreen.OfflineScreen),
            ("ResourceScreen", resourcescreen.ResourceScreen),
            ("OptionScreen", optionscreen.OptionScreen),
            ("LobbyList", lobbylist.LobbyList),
            ("LobbyScreen", lobbyscreen.LobbyScreen),
            ("AboutScreen", aboutscreen.AboutScreen)
        ]

        for name, screen_class in screens:
            print(f"Creating {name}", flush=True)

            screen = screen_class(CApp=self)
            setattr(self, name, screen)

            print(f"Adding {name} to ScreenManager", flush=True)
            self.sm.add_widget(screen)

            print(f"{name} completed", flush=True)

        self.sm.current = 'Main'

        print(f"Screens: {self.sm.screen_names}", flush=True)
        print(f"Current screen: {self.sm.current}", flush=True)
        print("BUILD COMPLETED", flush=True)

        return self.sm

    def on_start(self):
        print("ON_START ENTERED", flush=True)

        Clock.schedule_once(
            lambda dt: print("KIVY EVENT LOOP RUNNING", flush=True),
            1
        )

        logging.info('Concerto: Version %s' % CURRENT_VERSION)
        if DEBUG_VERSION != "":
            logging.info('Concerto: Debug Version %s' % DEBUG_VERSION)
        logging.info('Concerto: working directory is %s', os.getcwd())
        logging.info('Concerto: argv is %s', sys.argv)
        logging.info('Concerto: PATH is %s', PATH)

        errors = []
        # In development, sys.executable is the Python interpreter, not our app.
        # Register the actual installed Linux binary only.
        if IS_FROZEN:
            self.register_protocol_handler()

        #TODO integrity check all CCCaster essential assets
        if caster_config is None:
            errors.append(ui.lang.localize('ERR_CCCASTER_MISSING'))
        if game_config is None:
            errors.append(ui.lang.localize('ERR_SYSDATA_MISSING'))
        if errors:
            self.sound.muted = True
            errors.append(ui.lang.localize('ERR_FIX_ISSUES'))
            self.MainScreen.error_message(errors, fatal=True)
            return
        else:
            #if all is well, start loading in user options
            if app_config['settings']['mute_bgm'] == '1':
                self.sound.muted = True
            else:
                self.sound.cut_bgm()
            
            # TODO Fix Discord Rich Presence
            # if app_config['settings']['discord'] == '1':
            #     self.discord = True
            #     # Connect discord rich presence
            #     presence.connect()
            #     presence.menu()

            self.sound.mute_alerts = app_config['settings']['mute_alerts'] == '1'
            self.player_name = caster_config['settings']['displayName']
        # Start monitoring only after all screens and settings are initialized.
        threading.Thread(target=self.checkPop, daemon=True).start()

        # Only concerto:// arguments are deep links; a source game path is not.
        deeplink = next(
            (arg for arg in sys.argv[1:] if arg.lower().startswith('concerto://')),
            None
        )
        if deeplink:
            Clock.schedule_once(lambda dt: self.handle_deeplink(deeplink), 0)

    def handle_deeplink(self, deeplink):
        params = urllib.parse.unquote(deeplink[len('concerto://'):]).rstrip('/').split('/', 1)
        if len(params) != 2 or not params[1]:
            logging.warning('Concerto: invalid deep link %s', deeplink)
            return
        action, value = params
        if action == 'lobby':
            check = self.OnlineScreen.online_login()
            if check:
                self.OnlineScreen.error_message(check)
            else:
                self.LobbyList.join(code=value)
        elif action == 'connect':
            self.OnlineScreen.join(ip=value)
        elif action == 'watch':
            self.OnlineScreen.watch(ip=value)

    def register_protocol_handler(self):
        try:
            applications_dir = Path.home() / '.local/share/applications'
            applications_dir.mkdir(parents=True, exist_ok=True)
            desktop_file = applications_dir / 'concerto.desktop'

            # Escape the executable path for a Desktop Entry Exec argument.
            executable = str(Path(sys.executable).resolve())
            executable = (executable.replace('%', '%%')
                          .replace(chr(92), chr(92) * 4)
                          .replace('"', chr(92) * 2 + '"')
                          .replace('`', chr(92) * 2 + '`')
                          .replace('$', chr(92) * 2 + '$'))
            desktop_content = (
                '[Desktop Entry]\n'
                'Name=Concerto\n'
                'Comment=Concerto MBAACC Launcher\n'
                'Type=Application\n'
                f'Exec="{executable}" %u\n'
                'Terminal=false\n'
                'Categories=Game;\n'
                'MimeType=x-scheme-handler/concerto;\n'
            )
            desktop_file.write_text(desktop_content, encoding='utf-8')
            subprocess.run(
                ['xdg-mime', 'default', 'concerto.desktop', 'x-scheme-handler/concerto'],
                check=True, timeout=5
            )
        except Exception as exc:
            self.MainScreen.ids['welcome'].text = ui.lang.localize('TIP_CONCERTO_INVITES')
            logging.warning('Concerto: failed to register protocol handler: %s', exc)

    def on_stop(self,*args):
        self._monitor_stop.set()
        self.game.kill_caster()
        if self.LobbyScreen.code != None:
            self.LobbyScreen.exit()
        # Discord Rich Presence is not enabled in this Linux port.

    def lobby_button(self, *args):
        for i in self.sm.screens:
            if 'lobbyAnchor' in i.ids and i != self.LobbyScreen:
                a = i.ids['lobbyAnchor']
                b = buttons.LobbyBtn()
                if self.LobbyScreen.global_lobby is True:
                    b.text = lang.localize('TERM_GLOBAL_LOBBY')
                else:
                    b.text = lang.localize('TERM_ROOM') + ' ' + str(self.LobbyScreen.code)
                b.bind(on_release=self.switch_to_lobby)
                a.clear_widgets()
                a.add_widget(b)
    
    def remove_lobby_button(self, *args):
        for i in self.sm.screens:
            if 'lobbyAnchor' in i.ids  and i != self.LobbyScreen:
                i.ids['lobbyAnchor'].clear_widgets()

    def update_lobby_button(self,text,*args):
        for i in self.sm.screens:
            if 'lobbyAnchor' in i.ids and i != self.LobbyScreen:
                a = i.ids['lobbyAnchor'].children
                for n in a:
                    n.text = text

    def switch_to_lobby(self, *args):
        self.sm.current = 'Lobby'

    def switch_to_main(self, *args):
        self.sm.current = 'Main'

    @staticmethod
    def _game_is_running():
        """Recognize MBAA.exe under Wine CLI"""
        def executable_name(value):
            return value.replace(chr(92), '/').rsplit('/', 1)[-1].lower()

        for process in psutil.process_iter(['pid', 'name', 'cmdline']):
            try:
                if process.info['pid'] == os.getpid():
                    continue
                name = executable_name(process.info['name'] or '')
                args = process.info['cmdline'] or []
                if name == 'mbaa.exe':
                    return True
                if args and executable_name(args[0]) == 'mbaa.exe':
                    return True
                if name.startswith('wine') and any(
                    executable_name(arg) == 'mbaa.exe' for arg in args[1:]
                ):
                    return True
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return False

    def checkPop(self, *args):
        """Monitor the game process without Windows-only tasklist calls."""
        while not self._monitor_stop.is_set():
            try:
                game_running = self._game_is_running()
                proc = self.game.aproc

                if proc is not None:
                    if proc.isalive():
                        if self.game.offline and not game_running:
                            if self.game.aproc is proc:
                                self.game.kill_caster()
                    else:
                        Clock.schedule_once(
                            lambda dt, p=proc: self._caster_finished(p), 0
                        )

                Clock.schedule_once(
                    lambda dt, running=game_running: self._update_bgm(running), 0
                )
            except Exception:
                logging.exception('Concerto: process monitor failed')
            self._monitor_stop.wait(1)

    def _caster_finished(self, proc):
        if self._monitor_stop.is_set() or self.game.aproc is not proc:
            return
        if self.OnlineScreen.active_pop is not None:
            self.OnlineScreen.active_pop.dismiss()
            self.OnlineScreen.active_pop = None

        if self.LobbyScreen.active_pop is not None:
            self.LobbyScreen.active_pop.dismiss()
            self.LobbyScreen.active_pop = None
            self.LobbyScreen.challenge_id = None
            self.LobbyScreen.challenge_name = None
            params = {
                'action': 'end',
                'p': self.LobbyScreen.player_id,
                'id': self.LobbyScreen.code,
                'secret': self.LobbyScreen.secret
            }
            threading.Thread(
                target=self._notify_lobby_end, args=(params,), daemon=True
            ).start()
        self.game.kill_caster()

    @staticmethod
    def _notify_lobby_end(params):
        try:
            requests.get(url=LOBBYURL, params=params, timeout=10)
        except requests.RequestException:
            logging.exception('Concerto: could not notify lobby of match end')

    def _update_bgm(self, game_running):
        if self._monitor_stop.is_set() or not hasattr(self, 'sound'):
            return
        if not self.sound.bgm:
            return
        if game_running and self.sound.bgm.state == 'play':
            self.sound.cut_bgm()
        elif not game_running and self.sound.bgm.state == 'stop':
            self.sound.cut_bgm()


def run():
    CApp = Concerto()
    CApp.run()

if __name__ == '__main__':
    run()
