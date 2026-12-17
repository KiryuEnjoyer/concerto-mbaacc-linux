import sys
import os
import re
import time
import ctypes
import signal
import subprocess
import threading
import logging

from pathlib import Path
from datetime import datetime
from functools import partial

import psutil

from config import *
#import presence

from kivy.clock import Clock
from ui.lang import *

import shlex
import shutil
from ptyprocess import PtyProcessUnicode

import select
import errno

#stats constants
STRLEN = 1

# Character associations
CHARACTER = {
    0 : "Sion",
    1 : "Arcueid",
    2 : "Ciel",
    3 : "Akiha",
    4 : "Maids",
    5 : "Hisui",
    6 : "Kohaku",
    7 : "Tohno",
    8 : "Miyako",
    9 : "Warakia",
    10 : "Nero",
    11 : "V.Sion",
    12 : "Red Arcueid",
    13 : "V.Akiha",
    14 : "Mech-Hisui",
    15 : "Nanaya",
    17 : "Satsuki",
    18 : "Len",
    19 : "Powerd Ciel",
    20 : "Neco Arc",
    22 : "Aoko",
    23 : "White Len",
    25 : "NAC",
    28 : "Kouma",
    29 : "Seifuku",
    30 : "Riesbyfe",
    31 : "Roa",
    32 : "Dust of Osiris",
    33 : "Ryougi",
    34 : "Neco-Mech",
    35 : "Koha-Mech",
    51 : "Hime"
}

MOON = {
    0 : 'C',
    1 : 'F',
    2 : 'H'
}

#error messages
error_strings = [
    'Internal error!',
    'Cannot find host', #get host missing
    'Cannot initialize networking!',
    'Network error!',
    'already being used!',
    'Too many duplicate joysticks',
    'Failed to initialize controllers!',
    'Failed to check controllers!',
    'Port must be less than 65536!',
    'Invalid IP address and/or port!',
    'Failed to start game!',
    'Failed to communicate with', #with?
    'Unhandled game mode!',
    'Host sent invalid configuration!',
    'Delay must be less than 255!',
    'Rollback must be less than', #need to find out what the error message here is
    'Rollback data is corrupted!',
    'Missing relay_list.txt!',
    'Missing lobby_list.txt!',
    'Couldn\'t find MBAA.exe!',
    'Timed out!',
    'Network delay greater than limit',
    r'Incompatible cccaster\hook.dll!',
    'Latest version is',
    'Update?',
    'Incompatible host version',
    'Disconnected!',
    'Another client is currently connecting!'
]

ansi_escape = re.compile(r'(\x9B|\x1B\[)[0-?]*[ -\/]*[@-~]')
caster_button = re.compile(r'\[[0-9]\]')

regex_spec_names = r'Spectating\s+(versus|training)\s+mode\s+\((\d+)\s+delay,\s+(\d+)\s+(?:rolback|rollback)\)\s+(.+)\s+(\(.+\))\s+vs\s+(.+)\s+(\(.+\))\s+\(Tap\s+the\s+spacebar\s+to\s+toggle\s+fast-forward\)'
regex_network_delay = r'Network\s+delay:\s+(\d+)' #1: network delay
regex_ping = r'Ping:\s+(\d+.\d+)\s+ms' #1 ping value
regex_game_mode = r'\s+(Versus)\s+mode,\s+each\s+game\s+is\s+(\d+)\s+rounds|(Training)\s+mode' #1: mode, #2: rounds
regex_connected_to_player = (
    r'(?mi)^[ \t]*(?:Connected|Conected)[ \t]+to[ \t]+'
    r'([^\r\n]+?)'
    r'(?=[ \t]*(?:$|\n)|[ \t]+(?:Versus|Training)\b)'
)
regex_player_connected = (
    r'(?mi)^[ \t]*([^\r\n]+?)[ \t]+'
    r'(?:connected|conected)'
    r'(?=[ \t]*(?:$|\n)|[ \t]+(?:Versus|Training)\b)'
)
regex_rollback_frames = r'Enter\s+max\s+frames\s+of\s+(?:rolback|rollback):\s+(\d+)' #1: rollback frames

TUI_JUNK = ["\x08", "*", "0;", "19G", "\x1b[", "0;30;8m", "38m", "CCCaster 3.1", "[1] Lobby","[2] Matchmaking","[0] Cancel","[1] Netplay", "[2] Spectate", "[3] Broadcast", "[4] Offline", "[5] Server", "[6] Controls", "[7] Settings", "[8] Update", "[9] Results", "[0] Quit"]

# def clean_output(read,tui=False):
#     dirty_read = re.sub(ansi_escape,'', read)
#     if tui == True:
#         for j in TUI_JUNK:
#             dirty_read = dirty_read.replace(j,'')
#     clean_read = ""
#     for i in dirty_read.split():
#         bit = i.replace('*','').strip()
#         if bit != '':
#             clean_read += bit + " "
#     return clean_read.strip()

def clean_output(read, tui=False, preserve_lines=False):

    # Remove terminal title sequences (OSC)
    read = re.sub(
        r'\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)',
        '\n',
        read
    )

    # Preserve boundaries between CCCaster console rows
    read = re.sub(
        r'\x1b\[\d+;\d+[Hf]',
        '\n',
        read
    )

    # Remove remaining ANSI escape sequences
    read = ansi_escape.sub('', read)

    # Remove console control characters
    read = read.replace('\x08', '')
    read = read.replace('\x07', '')
    read = read.replace('\x00', '')

    if tui:
        for j in TUI_JUNK:
            read = read.replace(j, '')

    lines = []

    for line in read.splitlines():

        line = line.strip()

        # Remove Wine diagnostic messages
        if re.match(
            r'^(?:[0-9a-f]+:){1,2}(?:fixme|warn|err|trace):',
            line,
            re.IGNORECASE
        ):
            continue

        # Remove RADV Vulkan warning
        if line.lower().startswith('warning: radv'):
            continue

        # Remove CCCaster decorative borders
        line = line.replace('*', ' ')

        # Normalise whitespace
        line = ' '.join(line.split())

        if line:
            lines.append(line)

    if preserve_lines:
        return '\n'.join(lines)

    return ' '.join(lines)

def pick_last(pattern,read):
    res = re.findall(pattern,read)
    if res != [] and res != None:
        if isinstance(res[-1],tuple):
            return [i for i in res[-1] if i != '']
        else:
            if isinstance(res[-1],str):
                return res[-1].strip()
            else:   
                return res[-1]
    else:
        return []

def get_session_info(read,spectator=False):
    e = []
    for i in error_strings:
        if i in read:
            if i == 'Latest version is' or i == 'Update?': #update prompt
                e.append("A new version of CCCaster is available. Please update by opening CCCaster.exe manually or downloading manually from concerto.shib.live.")
            else:
                e.append(i)
            logger.write('\n%s\n' % e)
    if e != []:
        return {'role': 'error','errors': e}
    # insert error message checking HERE so that we can make this all-in-one
    if spectator == False:
        session_info = {
            'role' : 'waiting',
            'delay' : pick_last(regex_network_delay,read),
            'ping' : pick_last(regex_ping,read),
            'mode' : pick_last(regex_game_mode,read),
            'rollback': pick_last(regex_rollback_frames,read)
        }
        host = pick_last(regex_player_connected,read)
        if host != []:
            session_info['role'] = 'host'
            session_info['opponent'] = host
        else:
            guest = pick_last(regex_connected_to_player,read)
            if guest != []:
                session_info['role'] = 'guest'
                session_info['opponent'] = guest
            else:
                session_info['role'] = 'unknown'
        for i in list(session_info.keys()):
            if session_info[i] == []:
                return { 'role' : 'waiting' } #force empty return if any empty keys
        print(session_info)
        return session_info             
    else:
        spec_info = pick_last(regex_spec_names,read)
        if spec_info != [] and spec_info != None:
            session_info = {
                'role' : 'spectator',
                'mode' : spec_info[0],
                'delay' : spec_info[1],
                'rollback' : spec_info[2],
                'player1' : spec_info[3],
                'char1' : spec_info[4],
                'player2' : spec_info[5],
                'char2' : spec_info[6]
            }
            print(session_info)
            return session_info
        else:
            return { 'role' : 'waiting' }

class loghelper():
    dateTimeObj = datetime.now()
    timestampStr = 'Concerto_' + \
        dateTimeObj.strftime("%d-%b-%Y-%H-%M-%S") + '.txt'

    # def write(self, s):
    #     if not os.path.isdir(PATH + 'concerto-logs'):
    #         os.mkdir(PATH + 'concerto-logs')
    #     with open(PATH + 'concerto-logs\\' + self.timestampStr, encoding='utf-8', mode='a') as log:
    #         log.write(s)
    def write(self, s):
        log_dir = Path(PATH) / 'concerto-logs'
        log_dir.mkdir(parents=True, exist_ok=True)

        log_file = log_dir / self.timestampStr

        with open(log_file, encoding='utf-8', mode='a') as log:
            log.write(s)

logger = loghelper()

# Write player name to a file.  Called when spectate mode begins.
def write_name_to_file(player_num: int, name: str):
    with open(f'p{player_num}name.txt', encoding='utf-8', mode='w') as file:
        file.write(name)
        file.close()

# Write a score of 0.  Called when spectate mode begins.
def reset_score_file(player_num: int):
    with open(f'p{player_num}score.txt', encoding='utf-8', mode='w') as file:
        file.write('0')
        file.close()

# Read the value in the file and increment it.  It can be manually reset by the user this way.
def increment_score_file(player_num: int):
    with open(f'p{player_num}score.txt', mode='r+') as file:
        try:
            score = int(file.readline())
        except ValueError:
            score = 0
        score = score+1
        file.seek(0)
        file.truncate()
        file.write(str(score))
        file.close()

# Class for reading memory on linux using libc instead of windows specific calls
class IOVec(ctypes.Structure):
    _fields_ = [
        ("iov_base", ctypes.c_void_p),
        ("iov_len", ctypes.c_size_t)
    ]

libc = ctypes.CDLL("libc.so.6", use_errno=True)

libc.process_vm_readv.argtypes = [
    ctypes.c_int,
    ctypes.POINTER(IOVec),
    ctypes.c_ulong,
    ctypes.POINTER(IOVec),
    ctypes.c_ulong,
    ctypes.c_ulong
]

libc.process_vm_readv.restype = ctypes.c_ssize_t


def linux_read_memory(pid, address, size=1):
    buffer = ctypes.create_string_buffer(size)

    local = IOVec(
        ctypes.cast(buffer, ctypes.c_void_p),
        size
    )

    remote = IOVec(
        ctypes.c_void_p(address),
        size
    )

    result = libc.process_vm_readv(
        pid,
        ctypes.byref(local),
        1,
        ctypes.byref(remote),
        1,
        0
    )

    if result < 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))
    if result != size:
        raise OSError(errno.EIO, "Incomplete game memory read")

    return int.from_bytes(buffer.raw, "little")


class Caster():

    def __init__(self, CApp):
        self.app = CApp
        self.adr = None #our IP when hosting, needed to trigger UI actions
        self.playing = False #True when netplay begins via input to CCCaster
        self.rs = -1 # Caster's suggested rollback frames. Sent to UI.
        self.ds = -1 # delay suggestion
        self.aproc = None # active caster Thread object to check for isalive()
        self.tproc = None # caster Thread object created to enter Training mode during host
        self.offline = False #True when an offline mode has been started
        self.broadcasting = False #True when Broadcasting offline has been started
        self.startup = False #True when waiting for MBAA.exe to start in offline
        self.stats = {} #dict of information we can read from memory
        self.pid = None #PID of MBAA.exe
        self._drain_lock = threading.Lock()
        self._draining = set()
        self._training_lock = threading.Lock()
        self._training_cancel = threading.Event()
        self._training_pending = False
        self._stats_lock = threading.Lock()
        self._stats_proc = None
        self._netplay_wins = 0
        self._frames_lock = threading.Lock()
        self._memory_failure = None
        self._memory_retry_at = 0.0

    def drain_caster_output(self, proc):
        """Drain remaining Wine/CCCaster output after menu automation ends."""
        try:
            # Do not drop output just because the original Wine process exits.
            # A child may still hold the PTY open; stop on EOF or after the
            # tracked process is no longer active and there is nothing to read.
            while True:
                ready, _, _ = select.select([proc.fileno()], [], [], 0.5)
                if not ready:
                    if not proc.isalive():
                        break
                    continue
                try:
                    output = proc.read(4096)
                except EOFError:
                    break
                if output:
                    logging.debug("CCCaster [%s]: %r", proc.pid, output)
        except (EOFError, OSError, ValueError) as exc:
            logging.debug("CCCaster output reader closed: %s", exc)
        finally:
            with self._drain_lock:
                self._draining.discard(proc)
            logging.info("Stopped CCCaster output reader (PID %s)", proc.pid)

    def start_output_drain(self, proc):
        """Hand off the PTY once; do not call while a menu parser is reading it."""
        if proc is None:
            return
        with self._drain_lock:
            if proc in self._draining:
                return
            self._draining.add(proc)
            try:
                threading.Thread(
                    target=self.drain_caster_output, args=(proc,), daemon=True
                ).start()
            except Exception:
                self._draining.discard(proc)
                raise

    def _read_caster_chunks(self, proc, slot='aproc'):
        """Single menu reader; stop promptly on cancellation, exit or EOF."""
        try:
            while getattr(self, slot) is proc and proc.isalive():
                ready, _, _ = select.select([proc.fileno()], [], [], 0.5)
                if ready:
                    chunk = proc.read(4096)
                    if chunk:
                        yield chunk
        except (EOFError, OSError, ValueError) as exc:
            logging.debug("CCCaster menu reader closed: %s", exc)

    def get_wine_environment(self):
        env = os.environ.copy()

        env.setdefault('WINEDEBUG', '-all')

        if getattr(sys, 'frozen', False):
            original = env.pop('LD_LIBRARY_PATH_ORIG', None)
            if original is None:
                env.pop('LD_LIBRARY_PATH', None)
            else:
                env['LD_LIBRARY_PATH'] = original
        return env

    def _spawn_process(self, command):
        logging.info("Launching: %s", command)
        logging.info("Working directory: %s", GAME_DIR)
        proc = PtyProcessUnicode.spawn(
            command, cwd=GAME_DIR, env=self.get_wine_environment(),
            dimensions=(24, 80)
        )
        # The Windows console can emit characters that are not valid UTF-8.
        # Keep the reader alive rather than losing the entire process on one.
        proc.decoder.errors = 'replace'
        return proc

    def spawn_caster(self, *args):
        executable = app_config['settings']['caster_exe'].strip()
        candidate = os.path.join(GAME_DIR, executable)
        command = [candidate] if os.path.isfile(candidate) else shlex.split(executable)
        if not command:
            raise FileNotFoundError("CCCaster executable is not configured")

        # The usual case is a Windows CCCaster executable. Also accept an
        # explicitly configured Wine command or a native executable.
        if command[0].lower().endswith('.exe'):
            wine = shutil.which('wine')
            if wine is None:
                raise FileNotFoundError("Wine executable not found")
            command.insert(0, wine)

        if any(arg.lower().endswith('.exe') for arg in command):
            if '--no-fork' not in command and '--no-fork' not in args:
                command.append('--no-fork')

        command.extend(str(arg) for arg in args)
        return self._spawn_process(command)

    def spawn_game(self):
        executable = game_path('MBAA.exe')
        if not os.path.isfile(executable):
            raise FileNotFoundError(executable)
        wine = shutil.which('wine')
        if wine is None:
            raise FileNotFoundError("Wine executable not found")
        return self._spawn_process([wine, executable])

    def _start_stats(self, proc, wins=0):
        """Only one statistics worker per main session."""
        with self._stats_lock:
            if self.aproc is not proc or self._stats_proc is proc:
                return
            self._stats_proc = proc
        def worker():
            try:
                self.update_stats(wins=wins, _proc=proc)
            finally:
                with self._stats_lock:
                    if self._stats_proc is proc:
                        self._stats_proc = None
        threading.Thread(target=worker, daemon=True).start()

    def _ui_for_session(self, proc, callback, *args):
        def invoke(dt):
            if self.aproc is proc:
                callback(*args)
        Clock.schedule_once(invoke, 0)

    def _ui_popup_text(self, proc, sc, text):
        def update():
            popup = getattr(sc, 'active_pop', None)
            if popup is not None:
                popup.modal_txt.text = text
        self._ui_for_session(proc, update)

    def _report_launch_exit(self, sc, proc, slot='aproc'):
        if getattr(self, slot) is not proc:
            return
        if slot == 'tproc':
            self.kill_host_training()
        else:
            self.kill_caster()
        sc.error_message("CCCaster exited before completing startup.")

    def validate_read(self, con):
        if "rollback:" in con or "rolback:" in con:
            conlst = con.split() # split string into list
            r = 0 #count all items before "rollback:" in list
            for i in reversed(conlst):
                if i != 'rollback:' and i != 'rolback:':
                    r += 1
                else:
                    break
            if r > 0: #if the list of items after "rollback:" > 0...
                rlst = re.sub("[^0-9]", "", ''.join(conlst[-r:])) # ...find all numbers in the list
                if len(rlst) > 0:  # ...if there's at least one number, proceed (rollback suggested frames)
                    #sanitize list: remove floats, floats with %, and whole with %s
                    con = re.sub(r'\d+\.\d+', '', con)
                    con = re.sub(r'\d+\.\d+%','',con)
                    con = re.sub(r'\d+%','',con)
                    conlst = con.split()
                    n = [i for i in re.findall(
                        '[0-9]+', ' '.join(conlst)) if int(i) < 15] #now find all whole numbers
                    if len(n) >= 2: #at least 2 numbers need to be in our filtered list
                        logger.write('\nrblst: %s\n' % rlst) #logger stuff
                        logger.write('\nn: %s\n' % n)
                        logger.write('\nVALID READ:\n%s\n' % con.split())
                        return n #return list
        return False

    def _start_online(self, sc, *args, wins=0, clear_offline=True):
        self.kill_caster()
        if clear_offline:
            self.app.offline_mode = None
        self._netplay_wins = wins
        try:
            proc = self.spawn_caster(*args)
        except (OSError, ValueError) as exc:
            sc.error_message("Unable to launch CCCaster: %s" % exc)
            return None
        self.aproc = proc
        return proc

    def _check_session_error(self, sc, proc, text, slot='aproc'):
        # check_msg retains its original external API. This version only
        # terminates the session that produced the error, not a newer session.
        errors = self._caster_errors(text)
        if not errors:
            return False
        if getattr(self, slot) is proc:
            if slot == 'tproc':
                self.kill_host_training()
            else:
                self.kill_caster()
            sc.error_message(errors)
        return True

    def _select_menu(self, sc, proc, terms, slot='aproc'):
        buffer = ""
        for chunk in self._read_caster_chunks(proc, slot):
            buffer = (buffer + chunk)[-65536:]
            text = ansi_escape.sub('', buffer)
            logger.write("\n%s\n" % chunk.split())
            if self._check_session_error(sc, proc, text, slot):
                return False
            if any(self.find_button(text.split(), term, proc) for term in terms):
                return True
        self._report_launch_exit(sc, proc, slot)
        return False

    def _publish_ip(self, sc, proc, address):
        self.adr = address
        # LobbyScreen.set_ip performs a network request; keep it on the worker.
        if sc is getattr(self.app, 'LobbyScreen', None):
            if self.aproc is proc:
                sc.set_ip(address)
        else:
            self._ui_for_session(proc, sc.set_ip, address)

    def _wait_for_host_ip(self, sc, proc):
        buffer = ""
        for chunk in self._read_caster_chunks(proc):
            buffer = (buffer + chunk)[-65536:]
            text = ansi_escape.sub('', buffer)
            if self._check_session_error(sc, proc, text):
                return None
            match = re.search(
                r'\b(?:\d{1,3}\.){3}\d{1,3}:(\d{1,5})(?=\s)',
                text
            )

            if match and 1 <= int(match.group(1)) <= 65535:
                logging.info("Detected host address: %s", match.group(0))
                self._publish_ip(sc, proc, match.group(0))
                return buffer
        self._report_launch_exit(sc, proc)
        return None

    def _wait_for_netplay(self, sc, proc, t=None, initial_output="", matchmaking=False):
        """Parse until the frame-selection prompt, then transfer PTY ownership."""
        buffer = initial_output
        base_dialog = [None]

        def update_status(status):
            popup = getattr(sc, 'active_pop', None)
            if popup is not None:
                if base_dialog[0] is None:
                    base_dialog[0] = popup.modal_txt.text
                popup.modal_txt.text = base_dialog[0] + "\n" + status

        def parse():
            text = clean_output(buffer, preserve_lines=True)
            session_info = get_session_info(text)

            if session_info['role'] == 'error':
                if self.aproc is proc:
                    self.kill_caster()
                    sc.error_message(session_info['errors'])
                return True
            if session_info['role'] != 'waiting':
                self.rs = int(session_info['rollback'])
                self.ds = max(0, int(session_info['delay']) - self.rs)
                mode = session_info['mode']
                if mode[0] == 'Training' and len(mode) == 1:
                    mode.append('0')

                if app_config['settings']['write_scores'] == '1':
                    write_name_to_file(1, 'NETPLAY P1')
                    write_name_to_file(2, 'NETPLAY P2')
                    reset_score_file(1)
                    reset_score_file(2)

                self.start_output_drain(proc)
                self._ui_for_session(
                    proc, self.ui_set_frames, sc, session_info['opponent'],
                    session_info['delay'], session_info['ping'],
                    mode[0], mode[1], t
                )
                return True
                
            return False

        if buffer and parse():
            return
        for chunk in self._read_caster_chunks(proc):
            if self.aproc is not proc:
                return
            buffer = (buffer + chunk)[-65536:]
            logger.write("\n=================================\n" + str(chunk.split()))
            if parse():
                return
            if matchmaking:
                for phrase, status in (
                    ("Hosting at server", "(Hosting, waiting for connection...)"),
                    ("Waiting for opponent", "(Waiting for opponent...)"),
                    ("Trying connection (UDP", "(Trying connection (UDP Tunnel)...)"),
                    ("Trying connection", "(Trying connection...)"),
                ):
                    if phrase in ansi_escape.sub('', chunk):
                        self._ui_for_session(proc, update_status, status)
                        break
            elif "Calculating delay" in clean_output(chunk):
                self._ui_for_session(proc, sc.calculating_delay)
        self._report_launch_exit(sc, proc)

    def matchmaking(self, sc, wins=0):
        proc = self._start_online(sc, wins=wins)
        if proc is None:
            return
        logger.write('\n== Matchmaking ==\n')
        if self._select_menu(sc, proc, ('Server',)):
            proc.write('2')
            self._wait_for_netplay(sc, proc, matchmaking=True)

    def host(self, sc, port='0', mode="Versus", t=None, wins=0):
        proc = self._start_online(
            sc, "-n", *(['-t'] if mode == "Training" else []), port, wins=wins
        )
        if proc is None:
            return
        logger.write('\n== Host ==\n')
        buffer = self._wait_for_host_ip(sc, proc)
        if buffer is not None:
            logger.write('Host IP: %s\n' % self.adr)
            self._wait_for_netplay(sc, proc, t, initial_output=buffer)

    def join(self, ip, sc, t=None, wins=0, *args):
        proc = self._start_online(sc, "-n", ip, wins=wins)
        if proc is None:
            return
        logger.write('\n== Join ==\n')
        self._wait_for_netplay(sc, proc, t)

    def ui_set_frames(self, sc, opponent_name, delay, ping, m=None, rd=None, t=None, *args):
        sc.set_frames(opponent_name, delay, ping, mode=m, rounds=rd, target=t)

    def confirm_frames(self, rf, df, *args):
        with self._frames_lock:
            proc = self.aproc
            if proc is None or self.playing or not proc.isalive():
                return
            # Stop only the separate temporary training session.
            self.kill_host_training()
            if self.aproc is not proc:
                return
            try:
                proc.write(str(rf))
                proc.write('\x0D')
                time.sleep(0.5)
                if self.aproc is not proc or not proc.isalive():
                    return
                proc.write(str(df))
                proc.write('\x0D')
                self.playing = True
                self.start_output_drain(proc)
                self._start_stats(proc, wins=self._netplay_wins)
            except (EOFError, OSError, ValueError) as exc:
                logging.warning("Could not confirm CCCaster frames: %s", exc)

    def watch(self, ip, sc, *args):
        proc = self._start_online(sc, "-n", "-s", ip, clear_offline=False)
        if proc is None:
            return
        self.broadcasting = True
        logger.write('\n== Watch %s ==\n' % ip)
        buffer = ""
        for chunk in self._read_caster_chunks(proc):
            buffer = (buffer + chunk)[-65536:]
            text = clean_output(buffer)
            if self._check_session_error(sc, proc, text):
                return
            session_info = get_session_info(text, spectator=True)
            if session_info['role'] == 'spectator':
                proc.write('1')
                self.start_output_drain(proc)
                self._start_stats(proc)
                if app_config['settings']['write_scores'] == '1':
                    write_name_to_file(1, session_info['player1'])
                    write_name_to_file(2, session_info['player2'])
                    reset_score_file(1)
                    reset_score_file(2)
                self._ui_popup_text(
                    proc, sc,
                    "Spectating %s mode (%s delay, %s rollback)\n"
                    "%s %s vs %s %s\n(Tap the spacebar to toggle fast-forward)" % (
                        session_info['mode'], session_info['delay'], session_info['rollback'],
                        session_info['player1'], session_info['char1'],
                        session_info['player2'], session_info['char2']
                    )
                )
                return
        self._report_launch_exit(sc, proc)

    def broadcast(self, sc, port='0', mode="Versus"):
        proc = self._start_online(
            sc, "-n", "-b", *(['-t'] if mode == "Training" else []), port,
            clear_offline=False
        )
        if proc is None:
            return
        if app_config['settings']['write_scores'] == '1':
            write_name_to_file(1, 'LOCAL P1')
            write_name_to_file(2, 'LOCAL P2')
            reset_score_file(1)
            reset_score_file(2)
        self.broadcasting = True
        logger.write('\n== Broadcast %s ==\n' % mode)
        if self._wait_for_host_ip(sc, proc) is not None:
            self.start_output_drain(proc)
            self._start_stats(proc)

    def _run_offline_mode(self, sc, key, title, player_names=None, stats=False):
        self.kill_caster()
        self.startup = True
        if player_names and app_config['settings']['write_scores'] == '1':
            for player, name in enumerate(player_names, 1):
                write_name_to_file(player, name)
                reset_score_file(player)
        try:
            proc = self.spawn_caster()
        except (OSError, ValueError) as exc:
            self.startup = False
            sc.error_message("Unable to launch CCCaster: %s" % exc)
            return
        self.aproc = proc
        logger.write('\n== %s ==\n' % title)
        if self._select_menu(sc, proc, ('Offline', 'Ofline')):
            # Retain the tested training pattern: select offline and send
            # the mode number, then continuously drain the process output.
            proc.write(str(key))
            self.start_output_drain(proc)
            self.flag_offline(sc, stats=stats)

    def training(self, sc):
        self._run_offline_mode(sc, '1', 'Training')

    def local(self, sc):
        self._run_offline_mode(sc, '2', 'Local VS', ('LOCAL P1', 'LOCAL P2'))

    def cpu(self, sc):
        self._run_offline_mode(sc, '3', 'CPU VS')

    def tournament(self, sc):
        self._run_offline_mode(sc, '4', 'Tournament VS', ('LOCAL P1', 'LOCAL P2'))

    def replays(self, sc):
        self._run_offline_mode(sc, '5', 'Replay Theater', ('REPLAY P1', 'REPLAY P2'), stats=True)

    def trials(self, sc):
        self._run_offline_mode(sc, '6', 'Trials')

    def host_training(self, sc, *args):
        # This is bound directly to a Kivy button, so never block the UI thread.
        # It must not change the main session's flags or dismiss its popup.
        with self._training_lock:
            if self._training_pending:
                return
            if self.tproc is not None:
                if self.tproc.isalive():
                    return
                self._terminate_pty(self.tproc)
                self.tproc = None
            self._training_pending = True
            cancel = self._training_cancel = threading.Event()

        def worker():
            proc = None
            try:
                proc = self.spawn_caster()
                with self._training_lock:
                    if cancel.is_set():
                        self._terminate_pty(proc)
                        return
                    self.tproc = proc
                logger.write('\n== Host Training ==\n')
                if self._select_menu(sc, proc, ('Offline', 'Ofline'), 'tproc'):
                    if self.tproc is proc and not cancel.is_set():
                        proc.write('1')
                        self.start_output_drain(proc)
            except (EOFError, OSError, ValueError) as exc:
                logging.warning("Could not start host training: %s", exc)
                if proc is not None and self.tproc is proc:
                    self.kill_host_training()
                if not cancel.is_set():
                    sc.error_message("Unable to start host training: %s" % exc)
            finally:
                with self._training_lock:
                    if self._training_cancel is cancel:
                        self._training_pending = False
        threading.Thread(target=worker, daemon=True).start()

    def standalone(self, sc):
        self.kill_caster()
        self.startup = True
        try:
            proc = self.spawn_game()
        except (OSError, ValueError) as exc:
            self.startup = False
            sc.error_message("Unable to launch MBAA.exe: %s" % exc)
            return
        self.aproc = proc
        # No CCCaster menu is involved, so start draining immediately.
        self.start_output_drain(proc)
        self.flag_offline(sc, stats=False)

    def find_button(self,read,term,proc):
        current_btn = None
        if term in read:
            for i in read:
                if i == term and current_btn != None:
                    proc.write(current_btn)
                    time.sleep(0.1)
                    return True
                else:
                    btn = re.findall(caster_button,i)
                    if len(btn) != 0:
                        current_btn = btn[0].replace('[','')
                        current_btn = current_btn.replace(']','') 
            return False
        else:
            return False

    def flag_offline(self, sc, stats=True):
        proc = self.aproc
        if proc is None:
            return
        # Process discovery is not the same as game readiness, but matches
        # the tested training behavior. Do not wait indefinitely on failure.
        deadline = time.monotonic() + 60
        while self.aproc is proc and proc.isalive():
            pid = self.find_game_pid()
            if pid is not None:
                self.startup = False
                self.offline = True
                self.pid = pid
                if stats:
                    self._start_stats(proc)
                self._ui_for_session(proc, sc.dismiss_active_pop)
                return
            if time.monotonic() >= deadline:
                break
            time.sleep(0.1)
        if self.aproc is proc:
            self.kill_caster()
            sc.error_message("MBAACC did not start.")

    @staticmethod
    def _is_game_process(process):
        name = (process.info.get('name') or '').lower()
        args = process.info.get('cmdline') or []
        argv0 = args[0].replace(chr(92), '/').rsplit('/', 1)[-1].lower() if args else ''
        return (
            process.info.get('pid') != os.getpid()
            and process.info.get('status') != psutil.STATUS_ZOMBIE
            and (name == 'mbaa.exe' or argv0 == 'mbaa.exe')
        )

    @staticmethod
    def _descendant_pids(proc):
        if proc is None:
            return set()
        try:
            return {proc.pid} | {child.pid for child in psutil.Process(proc.pid).children(recursive=True)}
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            return set()

    def find_game_pid(self):
        # Do not match Concerto's CLI arguments or arbitrary Wine commands.
        # If there are multiple Wine game processes, prefer our main PTY's
        # descendants and never choose an ambiguous or host-training game.
        candidates = []
        main_pids = self._descendant_pids(self.aproc)
        training_pids = self._descendant_pids(self.tproc)
        for proc in psutil.process_iter(['pid', 'name', 'cmdline', 'status', 'uids']):
            try:
                uids = proc.info.get('uids')
                if uids is None or uids.real != os.getuid():
                    continue
                if self._is_game_process(proc) and proc.pid not in training_pids:
                    candidates.append(proc.pid)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        owned = [pid for pid in candidates if pid in main_pids]
        if len(owned) == 1:
            return owned[0]
        # Wine sometimes reparents its Windows processes. Only use the global
        # fallback with a single candidate and no parallel training session.
        if not owned and len(candidates) == 1 and self.tproc is None and not self._training_pending:
            return candidates[0]
        return None

    def find_pid(self):
        if self.pid is not None:
            try:
                process = psutil.Process(self.pid)
                if process.is_running() and process.status() != psutil.STATUS_ZOMBIE:
                    name = process.name().lower()
                    args = process.cmdline()
                    arg0 = args[0].replace(chr(92), '/').rsplit('/', 1)[-1].lower() if args else ''
                    if name == 'mbaa.exe' or arg0 == 'mbaa.exe':
                        return True
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
            self.pid = None
        self.pid = self.find_game_pid()
        return self.pid is not None

    def update_stats(self,once=False,wins=0, _proc=None):
        active_proc = self.aproc if _proc is None else _proc
        # Used to update presence only on state change 
        state = None
        p1wins = 0
        p2wins = 0
        p1_set_wins = 0
        p2_set_wins = 0
        replay_dir = Path(GAME_DIR) / 'ReplayVS'
        replay_count = len(list(replay_dir.iterdir())) if replay_dir.exists() else 0 #to check for set limit conditions
        menu_value = None #set to menucount addr when entering retry screen 
        while True:
            if active_proc is None or self.aproc is not active_proc:
                break
            if self.find_pid():
                stats = {
                    "state": self.read_memory(0x54EEE8),
                    "p1char": self.read_memory(0x74D8FC),
                    "p1moon": self.read_memory(0x74D900),
                    "p1color": self.read_memory(0x74D904),
                    "p2char": self.read_memory(0x74D920),
                    "p2moon": self.read_memory(0x74D924),
                    "p2color": self.read_memory(0x74D928),
                    "p1wins": self.read_memory(0x559550),
                    "p2wins": self.read_memory(0x559580),
                    "towin": self.read_memory(0x553FDC),
                    "menucount" : self.read_memory(0x767440)
                }
                if any(value is None for value in stats.values()):
                    if once:
                        break
                    time.sleep(0.5)
                    continue
                if self.aproc is not active_proc:
                    break
                self.stats = stats
                if self.app.discord is True and 'presence' in globals():
                # Check if in game once
                    if self.stats["state"] == 1 and self.stats["state"] != state:
                        p1_char = "%s-" % MOON[self.stats["p1moon"]] + CHARACTER[self.stats["p1char"]]
                        p2_char = "%s-" % MOON[self.stats["p2moon"]] + CHARACTER[self.stats["p2char"]]
                        if self.broadcasting:
                            mode = self.app.offline_mode
                            if mode.lower() == 'spectating':
                                mode = "Spectating %s vs %s" % (p1_char, p2_char)
                            if self.app.mode.lower() == 'public lobby':
                                presence.broadcast_game(mode, self.stats["p1char"], p1_char, self.stats["p2char"], p2_char, lobby_id=self.app.LobbyScreen.code)
                            else:
                                presence.broadcast_game(mode, self.stats["p1char"], p1_char, self.stats["p2char"], p2_char)
                        else:
                            if self.app.mode.lower() == 'public lobby':
                                if self.app.offline_mode != None:
                                    if self.app.offline_mode.lower() == 'training' or self.app.offline_mode.lower() == 'replay theater':
                                        presence.single_game(self.app.offline_mode, p1_char, self.stats["p1char"], self.stats["p1moon"],lobby_id=self.app.LobbyScreen.code)
                                    else:
                                        presence.offline_game(self.app.offline_mode, p1_char, self.stats["p1char"], p2_char, self.stats["p2char"],lobby_id=self.app.LobbyScreen.code)
                                else:
                                    if self.app.LobbyScreen.global_lobby is True:
                                        presence.global_lobby_game(self.app.LobbyScreen.opponent, char1_name=p1_char, char1_id=self.stats["p1char"], char2_name=p2_char, char2_id=self.stats["p2char"])     
                                    else:
                                        presence.public_lobby_game(self.app.LobbyScreen.code, self.app.LobbyScreen.opponent, char1_name=p1_char, char1_id=self.stats["p1char"], char2_name=p2_char, char2_id=self.stats["p2char"])     
                            else:
                                if self.app.offline_mode != None:
                                    if self.app.offline_mode.lower() == 'training' or self.app.offline_mode.lower() == 'replay theater':
                                        presence.single_game(self.app.offline_mode, p1_char, self.stats["p1char"], self.stats["p1moon"])
                                    else:
                                        presence.offline_game(self.app.offline_mode, p1_char, self.stats["p1char"], p2_char, self.stats["p2char"])
                                else:
                                    if self.app.mode.lower() == 'private lobby':
                                        presence.online_game(self.app.mode, self.app.LobbyScreen.opponent, char1_name=p1_char, char1_id=self.stats["p1char"], char2_name=p2_char, char2_id=self.stats["p2char"])
                                    else:
                                        if self.tproc == None:
                                            presence.online_game(self.app.mode, self.app.OnlineScreen.opponent, char1_name=p1_char, char1_id=self.stats["p1char"], char2_name=p2_char, char2_id=self.stats["p2char"])
                                        elif not self.tproc.isalive():
                                            presence.online_game(self.app.mode, self.app.OnlineScreen.opponent, char1_name=p1_char, char1_id=self.stats["p1char"], char2_name=p2_char, char2_id=self.stats["p2char"])
                        state = self.stats["state"]
                    # Check if in character select once
                    elif self.stats["state"] == 20 and self.stats["state"] != state:
                        if self.app.mode.lower() == 'public lobby':
                            presence.character_select(self.app.mode,lobby_id=self.app.LobbyScreen.code)
                        else:
                            presence.character_select(self.app.mode)
                        state = self.stats["state"]
                if app_config['settings']['write_scores'] == '1':
                    mode = self.app.offline_mode or ''
                    if self.app.mode.lower() == 'direct match' or mode.lower() == 'spectating' or mode.lower() == 'tournament vs' or mode.lower() == 'local vs' or mode.lower() == 'replay theater':
                        try:
                            if self.stats["p1wins"] > p1wins and self.stats["p1wins"] == self.stats["towin"]:
                                increment_score_file(1)
                                p1_set_wins += 1
                            if self.stats["p2wins"] > p2wins and self.stats["p2wins"] == self.stats["towin"]:
                                increment_score_file(2)
                                p2_set_wins += 1
                            p1wins = self.stats["p1wins"]
                            p2wins = self.stats["p2wins"]
                        except TypeError:
                            pass
                #this is for set limit reaching, not implemented in UI yet
                if self.stats['state'] == 5 and wins != 0 and (p1_set_wins >= wins or p2_set_wins >= wins):
                    #menustate diff is <2 if replay save is on, <1 if off
                    #we also check if the replay folder item count has incremented just to be sure
                    if menu_value == None:
                        menu_value = self.stats['menucount']
                    else:
                        diff = self.stats['menucount'] - menu_value
                        if (diff >= 2 or diff >= -1) and caster_config['settings']['autoReplaySave'] == '1' and replay_dir.is_dir() and len(list(replay_dir.iterdir())) > replay_count:
                            #print("Set limit reached, auto replay save found. Killing in 3...")
                            time.sleep(3)
                            if self.aproc is active_proc:
                                self.kill_caster()
                        elif (diff >= 1 or diff >= -1) and caster_config['settings']['autoReplaySave'] == '0':
                            #print("Set Limit reached, no auto replay save. Killing in 5...")
                            time.sleep(5)
                            if self.aproc is active_proc:
                                self.kill_caster()
                    
                    #if caster_config['settings']['autoReplaySave'] == '1':
                    #    if replay_dir.is_dir() and len(list(replay_dir.iterdir())) > replay_count:
                    #        
                    #    else:
                    #        print("Set limit reached, auto replay save. Waiting...")
                    #else:
            if once:
                break
            else:
                time.sleep(0.5)

    def read_memory(self, addr):
        if not self.find_pid():
            return None
        pid = self.pid
        if self._memory_failure is not None and self._memory_failure[0] == pid:
            if time.monotonic() < self._memory_retry_at:
                time.sleep(0.01)
                return None

        try:
            value = linux_read_memory(pid, addr)
            self._memory_failure = None
            self._memory_retry_at = 0.0
            return value
        except OSError as exc:
            failure = (pid, exc.errno)
            if failure != self._memory_failure:
                logging.warning("READ MEMORY (PID %s): %s", pid, exc)
            self._memory_failure = failure
            # Memory statistics are optional; do not require security changes
            # or flood the logs if the kernel denies access.
            self._memory_retry_at = time.monotonic() + 2.0
            return None

    @staticmethod
    def _terminate_pty(proc):
        if proc is None:
            return
        # Record only the process's actual descendants before terminating it.
        # Never use a global taskkill/wineserver kill or kill an arbitrary game.
        try:
            children = psutil.Process(proc.pid).children(recursive=True)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            children = []
        for child in reversed(children):
            try:
                if child.name().lower() == 'mbaa.exe':
                    child.terminate()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        try:
            if proc.isalive():
                proc.terminate(force=True)
        except (EOFError, OSError, ValueError) as exc:
            logging.warning("Failed to terminate CCCaster: %s", exc)
        finally:
            try:
                proc.close(force=True)
            except (EOFError, OSError, ValueError):
                pass

    def kill_host_training(self):
        with self._training_lock:
            self._training_cancel.set()
            proc = self.tproc
            self.tproc = None
        if proc is not None:
            self._terminate_pty(proc)

    def kill_caster(self):
        self.adr = None
        self.rs = -1
        self.ds = -1
        proc = self.aproc
        killed = proc is not None
        # Clear the reference before stopping the old process so its reader
        # cannot continue parsing output against the next session.
        self.aproc = None
        self.kill_host_training()
        self._terminate_pty(proc)

        self.startup = False
        self.offline = False
        self.broadcasting = False
        self.playing = False
        self.pid = None
        self.stats = {}
        self._memory_failure = None
        self._memory_retry_at = 0.0
        if self.app.discord is True and 'presence' in globals():
            if self.app.LobbyScreen.type != None:
                if self.app.LobbyScreen.type.lower() == 'public':
                    self.app.mode = 'Public Lobby'
                    if self.app.LobbyScreen.global_lobby is True:
                        presence.global_lobby()
                    else:
                        presence.public_lobby(self.app.LobbyScreen.code)
                elif self.app.LobbyScreen.type.lower() == 'private':
                    self.app.mode = 'Private Lobby'
                    presence.private_lobby()
            else:
                if killed:
                    self.app.mode = 'Menu'
                    presence.menu()

    def _caster_errors(self,s):
        e = []
        for i in error_strings:
            if i in s:
                if i == 'Latest version is' or i == 'Update?': #update prompt
                    e.append(localize("ERR_UPDATE_CCCASTER"))
                else:
                    e.append(i)
                logger.write('\n%s\n' % e)
        return e

    def check_msg(self, s):
        errors = self._caster_errors(s)
        if errors:
            self.kill_caster()
        return errors
