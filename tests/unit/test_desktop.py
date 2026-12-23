"""Themes applied for real on a private desktop session (tests/desktop/themes-apply.sh): its own D-Bus,
a fake home and its own dconf database, all set before the bus starts (AGENTS.md: a private bus is not
isolation by itself). The real settings are compared before and after."""

import hashlib
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from kinobu.paths import ROOT

SCRIPT = ROOT / "tests" / "desktop" / "themes-apply.sh"
TOOLS = ("dbus-run-session", "dconf", "gsettings")


def real_settings() -> str:
    """A fingerprint of the real dconf database."""
    dump = subprocess.run(["dconf", "dump", "/"], capture_output=True, check=False).stdout
    return hashlib.sha256(dump).hexdigest()


@unittest.skipUnless(all(shutil.which(t) for t in TOOLS), "needs a GNOME desktop's dbus-run-session, dconf, gsettings")
class TestThemesOnADesktop(unittest.TestCase):
    """What GNOME and the files get when themes are applied."""

    @classmethod
    def setUpClass(cls):
        """Run the script once in its private session."""
        cls.fake = tempfile.mkdtemp(prefix="kinobu-desktop-")
        cls.before = real_settings()
        fake = cls.fake
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C.UTF-8", "HOME": fake,
               "KINOBU_TEST_HOME": fake, "KINOBU_NO_DOWNLOAD": "1", "XDG_CONFIG_HOME": f"{fake}/.config",
               "XDG_DATA_HOME": f"{fake}/.local/share", "XDG_CACHE_HOME": f"{fake}/.cache",
               "XDG_STATE_HOME": f"{fake}/.local/state", "XDG_RUNTIME_DIR": f"{fake}/run"}
        Path(env["XDG_RUNTIME_DIR"]).mkdir(mode=0o700, parents=True)
        done = subprocess.run(["dbus-run-session", "--", "bash", str(SCRIPT)], env=env, capture_output=True,
                              text=True, check=False, timeout=300, cwd=ROOT)
        cls.out = done.stdout + done.stderr
        cls.after = real_settings()

    @classmethod
    def tearDownClass(cls):
        """Remove the fake home."""
        shutil.rmtree(cls.fake, ignore_errors=True)

    def has(self, text: str) -> None:
        """The script printed this."""
        self.assertIn(text, self.out)

    def test_real_settings_untouched(self):
        """The real settings did not change (if they did, a test leaked into them)."""
        self.assertEqual(self.before, self.after)

    def test_palettes_and_modes(self):
        """Light is light in GNOME and Ptyxis; palettes by name; a mode moves to the pair."""
        self.has("kinobu-light scheme='prefer-light'")
        self.has("kinobu-light-palette=kinobu meadow light")
        self.has("palette-storm=tokyo-night storm dark css=3 bg=window-bg-color: #24283B")
        self.has("mode-light=tokyo-night day light scheme='prefer-light'")
        self.has("has no palette 'nothing' (it has: night, storm, moon, day, light)")
        self.has("now=tokyo-night night dark")                 # kinobu-do style dark, as Willow uses it

    def test_gnomes_own_switch(self):
        """GNOME's dark-style switch is the person's: an update, or a pick, leaves it, with the pair of the palette they chose."""
        self.has("switched=tokyo-night storm dark scheme='default' gtk3=theme_bg_color #E1E2E7 gtk-theme='Yaru-blue'")
        self.has("switched-pick scheme='default' icons='Yaru-blue'")
        self.has("switched-back=tokyo-night storm dark scheme='prefer-dark' gtk3=theme_bg_color #24283B")

    def test_chosen_in_gnomes_settings(self):
        """What is chosen in GNOME's own Settings, or in the terminal's, stays when the theme is put on again, with another pick or in its other
        palette. What is picked in Seasons, or another theme, goes over it."""
        kept = ("'pink' 'Ubuntu Sans 15' 'Adwaita Sans 12' 'Adwaita' 'HighContrast' 'close:' mine.png mine.png 'dracula' 'dark' "
                "new='kinobu-tokyo-night' red='red'")
        for line in (f"1 theirs-refresh {kept}", f"1 theirs-pick {kept}", f"2 theirs-set {kept}",
                     "theirs-picked 'pink' 'Adwaita Sans 11' 'Adwaita Sans 12' 'Adwaita' 'Yaru-blue-dark' 'close:'",
                     "theirs-another-theme 'blue' 'Adwaita Sans 11'"):
            self.has(line)
        self.assertRegex(self.out, r"theirs-another-theme .* 'kinobu-nord' 'system' new='kinobu-nord' red='kinobu-nord'")

    def test_what_cannot_be(self):
        """Ubuntu's own accent is written by its name; a gtk.css that cannot be written stops nothing else."""
        self.has("clay='brown'")
        self.has("the windows of GTK 4 keep the colours\nlinked-css=gruvbox dark dark 'orange' whole")

    def test_gnome_and_terminal(self):
        """Accent, icons, Ptyxis' palette, window buttons, the terminal's accents."""
        self.has("accent='green' icons='Yaru-olive'")
        self.has("palette='kinobu-kinobu' style='system'")
        self.has("gtk4-import=1")
        self.has("buttons='close,minimize,maximize:appmenu'")
        self.has("missing-pack icons='Yaru-blue'")
        self.has("macos-palette-file=yes")
        self.has("terminal-accent-dark=yes")
        self.has("terminal-accent-light=yes")
        self.has("macos light")
        self.has("No theme called")

    def test_picks(self):
        """The user's picks stay, are saved, and "theme" goes back to the theme's."""
        self.has("picks-kept icons='Adwaita' cursor='Adwaita'")
        self.has("look-file=1")
        self.assertIn("back-to-theme icons=", self.out)
        self.assertNotIn("back-to-theme icons='Adwaita", self.out)
        self.has("ubuntus-link=none")             # it hid Kinobu's Show Apps icon
        self.has("home-link=.icons/TestPack")
        self.has("previous-link-kept=yes")     # removing it at once closed Geary (GTK 3)
        self.has("old-link-gone=yes own-link-kept=yes")
        self.has("one-wallpaper=4")
        self.has("everywhere=4")
        self.has("      3 odd-name=True")          # GNOME finds a picture whose name has a # and a %
        self.has("there are 4 wallpapers")
        self.has("default-cursor=Inherits=Adwaita")

    @unittest.skipUnless(Path("/usr/share/gnome-shell/theme/Yaru/gnome-shell-theme.gresource").is_file(),
                         "not Ubuntu's GNOME Shell")
    def test_panels(self):
        """GNOME's panels take the theme's colours in both modes, unless the user turned it off."""
        self.has("panels=2 marks-left=0")
        self.has("panels-off=0")
        self.has("panels-still-off=0")
        self.has("panels-back=2")

    def test_x11_cursor(self):
        """X11 apps find a cursor pack outside /usr/share/icons: without its link they drew a tiny one."""
        if "no-library" in self.out:
            self.skipTest("libXcursor is not installed")
        self.has("x11-cursor-before=none")
        self.has("x11-cursor=48 x11-default=48")
        self.has("x11-link-gone=yes own-cursors-kept=yes")

    @unittest.skipUnless(Path("/usr/share/icons/Papirus").is_dir(), "Papirus is not installed")
    def test_papirus_folders(self):
        """Papirus' folders take the theme's colour, one at a time, never over another pack."""
        self.has("folders-violet='Papirus-Dark-kinobu-violet'")
        self.has("folder-link=/usr/share/icons/Papirus/48x48/places/folder-violet.svg")
        self.has("violet-kept=yes")
        self.has("folders-nord='Papirus-Dark-kinobu-nordic' violet-gone=yes")
        self.has("none-left=0")

    def test_sounds(self):
        """Kinobu's by default, off, the user's own (a copy), a non-sound refused."""
        self.has("sound-default=login.oga")
        self.has("sound-off=[]")
        self.has(f"sound-own={self.fake}/.local/share/kinobu/sounds/login/bell.ogg logout-kept=[]")
        self.has("not a sound Kinobu can play")
        self.has("sound-own-again=bell.ogg")

    def test_willow(self):
        """Willow's settings are seen by GNOME, and undone one by one they leave everything as it was."""
        self.has("willow-did gruvbox dark 'Ubuntu Sans 13' ('dnd', 'on')")
        self.has("willow-undone=yes")

    def test_leaving(self):
        """`kinobu-theme remove` leaves the files that were there before; `own` names only the user's."""
        self.has("leaving-something-there=yes")
        self.has("own=.config/kinobu/themes/my-own .local/share/kinobu/wallpapers/wallhaven-mine00.jpg \n")
        self.has("leaving=same")


if __name__ == "__main__":
    unittest.main()
