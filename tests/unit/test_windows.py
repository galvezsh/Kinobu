"""Kinobu's windows opened for real, with no screen, in a session and a home of nobody's (tests/desktop/windows.sh and windows.py)."""

import os
import shutil
import subprocess
import tempfile
import unittest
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
        done = subprocess.run(["dbus-run-session", "--", "bash", str(ROOT / "tests/desktop/windows.sh"), "tests/desktop/windows.py", case, *args],
                              env=env, capture_output=True, text=True, check=False, timeout=120, cwd=ROOT)
    return done.stdout + done.stderr


@unittest.skipUnless(shutil.which("dbus-run-session") and shutil.which("gtk4-broadwayd"), "needs a GNOME desktop's dbus-run-session and GTK's Broadway")
class TestWindows(unittest.TestCase):
    """Each app opens, and does what is asked of it."""

    def test_seasons(self):
        """A theme of the person's that is not right does not stop it, nor a cursor's file that was cut; what they called it is shown as
        it is; a second call opens its page in the same window."""
        out = windows("seasons")
        self.assertIn("said: [('wrong: name must be a text in quotes', False)]", out)
        self.assertIn("cards: ['catppuccin', 'gruvbox', 'kinobu', 'macos', 'nord', 'rock', 'rose-pine', 'tokyo-night', 'windows']", out)
        self.assertIn("pages: cursors sounds icons windows: 1", out)
        self.assertIn("while it works: False False", out)
        self.assertRegex(out, r"applied: \[\('Rock & <Roll> · Polar Night[^']*', False\)\] \('rock', 'polar-night'\) in use: True")
        self.assertNotRegex(out, "markup|Traceback|CRITICAL")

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
