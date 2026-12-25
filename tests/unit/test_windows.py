"""Kinobu's windows opened for real, with no screen, in a session and a home of nobody's (tests/desktop/windows.sh and windows.py)."""

import contextlib
import os
import re
import shutil
import signal
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from kinobu.paths import ROOT

from . import PRIVATE


def windows(case: str, *args: str) -> str:
    """What a case of windows.py says, with what GTK complains of."""
    with tempfile.TemporaryDirectory(prefix="kinobu-windows-", ignore_cleanup_errors=True) as home:
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C.UTF-8", "HOME": home, "KINOBU_TEST_HOME": home,
               "KINOBU_NO_DOWNLOAD": "1", "XDG_CONFIG_HOME": f"{home}/.config", "XDG_DATA_HOME": f"{home}/.local/share",
               "XDG_CACHE_HOME": f"{home}/.cache", "XDG_STATE_HOME": f"{home}/.local/state", "XDG_RUNTIME_DIR": f"{home}/run",
               PRIVATE: "1", "GDK_DEBUG": "no-portals", "ADW_DISABLE_PORTAL": "1"}         # nobody's session has no portals to start
        Path(home, "run").mkdir(mode=0o700)
        with subprocess.Popen(["dbus-run-session", "--", "bash", str(ROOT / "tests/desktop/windows.sh"), "tests/desktop/windows.py", case, *args],
                              env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=ROOT, start_new_session=True) as trial:
            try:
                return trial.communicate(timeout=60)[0]
            finally:
                with contextlib.suppress(ProcessLookupError):       # one that waits for ever is not left behind
                    os.killpg(trial.pid, signal.SIGKILL)


@unittest.skipUnless(shutil.which("dbus-run-session") and shutil.which("gtk4-broadwayd"), "needs a GNOME desktop's dbus-run-session and GTK's Broadway")
class TestWindows(unittest.TestCase):
    """Each app opens, and does what is asked of it."""

    def test_seasons(self):
        """A theme of the person's that is not right does not stop it, nor a cursor's file that was cut; what they called it is shown as
        it is; a second call opens its page in the same window."""
        out = windows("seasons")
        self.assertIn("('wrong: name must be a text in quotes, of one line', False)", out)
        self.assertRegex(out, r"said: .*'ended: \[palettes.polar-night\] terminal must be a text in quotes, of one line")
        self.assertIn("cards: ['catppuccin', 'gruvbox', 'kinobu', 'macos', 'nord', 'rock', 'rose-pine', 'tokyo-night', 'windows']", out)
        self.assertIn("samples of a page that nobody sees: 0", out)
        self.assertIn("a photo that was turned: 512 1024 one that is gone: None", out)
        self.assertIn("pages: cursors wallpapers icons windows: 1", out)
        self.assertIn("while it works: False False", out)
        self.assertRegex(out, r"applied: \[\('Rock & <Roll> · Polar Night[^']*', False\)\] \('rock', 'polar-night'\) in use: True")
        self.assertNotRegex(out, "markup|Traceback|CRITICAL")

    def test_seasons_pressed(self):
        """Each of its controls asks for one thing and stays as it was put; what others change is seen; the last picture asked for is the
        one that stays; and what was asked for is done though the window is closed."""
        out = windows("pressed")
        for line in ("icons of their own: 1 (True, False)", "icons of the theme: 1 (False, True)", "fonts of their own: 1 False",
                     "larger letters: 1 ('13', 13.0)", "no sound: 1 ('off', False)", "panels: 1 ('off', False)",
                     "what others did is seen: in use: True | another palette can be chosen, and stays: polar-night True",
                     "a font of GNOME's Settings: 17.0 False",
                     "the cards again: snow-storm light polar-night",
                     "a colour of the light palette, with GNOME in dark: 1 ('#3B5B8A', ('mine', 'snow-storm'), 'dark', 'polar-night')",
                     "of two pictures, the last one that was asked for: second.png 1",
                     "closed too soon: False False 1 and what was asked for is done: {'first.png'}"):
            self.assertIn(f"{line}\n", out)
        self.assertNotRegex(out, "markup|Traceback|CRITICAL")

    def test_seasons_kept(self):
        """What was edited is not lost, a cut in the connection has a way on; with the keyboard, a screen reader and a small screen."""
        out = windows("kept")
        for line in ("its least width, with a long name and large letters: True", "named for who does not see: True True",
                     "used with the keyboard, it goes on beside it: False True", "the editor's least height: True to be closed: True",
                     "closed with changes, it asks: Save the changes?",
                     "not saved: ['It could not be applied', ' Permission denied'] {'accent': '#88AAFF'} True False", "saved: #88AAFF left 0",
                     "cut: status True again: grid 1 more, cut: True again: 2 False",
                     "a picture, by the keyboard: True large: Look at the internet connection Try again"):
            self.assertIn(f"{line}\n", out)
        self.assertNotRegex(out, "markup|Traceback|CRITICAL")

    def test_gate(self):
        """All of what is asked, in a window that does not move under the pointer; nothing answers by itself nor too soon."""
        out = windows("gate")
        for lines, more in ((1, False), (8, False), (30, True), (3000, True)):
            self.assertIn(f"gate, {lines} lines: whole: True its size at once: True more below: {more} with the keyboard: None too soon: ''\n", out)
        for line in ("gate, by keyboard: ['In terminal', 'Deny', 'Label', 'Allow', 'In terminal'] a letter: NoneType Ctrl+C: In terminal In terminal Space: In terminal",
                     "gate, just after a letter: '' a moment later: allow", "gate, tabs: in time: True its width: True ",
                     "gate, hexadecimal: in time: True its width: True ", "gate, a carriage return: in time: True its width: True 'rm x⟨U+000D⟩ls\\nend'"):
            self.assertIn(f"{line}\n", out)
        self.assertNotRegex(out, "markup|Traceback|CRITICAL")

    def test_the_small_ones(self):
        """Grove's touchpad, notices and face unlock, the window of the drives, Trail and Sprout: with the keyboard alone, with letters of twice their size, and
        with what goes wrong in each one."""
        with ThreadPoolExecutor() as at_once:                     # each Grove in a session of its own: there is only one in each
            out = "".join(at_once.map(windows, ("ripple", "echo", "iris", "repair,trail,sprout")))
        for line in ("ripple, big letters: fits | by keyboard: 13", "ripple, as the file says: Lock the screen | 0", "ripple, the hand: All apps Nothing",
                     'ripple, the file: {"later": 1, "gestures": {"3-up": "explode", "5-up": "apps", "4-down": "lock", "4-pinch": "apps", "4-up": "terminal", "3-sides": "windows"}}',
                     "ripple, what Willow did is seen: Terminal", "ripple, all of GNOME: {} 0 False",
                     "ripple, not kept: 0 ['It could not be saved: the disk may be full']", "ripple, a speed: 50 log out: True", "ripple, closed at once: 60 True",
                     "ripple, a wheel over the speed: none",
                     "ripple, a touchpad: False ['No touchpad was found', 'Connect one and its gestures will appear here.']",
                     "ripple, a touchpad: True ['Choose what happens when you swipe, close or open your fingers on the touchpad. It works as soon as you choose it.', 'Three fingers']",
                     "echo, log_out: Log out and in once so that these notices start working. | None",
                     "echo, part_off: Kinobu's part in GNOME is off, and this does not work without it | Turn it on",
                     "echo, part_old: Kinobu's part in GNOME is not made for this version of GNOME yet | ", "echo, it works: False | ", "echo, turned on: True",
                     "echo, big letters: fits | by keyboard: 16", "echo, the file: {'off': ['of a newer one', 'disk'], 'agent_sounds': False}",
                     "echo, heard: agent-finished.oga",
                     "repair, big letters: fits | by keyboard: 3", "repair, failed: ['R&D <2026>', 'It could not be repaired here. Plug it into a Windows computer, open "
                     "its Properties > Tools and choose Check.'] ['Close']", "repair, done: ['It opens again', 'R&D <2026>'] ['Close', 'Open folder']",
                     "repair, gone: ['The drive is no longer plugged in']",
                     "iris: none", "iris, a camera and no face unlock: not here None", "iris, a camera: face | big letters: fits | by keyboard: 2", "iris, meanwhile: True True False False",
                     "iris, not seen: ('Look at the camera', 'The picture is too dark. Come closer, or the infrared light of this camera does not work in Linux.')",
                     "iris, added: ('Your face opens the lock screen', 'Done: your face opens the lock screen. Try it with Super+L.') True",
                     "iris, deleted: True | what was asked, and the camera then: [('add', False), ('add', False), ('clear', False)]",
                     "iris, the screen is locked: the camera is off None", "iris, closed: the camera is off 2", "repair, closed while it works: True",
                     "trail: ['Windows', 'Files & <folders>', 'Super_+_Shift_+_F  or  Alt_+_F4', 'Trail', 'Keyboard shortcuts'] | big letters: fits | by keyboard: 5",
                     "trail, the key again: []", "sprout, big letters: fits | by keyboard: 2", "sprout, the colour of its words: #ff8000",
                     "sprout, Ubuntu's logo in a pack that has none: distributor-logo-symbolic", "sprout, at first: False Next True",
                     "sprout, Next twice: (True, 'Next', True)", "sprout, one more than there are, before the last one is there: (True, 'Get started', True) True",
                     "sprout, its end: False False"):
            with self.subTest(line=line):
                self.assertIn(f"{line}\n", out)
        self.assertNotRegex(out, "markup|Traceback|CRITICAL")

    def test_startup(self):
        """What opens at the login: each entry as it is, whoever wrote it; each change goes to its file and to nothing else; what is half
        typed is not lost, what is wrong is told, and what is taken out comes back."""
        out = windows("startup")
        for line in ("['Bad: Its file is not well written: it does not open !', 'Gone: Not installed any more: it does not open !', 'Mine: Opens 10 seconds after you log in', "
                     "'Off: Off: it does not open', 'Spotify & <co>: It opens twice: “Twice” opens the same !', 'Twice: It opens twice: “Spotify & <co>” opens the same !']",
                     "its command is shown: {'spotify': False, 'mine': True, 'twice': False} true --mine | one not well written, only out: False False True", "while a wait is chosen: 10 25.0",
                     "waits: Command(words=('true', '--mine'), line='', wait=25) | on: Off: Opens when you log in | still open: True",
                     "a link: False 0 Command(words=('true', '--spotify'), line='', wait=5)",
                     "only one of the two: ['Twice: Off: it does not open'] ['Spotify & <co>: Opens 5 seconds after you log in']",
                     "another command: true --mine ['Something is missing in the command: look for a quotation mark that is not closed.']",
                     "another command: true --mine ['This computer has no program with that name: look at the first word.']", "another command: cd /tmp && true ",
                     "half typed: half ty | another's: New: Opens when you log in", "not kept: True ['It could not be saved: the disk may be full']",
                     "taken out: 6 False and back: 7 true --new", "to be added: ['Ñandú & <co>', 'Notes & <co>'] | looked for: ['Ñandú & <co>'] none",
                     "an app: Command(words=('true', '--Ñandú'), line='', wait=0) True",
                     "a command: ready: False True Something is missing in the command: look for a quotation mark that is not closed. False",
                     "added: ['Copy <my> notes: Opens when you log in'] cd ~ && true $HOME", "closed at once: 3"):
            with self.subTest(line=line):
                self.assertRegex(out, rf"(?m)^startup(, |: ){re.escape(line)}$")
        self.assertIn("startup, big letters: fits | by keyboard: 14 | named: True\n", out)
        self.assertNotRegex(out, "markup|Traceback|CRITICAL")

    def test_grove(self):
        """One window for all: a section is made when it is seen; a second call, the arrows and a press bring another one; only the one that
        is seen is in use, for the camera; and closed while a theme is put on, that ends."""
        out = windows("grove")
        for line in ("grove: ['Look', 'Notices', 'Startup apps', 'Touchpad', 'Face unlock'] | made: ['look'] | seen: look",
                     "grove, asked for touchpad | touchpad None windows: 1 in the column: Touchpad | in use: ['touchpad']",
                     "grove, asked for look icons | look icons windows: 1 in the column: Look | in use: ['look']",
                     "grove, asked for nothing | look icons windows: 1 in the column: Look | in use: ['look']",
                     "grove, asked for face | face None windows: 1 in the column: Face unlock | in use: ['face']",
                     "grove, with the arrows: look notices startup touchpad face",
                     "grove, narrow: the tabs below: True None | the page over the column: True | an arrow brings nothing: False | a press does: True look",
                     "grove, wide again: False True", "grove, closed while a theme is put: False 1 | the speed that was being moved: 65", "grove, and it is put: nord"):
            with self.subTest(line=line):
                self.assertIn(f"{line}\n", out)
        self.assertEqual([line.rpartition(": ")[2] for line in out.splitlines() if "by keyboard" in line], ["12", "40", "40", "40", "2", "16", "3"])
        self.assertEqual(out.count("grove, big letters: fits |"), 7)
        self.assertNotRegex(out, "markup|Traceback|CRITICAL")

    def test_half(self):
        """Apart, for they have the names of the others: a window that fails while it is made is told, and its program ends."""
        self.assertIn("half, repair sdb1: ['Grove', 'Grove', 'Grove', 'Kinobu']\n", windows("half"))

    def test_willows_settings(self):
        """Each choice changes what is kept and nothing else, once; what is not known has no row; what was half written is kept when it closes."""
        out = windows("settings")
        for line in ("no models yet: False False", "the way: {'mode': 'custom'} True True",
                     "a model: {'custom': {'model': 'opus', 'effort': 'high'}} an effort: {'custom': {'model': 'opus', 'effort': 'low'}}",
                     "the engine: ['engine', 'voice'] True | a voice: ['voice']", "listen: it is heard", "the calendar: {'calendar': 'b'} | it goes on: False",
                     "the plan: False True", "a key: {'pay': 'key'} True True", "by keyboard: True half written, and closed: 'like a pirate'"):
            self.assertIn(f"settings, {line}\n", out)
        self.assertNotRegex(out, "markup|Traceback|CRITICAL")

    def test_asked_of_gnome(self):
        """A screenshot with its yes and its no; a notice whose click brings the terminal with leave to take the keyboard, or an app that
        is gone; one that is closed; and one that brings nothing, which waits for nobody."""
        out = windows("asked")
        self.assertIn("asked, yes: (0, '~/yes/x.png') True left in its place: False\n", out)
        self.assertIn("asked, no: (1, 'Error: no screenshot (the permission was refused, or nobody answered)') False", out)
        self.assertEqual(out.count("(0, '') 7"), 4)
        self.assertEqual(out.count("terminal: {'activation-token': 'a-token', 'desktop-startup-id': 'a-token'}"), 1)
        self.assertIn("a click &lt;b&gt;a&lt;/b&gt; &amp; b", out)
        self.assertNotIn("Traceback", out)

    def test_willow(self):
        """The keyboard stays where it is, what is typed waits for whoever types it, and a question that is up is not another one."""
        out = windows("willow")
        for line in ("buttons with neither a text nor a name: []", "a word under its line leaves the keyboard on: Mute the microphone", "typing: paused entry",
                     "  the microphone is muted: muted 'Dentista el lunes con la doctora Ruiz, calle' entry",
                     "  the microphone is heard again: paused 'Dentista el lunes con la doctora Ruiz, calle' entry",
                     "ten minutes looking for the address: paused 'Dentista el lunes con la doctora Ruiz, calle'",
                     "the key: listening '' nothing", "a minute with nothing in the entry: closed",
                     "a card, with a cough and another tool that ends: True True True 200.0", "after its yes: None ['El sonido, al 30 %']"):
            self.assertIn(f"{line}\n", out)
        self.assertNotRegex(out, "Traceback|CRITICAL")
