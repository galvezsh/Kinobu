"""The blocks, alone and in whole runs on a simulated Ubuntu (tests/unit/world.py)."""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from kinobu import VERSION, blocks, catalogue, cli
from kinobu.adopt import open_list
from kinobu.blocks import (
    apps,
    branding,
    common,
    context,
    desktop,
    drivers,
    gaming,
    look,
    own,
    services,
    shell,
    shortcuts,
    voice,
)
from kinobu.check import Hardware, probe
from kinobu.engine.runner import Runner
from kinobu.engine.step import INSTALL, UPDATE, USER, USER_UPDATE
from kinobu.errors import KinobuError
from kinobu.look.wallpapers import EACH, ORIGINAL
from kinobu.paths import files_dir
from kinobu.system.dconf import from_gvariant, to_gvariant
from kinobu.tools.boot_splash import TARGET as SPLASH
from tests.unit.fake import HOME
from tests.unit.world import HANDY_API, HANDY_DEB, World


def run(world: World, mode: str | None = None, plan: bool = False) -> Runner:
    """Run every block of a mode on the world."""
    ctx = world.ctx
    if mode:
        ctx.mode = mode
    ctx.plan = plan
    names = blocks.MODES[ctx.mode]
    ctx.blocks = tuple(names)
    runner = Runner(ctx, blocks.for_mode(ctx.mode))
    runner.run()
    return runner


def planned(world: World) -> list[str]:
    """What a plan says that an install would do (what every run does, apart)."""
    said: list[str] = []
    with mock.patch.object(world.ctx.ui, "plan", said.append):
        run(world, plan=True)
    world.ctx.plan = False
    return said


def snapshot(world: World) -> dict[str, bytes]:
    """Every file of the machine (relative path → content)."""
    root = world.m.root
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


class TestWholeRuns(unittest.TestCase):
    """Install, then again (idempotent), update, user; plan writes nothing."""

    def setUp(self):
        """A fresh desktop."""
        self.w = World()
        self.addCleanup(self.w.close)

    def warnings(self) -> list[str]:
        """The run's warnings."""
        return self.w.ctx.ui.report.warnings

    def test_install_then_again_changes_nothing(self):
        """A full install applies; a second one only repeats its actions (AC idempotency)."""
        first = run(self.w)
        self.assertGreater(first.changed, 50)
        self.assertEqual(self.warnings(), [], "\n".join(self.warnings()))
        second = run(self.w)
        self.assertEqual([i for i, always in second.applied if not always], [])

    def test_ubuntus_own_is_left_alone(self):
        """Ubuntu's Help and ModemManager stay as Ubuntu has them."""
        run(self.w)
        self.assertTrue(self.w.m.sys.apt.installed("yelp"))
        self.assertEqual(self.w.units["ModemManager.service"], "enabled")

    def test_plan_writes_nothing(self):
        """plan on a fresh desktop lists changes and writes no file, runs no root command."""
        before = snapshot(self.w)
        runner = run(self.w, plan=True)
        self.assertGreater(runner.planned, 50)
        self.assertEqual(runner.changed, 0)
        self.assertEqual(snapshot(self.w), before)
        self.assertEqual([argv for argv, root in self.w.proc.calls if root], [])

    def test_update_after_install(self):
        """An update after an install changes nothing but its actions."""
        run(self.w)
        runner = run(self.w, UPDATE)
        self.assertEqual([i for i, always in runner.applied if not always], [])

    def test_update_brings_what_is_new(self):
        """A computer set up before Grove and the extension gets them by updating; an extension the
        user turned off stays off."""
        run(self.w)
        files, dconf = self.w.ctx.sys.files, self.w.ctx.sys.dconf
        new = ("/usr/local/share/gnome-shell/extensions/shell@kinobu.os", "/usr/local/lib/kinobu",
               "/usr/local/share/applications/os.kinobu.Grove.desktop")
        for path in new:
            self.assertTrue(files.exists(path), path)
            files.remove(path)
        # The notices, for the USB devices; Willow, for the calendar; the agents, for the clipboard; the text of the screen
        needs = ("gir1.2-gudev-1.0", "gir1.2-ecal-2.0", "wl-clipboard", *catalogue.packages_of("screentext")[1])
        self.assertEqual(len(needs), 6)
        self.w.ctx.sys.apt.get("remove", *needs)
        others = [e for e in from_gvariant(dconf.read(own.ENABLED)) if e != own.OWN_EXTENSION]
        dconf.write(own.ENABLED, to_gvariant(others))
        run(self.w, UPDATE)
        self.assertEqual([path for path in new if not files.exists(path)], [])
        self.assertTrue(all(map(self.w.ctx.sys.apt.installed, needs)))
        self.assertEqual(from_gvariant(dconf.read(own.ENABLED)), [*others, own.OWN_EXTENSION])
        dconf.write(own.ENABLED, to_gvariant(others))
        dconf.write(own.DISABLED, to_gvariant([own.OWN_EXTENSION]))
        run(self.w, UPDATE)
        self.assertEqual(from_gvariant(dconf.read(own.ENABLED)), others)

    def test_the_touchpad_from_the_start(self):
        """The touchpad's gestures and scroll speed come with the first install and with each new user, whole or not at all; what a
        person chose is theirs, and an update brings nothing."""
        files, home = self.w.ctx.sys.files, self.w.ctx.paths.home
        gestures, speed, unit = home / ".config/kinobu/ripple.json", home / ".config/kinobu/scroll-speed", home / own.SCROLL_UNIT
        three = (gestures, speed, unit, self.w.ctx.paths.user_version)
        run(self.w, UPDATE)
        self.assertEqual([p for p in three if files.exists(p)], [])
        for mode in (INSTALL, USER):
            for path in three:
                files.remove_user(path)
            run(self.w, mode)
            self.assertEqual(json.loads(files.read_text(gestures)), {"gestures": own.GESTURES}, mode)
            self.assertEqual(files.read_text(speed), "50\n", mode)
            self.assertIn(f"LD_PRELOAD={self.w.ctx.paths.prefix}/lib/kinobu/libkinobu-scroll.so\n", files.read_text(unit), mode)
        files.put_user(gestures, '{"gestures": {"4-up": "lock"}}')      # chosen before 0.7.1: the hand's two do not come by themselves
        for mode in (UPDATE, INSTALL):
            run(self.w, mode)
            self.assertEqual(files.read_text(gestures), '{"gestures": {"4-up": "lock"}}', mode)
        files.put_user(gestures, '{"gestures": {}}')                    # GNOME's, chosen in Grove: its own speed too
        files.remove_user(speed)
        files.remove_user(unit)
        run(self.w, INSTALL)
        self.assertEqual((files.read_text(gestures), files.exists(speed), files.exists(unit)), ('{"gestures": {}}', False, False))
        files.remove_user(gestures)                                     # somebody who had Kinobu before its gestures had a beginning
        run(self.w, INSTALL)
        self.assertFalse(files.exists(gestures))

    def test_a_unit_that_changes(self):
        """systemd reads it at once, in an update too: until the next start it would go on with the text of before."""
        run(self.w)
        path = self.w.ctx.paths.system_units / "kinobu-login-screen.service"
        for mode, times in ((UPDATE, 0), (UPDATE, 1)):
            start = len(self.w.proc.calls)
            if times:
                self.w.m.write(str(path), "older")
            run(self.w, mode)
            self.assertEqual([argv for argv, _ in self.w.proc.calls[start:]].count(["systemctl", "daemon-reload"]), times)

    def test_the_gestures_after_a_power_cut(self):
        """The file that says that they are done is empty: they are not."""
        path = self.w.ctx.paths.config / "ripple.json"
        self.w.m.write(str(path), "")
        run(self.w)
        self.assertEqual(json.loads(self.w.m.sys.files.read_text(path)), {"gestures": own.GESTURES})

    def test_the_scroll_speed_only_where_it_serves(self):
        """No touchpad, or no library: GNOME Shell loads nothing. A speed already chosen stays."""
        files, home = self.w.ctx.sys.files, self.w.ctx.paths.home
        gestures, speed, unit = home / ".config/kinobu/ripple.json", home / ".config/kinobu/scroll-speed", home / own.SCROLL_UNIT
        self.w.m.write("/run/udev/data/c13:64", "E:ID_INPUT=1\nE:ID_INPUT_KEYBOARD=1\n")
        self.assertFalse(probe(self.w.ctx.sys).touchpad)
        self.w.m.write("/run/udev/data/c13:68", "E:ID_INPUT=1\nE:ID_INPUT_TOUCHPAD=1\n")
        self.assertTrue(probe(self.w.ctx.sys).touchpad)
        self.w.ctx.hw = Hardware(v3=True, kvm=True)
        run(self.w)
        self.assertEqual([files.exists(p) for p in (gestures, speed, unit)], [True, False, False])
        self.w.ctx.hw = Hardware(v3=True, kvm=True, touchpad=True)
        files.remove_user(gestures)
        files.put_user(speed, "75\n")
        run(self.w)
        self.assertEqual((files.read_text(speed), files.exists(unit)), ("75\n", False))
        files.remove_user(gestures)
        files.remove_user(speed)
        files.remove(self.w.ctx.paths.prefix / "lib/kinobu" / own.SCROLL_LIBRARY)
        own.touchpad_step(self.w.ctx).apply(self.w.ctx)
        self.assertEqual([files.exists(p) for p in (gestures, speed, unit)], [True, False, False])

    def test_extensions_that_are_not_used(self):
        """Ubuntu's two searches off with an install, left alone by an update; User Themes, which the person turned on, stays."""
        dconf = self.w.ctx.sys.dconf
        enabled = [*from_gvariant(dconf.read(own.ENABLED)), own.USER_THEMES]
        dconf.write(own.ENABLED, to_gvariant([*enabled, desktop.OFF_EXTENSIONS[0]]))
        run(self.w)
        now = from_gvariant(dconf.read(own.ENABLED))
        self.assertIn(own.USER_THEMES, now)
        self.assertEqual(set(now) & set(desktop.OFF_EXTENSIONS), set())
        self.assertEqual(from_gvariant(dconf.read(own.DISABLED)), list(desktop.OFF_EXTENSIONS))
        dconf.write(own.DISABLED, "@as []")
        run(self.w, UPDATE)
        self.assertEqual(from_gvariant(dconf.read(own.ENABLED)), now)
        self.assertEqual(from_gvariant(dconf.read(own.DISABLED)), [])

    def test_user_run_touches_only_home(self):
        """kinobu user: no root command, no file outside the home folder."""
        run(self.w)
        before = {k: v for k, v in snapshot(self.w).items() if not k.startswith("home/")}
        self.w.m.sys.files.system_writes = False
        calls = len(self.w.proc.calls)
        for mode in (USER, USER_UPDATE):
            run(self.w, mode)
        self.assertEqual([a for a, root in self.w.proc.calls[calls:] if root], [])
        after = {k: v for k, v in snapshot(self.w).items() if not k.startswith("home/")}
        self.assertEqual(after, before)


class TestApps(unittest.TestCase):
    """Repositories, Handy, GraalVM."""

    def setUp(self):
        """A fresh desktop with Spotify and Handy only."""
        self.w = World(chosen={"spotify"})
        self.addCleanup(self.w.close)

    def test_wrong_key_is_a_warning_and_no_source(self):
        """A key with another fingerprint: no keyring, no source, a warning (E-KEY)."""
        spotify = next(r for r in apps.catalogue.REPOS if r.software == "spotify")
        self.w.m.sys.net.data[spotify.key_url] = b"0000"
        run(self.w)
        self.assertFalse(self.w.m.real(spotify.keyring).exists())
        self.assertFalse(self.w.m.real(f"/etc/apt/sources.list.d/{spotify.source}").exists())
        self.assertTrue(any("Spotify" in w for w in self.w.ctx.ui.report.warnings))

    def test_a_key_that_is_not_whole(self):
        """Left empty by a power cut, or changed by its maker, a key that is there does not count: it is brought again."""
        run(self.w)
        spotify = next(r for r in apps.catalogue.REPOS if r.software == "spotify")
        for left in ("", "dearmored:0000"):
            self.w.m.real(spotify.keyring).write_text(left)
            run(self.w)
            self.assertEqual(self.w.m.real(spotify.keyring).read_text(), f"dearmored:{spotify.fingerprints[0]}")
        self.assertEqual(self.w.ctx.ui.report.warnings, [])

    def test_a_key_that_ends(self):
        """An update brings the maker's next one, or the app would stop being updated in silence. The source stays as the person left it."""
        spotify = next(r for r in apps.catalogue.REPOS if r.software == "spotify")
        source = self.w.m.real(f"/etc/apt/sources.list.d/{spotify.source}")
        run(self.w)
        source.write_text("# " + source.read_text())
        for now in (f"dearmored:{spotify.fingerprints[0]} ended", "dearmored:0000"):
            self.w.m.real(spotify.keyring).write_text(now)
            run(self.w, UPDATE)
            self.assertEqual(self.w.m.real(spotify.keyring).read_text(), f"dearmored:{spotify.fingerprints[0]}")
        self.assertTrue(source.read_text().startswith("# "))
        self.assertEqual(self.w.ctx.ui.report.warnings, [])
        got = self.w.m.sys.net.got
        got.clear()
        run(self.w, UPDATE)
        self.assertNotIn(spotify.key_url, got)
        source.unlink()
        self.w.m.real(spotify.keyring).unlink()
        run(self.w, UPDATE)
        self.assertNotIn(spotify.key_url, got)

    def test_an_app_that_no_source_has(self):
        """It is not told as installed: not in a plan, nor when its source has nothing for this Ubuntu."""
        self.w.m.sys.apt.missing_from_repos = {"spotify-client", "eza"}
        self.assertTrue(any("spotify-client" in line for line in planned(self.w)))
        said = []
        with mock.patch.object(self.w.ctx.ui, "ok", said.append):
            run(self.w)
        self.assertFalse([line for line in said if "Spotify" in line and "already" in line])
        self.assertEqual(self.w.ctx.ui.report.warnings, ["Spotify could not be installed: no source of programs has spotify-client "
                                                         "(kinobu install tries again)", "No source of programs has eza"])

    def test_an_ubuntu_just_installed(self):
        """It has no list of programs until it asks for one: it does, before anything else (and again with the sources of the apps), and
        all is there; when nobody has curl it goes no further."""
        apt = self.w.m.sys.apt
        apt.missing_from_repos = {"curl", "fzf"}
        asked = []
        with mock.patch.object(apt, "update", lambda: (asked.append(1), apt.missing_from_repos.clear(), setattr(apt, "fresh", True))):
            run(self.w)
        self.assertEqual((len(asked), self.w.ctx.ui.report.warnings), (2, []))
        self.assertLessEqual({"curl", "fzf"}, set(apt.pkgs))
        other = World()
        self.addCleanup(other.close)
        other.m.sys.apt.missing_from_repos = {"curl"}
        with self.assertRaisesRegex(KinobuError, "no source of programs has curl"):
            run(other)

    def test_the_browser_that_is_there(self):
        """The first of the chosen ones that could be put, not the first of the menu; with none, Firefox, and it says so."""
        for chosen, browser in (({"helium", "chrome"}, "google-chrome.desktop"), ({"helium"}, "firefox_firefox.desktop")):
            w = World(chosen=chosen)
            self.addCleanup(w.close)
            w.m.sys.apt.missing_from_repos = {"helium-bin"}
            said: list[str] = []
            with mock.patch.object(w.ctx.ui, "ok", said.append):
                run(w)
            self.assertEqual(w.browser, browser)
            self.assertFalse([line for line in said if line.startswith("Helium (")])

    def test_a_plan_of_a_new_computer(self):
        """It says that nothing is there of what is not."""
        for chosen in (None, set()):
            w, said = World(chosen=chosen), []
            self.addCleanup(w.close)
            with mock.patch.object(w.ctx.ui, "ok", said.append):
                run(w, INSTALL, plan=True)
            self.assertEqual(said, ["No old versions left over", "Recommended drivers already installed",
                                    "Nothing of a newer version"])

    def test_with_nothing_chosen(self):
        """No settings are left for a program that is not there, nor is an agent named."""
        w, said = World(chosen=set()), []
        self.addCleanup(w.close)
        with mock.patch.object(w.ctx.ui, "ok", said.append):
            run(w)
        self.assertFalse(w.home(".config/Code").exists() or w.home(".config/kinobu/agent").exists())
        self.assertNotIn("The default agent opens with Super+Shift+Enter", said)

    def test_what_vs_code_writes(self):
        """Its package writes its source again at each update: it is the same text, or each install would put Kinobu's back."""
        self.assertEqual(files_dir().joinpath("apt/vscode.sources").read_text().split("\n")[:3], [
            "### THIS FILE IS AUTOMATICALLY CONFIGURED ###",
            "# You may comment out this entry, but any other modifications may be lost.", "Types: deb"])

    def test_the_source_that_the_person_has(self):
        """With another key for the same address APT would read no source at all: theirs is used, and Kinobu's goes if it is there."""
        w = World(chosen={"docker", "vscode"})
        self.addCleanup(w.close)
        ours, theirs = (w.m.real(f"/etc/apt/sources.list.d/docker{end}") for end in (".sources", ".list"))
        line = "deb [arch=amd64 signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu resolute stable\n"
        run(w)
        self.assertTrue(ours.exists())
        theirs.write_text(f"# {line}")
        run(w)
        self.assertTrue(ours.exists())
        theirs.write_text(line)
        for _again in range(2):
            run(w)
            self.assertEqual((ours.exists(), theirs.read_text()), (False, line))
        self.assertTrue(w.m.real("/etc/apt/sources.list.d/vscode.sources").exists())
        self.assertIn("docker-ce", w.m.sys.apt.pkgs)
        self.assertEqual((w.ctx.ui.report.warnings, planned(w)), ([], []))

    def test_node_from_its_maker(self):
        """It has its own npm, and does not go with Ubuntu's: asking for that one would leave every program out, in every run."""
        self.w.m.sys.apt.pkgs["nodejs"] = "24.24.0"
        self.w.m.sys.proc.commands.add("npm")
        run(self.w)
        self.assertNotIn("npm", self.w.m.sys.apt.pkgs)
        self.assertIn("ripgrep", self.w.m.sys.apt.pkgs)
        self.assertEqual(self.w.ctx.ui.report.warnings, [])

    def test_a_program_that_clashes(self):
        """The rest is put; a maker's app that would take out what the person has is not."""
        w = World(chosen={"docker"})
        self.addCleanup(w.close)
        w.m.sys.apt.pkgs["docker.io"] = "29"
        answer = w.proc.handler

        def apt(argv):
            """An APT where eza clashes, and docker-ce takes out docker.io."""
            if argv[:3] == ["apt-get", "-s", "install"]:
                return (100, "") if "eza" in argv else (0, "Remv docker.io [29]\n" if "docker-ce" in argv else "")
            return answer(argv)
        w.proc.handler = apt
        run(w)
        self.assertEqual({"docker.io", "docker-ce", "eza", "ripgrep"} & set(w.m.sys.apt.pkgs), {"docker.io", "ripgrep"})
        self.assertEqual([text.split(" (")[0] for text in w.ctx.ui.report.warnings], [
            "Docker Engine could not be installed: docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin "
            "would take out docker.io", "Eza cannot be put with what this computer has"])

    def test_an_update_without_internet(self):
        """What Ubuntu had pending cannot be brought: it is told, and the rest of the update goes on."""
        run(self.w)
        answer = self.w.proc.handler
        self.w.proc.handler = lambda argv: (100, "") if argv[:2] == ["apt-get", "full-upgrade"] else answer(argv)
        run(self.w, UPDATE)
        self.assertIn("Ubuntu could not be updated", self.w.ctx.ui.report.warnings[0])
        self.assertEqual(self.w.m.real("/usr/local/share/kinobu/version").read_text().strip(), VERSION)

    def test_a_makers_app_that_fails(self):
        """It is a warning and the rest is there; what Ubuntu has goes together, before."""
        proc = self.w.m.sys.proc
        answer = proc.handler
        proc.handler = lambda argv: (100, "") if argv[:2] == ["apt-get", "install"] and "spotify-client" in argv else answer(argv)
        run(self.w)
        self.assertEqual([w.split(":")[0] for w in self.w.ctx.ui.report.warnings], ["Spotify could not be installed"])
        self.assertTrue(self.w.m.sys.apt.installed("ripgrep"))
        self.assertFalse(self.w.m.sys.apt.installed("spotify-client"))

    def steam(self, **there) -> World:
        """A desktop where Steam is ticked, and what it has already."""
        w = World(chosen={"steam"})
        self.addCleanup(w.close)
        w.m.sys.apt.pkgs.update(there)
        return w

    def test_steam(self):
        """Programs of 32 bits are allowed before the sources are asked for, and are the list's; a second run does nothing. Not ticked, nothing of it."""
        w = self.steam()
        w.m.sys.ledger.open(w.ctx.paths, VERSION, writing=True)
        run(w)
        asked = [" ".join(argv) for argv, _root in w.proc.calls]
        self.assertLess(asked.index("dpkg --add-architecture i386"), next(i for i, line in enumerate(asked) if line.startswith("apt-get") and "update" in line))
        self.assertLessEqual({"steam-launcher", "steam-libs-i386:i386"}, set(w.m.sys.apt.pkgs))
        self.assertEqual({(i.kind, i.name) for i in w.m.sys.ledger.items() if i.program == "steam"}, {
            ("arch", "i386"), ("apt", "steam-launcher"), ("apt", "steam-libs-i386:i386"), ("file", "/usr/share/keyrings/steam.gpg"),
            ("file", "/etc/apt/sources.list.d/steam-stable.list"), *(("apt", f"{name}:i386") for name in gaming.MESA)})
        self.assertEqual((w.ctx.ui.report.warnings, planned(w)), ([], []))
        run(self.w)
        self.assertEqual(self.w.proc.ran("dpkg", "--add-architecture"), [])
        self.assertFalse(self.w.m.real("/etc/apt/sources.list.d/steam-stable.list").exists())

    def test_steams_source_is_its_makers(self):
        """The file is one of the package's too: with another text there, dpkg would ask which one stays, or leave two."""
        own = "[arch=amd64,i386 signed-by=/usr/share/keyrings/steam.gpg] https://repo.steampowered.com/steam/ stable steam\n"
        self.assertEqual(files_dir().joinpath("apt/steam-stable.list").read_text(), f"deb {own}deb-src {own}")

    def test_steam_in_another_way(self):
        """Ubuntu's package, the snap or a Flatpak: it stays, no second one comes, and nothing of 32 bits is allowed for it."""
        for way in ("Ubuntu's own package", "a snap", "a Flatpak", "a Flatpak of theirs"):
            with self.subTest(way):
                w = self.steam(**({"steam-installer": "1"} if way.startswith("Ubuntu") else {}))
                w.snaps |= {"steam"} if way == "a snap" else set()
                if "Flatpak" in way:
                    w.m.write(f"{f'{HOME}/.local/share' if 'theirs' in way else '/var/lib'}/flatpak/app/com.valvesoftware.Steam/current", "")
                run(w)
                self.assertIn(f"Steam: you have it already, as {way.removesuffix(' of theirs')}, and it stays as it is", w.ctx.ui.out.getvalue())
                self.assertEqual((w.m.sys.apt.foreign, w.m.sys.apt.installed("steam-launcher")), (set(), False))
                self.assertFalse(w.m.real("/etc/apt/sources.list.d/steam-stable.list").exists())
                self.assertEqual((w.ctx.ui.report.warnings, planned(w)), ([], []))

    def test_steam_that_cannot_be_put(self):
        """Its source does not answer, or 32 bits cannot be allowed: a warning, the rest is there, and the next run tries again."""
        key = next(r.key_url for r in apps.catalogue.REPOS if r.software == "steam")
        w = self.steam()
        good = w.m.sys.net.data.pop(key)
        w.m.sys.apt.missing_from_repos = {"steam-launcher"}                 # Ubuntu has a steam-libs-i386 of its own
        run(w)
        self.assertEqual(w.m.sys.apt.there_for("i386"), set())
        self.assertEqual([text.split(":")[0] for text in w.ctx.ui.report.warnings], ["The source of Steam could not be added", "Steam could not be installed"])
        self.assertTrue(w.m.sys.apt.installed("ripgrep"))
        w.m.sys.net.data[key], w.m.sys.apt.missing_from_repos = good, set()
        w.ctx.ui.report.warnings.clear()
        run(w)
        self.assertEqual((w.ctx.ui.report.warnings, w.m.sys.apt.installed("steam-launcher")), ([], True))

    def test_a_deb_that_is_something_else(self):
        """Root installs only the package it should be: another one, or a page that is not even one, no."""
        for said in ("evil", ""):
            w = World(chosen={"chrome"})
            self.addCleanup(w.close)
            w.m.sys.apt.deb_names["chrome"] = said
            run(w)
            self.assertFalse(w.m.sys.apt.installed("google-chrome-stable") or w.m.sys.apt.installed("evil"))
            self.assertIn("Google Chrome could not be installed", w.ctx.ui.report.warnings[0])

    def test_handy_without_digest_is_not_installed(self):
        """No published checksum: Handy is not installed, a warning says why."""
        self.w.m.sys.net.json[HANDY_API]["assets"][0]["digest"] = None
        run(self.w)
        self.assertFalse(self.w.m.sys.apt.installed("handy"))
        self.assertNotIn(HANDY_DEB, self.w.m.sys.net.got)
        self.assertTrue(any("checksum" in w for w in self.w.ctx.ui.report.warnings))

    def test_graal_bad_checksum_is_a_warning(self):
        """A GraalVM download that does not match: not installed, the run goes on."""
        self.w.m.sys.net.bad.add(apps.GRAAL_URL)
        run(self.w)
        self.assertFalse(self.w.m.real(apps.JAVA_DIR + "/bin/java").exists())
        self.assertTrue(any("Java" in w or "GraalVM" in w or "checksum" in w for w in self.w.ctx.ui.report.warnings))

    def test_handy_settings_merge(self):
        """Kinobu's Handy settings are added, the user's own words kept."""
        merged = apps.handy_change({"settings": {"custom_words": ["Tomás"], "push_to_talk": True}})
        self.assertTrue(merged["settings"]["push_to_talk"])
        self.assertIn("Tomás", merged["settings"]["custom_words"])
        self.assertLessEqual({"Willow", "Claude Code"}, set(merged["settings"]["custom_words"]))
        self.assertFalse({"Claude", "Ollama", "commit"} & set(apps.HANDY_WORDS), "they would change ordinary words")


class TestVirtualMachines(unittest.TestCase):
    """virt-manager asks for the password, whoever its package puts in the group that lets one in without it."""

    def setUp(self):
        """A computer with virt-manager only."""
        env = mock.patch.dict("os.environ", {"USER": "tester"})
        env.start()
        self.addCleanup(env.stop)
        self.w = World(chosen={"virtmanager"})
        self.addCleanup(self.w.close)
        self.files = [self.w.m.real(path) for path in apps.door_files(self.w.ctx)]

    def group(self) -> None:
        """What libvirt's package does with every administrator, when it is put and at each of its updates."""
        self.w.m.write("/etc/group", self.w.m.real("/etc/group").read_text().replace("libvirt:x:130:\n", "libvirt:x:130:tester\n"))

    def said(self, mode: str) -> str:
        """What a run says."""
        start = len(self.w.ctx.ui.out.getvalue())
        run(self.w, mode)
        return self.w.ctx.ui.out.getvalue()[start:]

    def test_it_asks(self):
        """Also of who is in the group; the door is open for all only once the rest is there, and what is read is read again."""
        order = []
        put = self.w.m.sys.files.put
        with mock.patch.object(self.w.m.sys.files, "put", lambda path, *a, **k: order.append(str(path)) or put(path, *a, **k)):
            self.assertIn("virt-manager asks for your password", self.said(INSTALL))
        self.assertEqual([path for path in order if "libvirt" in path], list(apps.door_files(self.w.ctx)))
        rule, service, socket = (path.read_text() for path in self.files)
        self.assertIn("polkit.Result.AUTH_ADMIN_KEEP", rule)
        self.assertIn("--config /run/kinobu-libvirt/libvirtd.conf", service)
        self.assertEqual(("SocketMode=0666" in socket, "ConditionPathExists=/etc/systemd/system/libvirtd.service.d/kinobu.conf" in socket), (True, True))
        self.assertIn((["systemctl", "restart", "libvirtd.socket"], True), self.w.proc.calls)
        self.group()
        for mode in (UPDATE, INSTALL):
            calls = len(self.w.proc.calls)
            self.assertIn("virt-manager asks for your password", self.said(mode))
            self.assertNotIn((["systemctl", "restart", "libvirtd.socket"], True), self.w.proc.calls[calls:])
        self.files[0].write_text("old")
        run(self.w, UPDATE)
        self.assertEqual(self.files[0].read_text(), rule)
        self.assertEqual(self.w.ctx.ui.report.warnings, [])

    def test_who_was_in_it(self):
        """Before Kinobu, by their own hand: it is left as it is, and said. An update changes nobody's way."""
        self.group()
        self.assertIn('you were already in the group "libvirt"', self.said(INSTALL))
        run(self.w, UPDATE)
        self.assertEqual([path.exists() for path in self.files], [False] * 3)


class TestCutHalfway(unittest.TestCase):
    """What a power cut left by halves is never taken for whole (AC4)."""

    def setUp(self):
        """A desktop with Kinobu, and nothing chosen."""
        self.w = World(chosen=set())
        self.addCleanup(self.w.close)
        self.omb = self.w.home(".oh-my-bash")

    def clones(self):
        """The times Oh My Bash was brought."""
        return len(self.w.proc.ran("git", "init"))

    def test_oh_my_bash(self):
        """A clone without its file goes and comes again; a folder that is something else is the person's; nobody is asked for a password."""
        (self.omb / ".git").mkdir(parents=True)
        run(self.w)
        self.assertTrue((self.omb / "oh-my-bash.sh").is_file())
        self.assertFalse((self.omb / ".git").exists())
        run(self.w)
        self.assertEqual(self.clones(), 1)
        (self.omb / "oh-my-bash.sh").unlink()
        (self.omb / "mine").write_text("x")
        run(self.w)
        self.assertEqual((self.omb / "mine").read_text(), "x")
        self.assertIn("Oh My Bash could not be installed", self.w.ctx.ui.report.warnings[-1])

    def test_renewed(self):
        """An older one, by an update, to the very version that Kinobu names, and without the lock that its own question left; not one of the
        person's, in another branch or newer."""
        run(self.w)
        lock, head = self.omb / "log/update.lock", self.omb / ".git/HEAD"
        merges = lambda: [argv for argv in self.w.proc.ran("git", "-C") if "merge" in argv]  # noqa: E731
        head.parent.mkdir()
        for branch, when, times in (("mine", 5, 0), ("master", shell.OMB_TIME + 5, 0), ("master", 5, 1), ("master", shell.OMB_TIME, 1)):
            head.write_text(f"ref: refs/heads/{branch}\n")
            lock.mkdir(parents=True, exist_ok=True)
            self.w.omb_time = when
            run(self.w, UPDATE)
            self.assertEqual((len(merges()), lock.exists()), (times, when != 5 or branch == "mine"), (branch, when))
        self.assertEqual(merges()[0][-3:], ["--ff-only", "--quiet", shell.OMB_COMMIT])
        self.assertIn("DISABLE_AUTO_UPDATE=true", self.w.home(".bashrc").read_text())

    def test_a_clone_that_fails(self):
        """Nothing takes its place, and what it left goes the next time."""
        answer = self.w.proc.handler

        def cut(argv):
            """The network goes out in the middle."""
            if argv[0] == "git" and "fetch" in argv:
                Path(argv[2], ".git").mkdir(parents=True)
                return (128, "")
            return answer(argv)
        self.w.proc.handler = cut
        run(self.w)
        self.assertFalse(self.omb.exists())
        self.assertIsNone(self.w.m.sys.ledger.find("tree", "/home/tester/.oh-my-bash"))
        self.w.proc.handler = answer
        run(self.w)
        self.assertEqual([p.name for p in self.w.home().glob(".oh-my-bash*")], [".oh-my-bash"])

    def test_an_extension(self):
        """Its folder with its files empty: GNOME would not load it, for ever."""
        run(self.w)
        uuid = desktop.EGO_EXTENSIONS[0]
        real = self.w.m.real(str(desktop.extension_folder(self.w.ctx, uuid) / "metadata.json"))
        real.write_text("")
        run(self.w)
        self.assertTrue(real.read_text())

    def test_java_goes_on(self):
        """What was downloaded stays for the next run, and goes once it is installed."""
        w = World(chosen=set())
        self.addCleanup(w.close)
        cache, asked = w.home(".cache/kinobu"), []
        download = w.m.sys.net.download

        def cut(url, dest, **how):
            """The person stops it halfway."""
            if url == apps.GRAAL_URL:
                asked.append((dest.name, how["resume"]))
                w.m.real(f"{dest}.part").parent.mkdir(parents=True, exist_ok=True)
                w.m.real(f"{dest}.part").write_bytes(b"half")
                raise KinobuError("E-TEST", "cut")
            download(url, dest, **how)
        with mock.patch.object(w.m.sys.net, "download", cut):
            run(w)
        name = f"graalvm-{apps.GRAAL_VERSION}.tar.gz"
        self.assertEqual((asked, [p.name for p in cache.iterdir()]), ([(name, True)], [f"{name}.part"]))
        run(w)
        self.assertTrue(w.m.real(f"{apps.JAVA_DIR}/bin/java").is_file())
        self.assertFalse((cache / name).exists())


class TestDrivers(unittest.TestCase):
    """What Ubuntu recommends for the hardware: one for each device."""

    def test_one_is_enough(self):
        """Several versions do for one card: the recommended one is put, and with any of them there is nothing to do."""
        w = World(chosen=set())
        self.addCleanup(w.close)
        w.drivers = ["nvidia-driver-620-open"]
        self.assertEqual(drivers.missing(w.ctx), ["nvidia-driver-620-open"])
        for name in ("nvidia-driver-620-open", "nvidia-driver-470"):
            w.m.sys.apt.pkgs = {name: "1.0"}
            self.assertEqual(drivers.missing(w.ctx), [])
        w.m.sys.apt.pkgs = {}
        run(w)
        self.assertTrue(w.m.sys.apt.installed("nvidia-driver-620-open"))
        self.assertEqual(w.ctx.ui.report.warnings, [])
        self.assertIn("new drivers", " ".join(w.ctx.ui.report.reboots))

    def test_one_that_cannot_be(self):
        """A driver that fails does not stop the rest of the setup."""
        w = World(chosen=set())
        self.addCleanup(w.close)
        w.drivers = ["broadcom-sta-dkms"]
        answer = w.m.sys.proc.handler
        w.m.sys.proc.handler = lambda argv: (1, "") if argv[-2:] == ["ubuntu-drivers", "install"] else answer(argv)
        run(w)
        self.assertEqual([warning.split(":")[0] for warning in w.ctx.ui.report.warnings], ["The drivers could not be installed"])
        self.assertTrue(w.m.sys.files.is_file(w.ctx.paths.user_version))


    def test_one_that_is_cut(self):
        """The power goes out while it is installed: it is in the list, as what is installed by hand is not."""
        w = World(chosen=set())
        self.addCleanup(w.close)
        w.drivers = ["nvidia-driver-595"]
        w.ctx.sys.ledger.open(w.ctx.paths, "0.7.0", writing=True)
        answer, written = w.m.sys.proc.handler, []

        def handle(argv: list[str]) -> tuple[int, str]:
            """What the list says on the disk while the driver is being put."""
            if argv[-2:] == ["ubuntu-drivers", "install"]:
                written.append(w.m.sys.files.read_text(w.ctx.paths.system_list))
            return answer(argv)

        w.m.sys.proc.handler = handle
        run(w)
        self.assertIn('"nvidia-driver-595"', written[0])


class TestGaming(unittest.TestCase):
    """What the games of 32 bits need of the graphics card (specs/gaming/, AC5, AC6, AC7)."""

    def setUp(self):
        """A desktop with Steam ticked, its list open."""
        self.w = World(chosen={"steam"})
        self.addCleanup(self.w.close)
        self.apt = self.w.m.sys.apt

    def halves(self) -> set[str]:
        """The packages of 32 bits that there are, but Steam's own."""
        return self.apt.there_for("i386") - {"steam-libs-i386:i386", "libc6:i386"}

    def updated(self) -> None:
        """An update, with the list read again, as the command does it."""
        self.w.ctx.mode = UPDATE
        open_list(self.w.ctx, writing=True)
        run(self.w, UPDATE)

    def test_without_nvidia(self):
        """Mesa's half alone, and a second run has nothing to do. A driver whose settings are all that is left does not count."""
        self.w.m.sys.ledger.open(self.w.ctx.paths, VERSION, writing=True)
        run(self.w)
        self.assertEqual(self.halves(), {f"{name}:i386" for name in gaming.MESA})
        self.assertEqual({i.program for i in self.w.m.sys.ledger.items("apt") if i.name in self.halves()}, {"steam"})
        self.assertEqual((self.w.ctx.ui.report.warnings, planned(self.w)), ([], []))

    def test_with_the_driver_of_the_same_run(self):
        """NVIDIA's half too, of the version that has just been put; a server's one has its own."""
        for driver, half in (("nvidia-driver-620-open", "libnvidia-gl-620"), ("nvidia-driver-595-server", "libnvidia-gl-595-server")):
            w = World(chosen={"steam"})
            self.addCleanup(w.close)
            w.drivers = [driver]
            run(w)
            self.assertEqual({name for name in w.m.sys.apt.pkgs if name.startswith("libnvidia-gl")}, {half, f"{half}:i386"})
            self.assertEqual(w.ctx.ui.report.warnings, [])

    def test_another_branch(self):
        """Ubuntu moves the driver to another branch, and back: the next update brings the half of the one that there is. It is not taken
        for something that the person took out, though Mesa's is."""
        self.w.drivers = ["nvidia-driver-595-open"]
        self.w.m.sys.ledger.open(self.w.ctx.paths, VERSION, writing=True)
        run(self.w)
        del self.apt.pkgs["libgl1:i386"]
        for old, new in (("595", "620"), ("620", "595")):
            for name in (f"libnvidia-gl-{old}", f"libnvidia-gl-{old}:i386"):
                del self.apt.pkgs[name]
            self.apt.pkgs[f"libnvidia-gl-{new}"] = "1"
            self.updated()
            self.assertEqual(self.halves(), {"mesa-vulkan-drivers:i386", "libgl1-mesa-dri:i386", f"libnvidia-gl-{new}:i386"})
        self.assertEqual(self.w.ctx.ui.report.warnings, [])

    def test_versions_that_do_not_match(self):
        """Ubuntu's archive has not the two halves alike yet: a warning, Mesa's comes, and the next update tries again."""
        self.w.drivers = ["nvidia-driver-620-open"]
        answer = self.w.proc.handler
        self.w.proc.handler = lambda argv: (100, "") if argv[:3] == ["apt-get", "-s", "install"] and "libnvidia-gl-620:i386" in argv else answer(argv)
        run(self.w)
        self.assertEqual(self.halves(), {f"{name}:i386" for name in gaming.MESA})
        self.assertEqual([text.split(" (")[0] for text in self.w.ctx.ui.report.warnings], ["Libnvidia-gl-620:i386 cannot be put with what this computer has"])
        self.w.proc.handler = answer
        self.updated()
        self.assertIn("libnvidia-gl-620:i386", self.apt.pkgs)

    def test_without_steam(self):
        """Nothing of 32 bits: not with Steam unticked, nor in an update when it is there and they are not allowed. A plan with it ticked says it."""
        w = World(chosen=set())
        self.addCleanup(w.close)
        w.drivers = ["nvidia-driver-620-open"]
        run(w)
        w.m.sys.apt.pkgs["steam-launcher"] = "1"
        run(w, UPDATE)
        self.assertEqual((w.m.sys.apt.there_for("i386"), w.m.sys.apt.foreign), (set(), set()))
        self.assertIn("Install: mesa-vulkan-drivers:i386 libgl1-mesa-dri:i386 libgl1:i386", planned(self.w))


class TestSteamsTerminal(unittest.TestCase):
    """XTerm, which Steam's package brings and Ubuntu shows as two apps (specs/gaming/, AC15)."""

    def setUp(self):
        """A computer with Steam, put by Kinobu."""
        self.w = World(chosen={"steam"})
        self.addCleanup(self.w.close)
        self.apt, self.ledger = self.w.m.sys.apt, self.w.m.sys.ledger
        self.apt.along["steam-launcher"] = {"xterm"}
        for name in gaming.SHOWN_AS:
            self.w.m.write(f"{gaming.LAUNCHERS}/{name}", "# whose it is\n[Desktop Entry]\nName=XTerm\nExec=xterm\n")
        self.paths = [self.w.ctx.paths.applications / name for name in gaming.SHOWN_AS]
        self.run_as(INSTALL)

    def run_as(self, mode: str) -> None:
        """A whole run as the command does it."""
        self.w.ctx.mode = mode
        open_list(self.w.ctx, writing=True)
        self.ledger.begin("a run")
        run(self.w, mode)
        self.ledger.end()

    def there(self) -> list[bool]:
        """Which of the two are put."""
        return [self.w.m.real(path).exists() for path in self.paths]

    def test_hidden(self):
        """Both are there and not shown, the rest of them as the package has it; the terminal is Steam's in the list; a second run does nothing."""
        for path in self.paths:
            self.assertEqual(self.w.m.real(path).read_text(), "# whose it is\n[Desktop Entry]\nNoDisplay=true\nName=XTerm\nExec=xterm\n")
            self.assertTrue(self.ledger.find("file", str(path)))
        self.assertEqual((self.ledger.find("apt", "xterm").program, self.w.ctx.ui.report.warnings, planned(self.w)), ("steam", [], []))

    def test_an_update_does_it_too(self):
        """Where Steam was before this: an update hides it. Taken out by somebody it stays so, until an install."""
        for path in self.paths:
            self.w.m.real(path).unlink()
            self.ledger.lists["system"].pop(("file", str(path)))
        self.ledger.lists["system"].pop(("apt", "xterm"))
        self.ledger.save()
        self.run_as(UPDATE)
        self.assertEqual((self.there(), self.ledger.find("apt", "xterm").program), ([True, True], "steam"))
        self.w.m.real(self.paths[0]).unlink()
        for mode, wanted in ((UPDATE, [False, True]), (UPDATE, [False, True]), (INSTALL, [True, True])):
            self.run_as(mode)
            self.assertEqual(self.there(), wanted, mode)

    def test_somebodys_own(self):
        """Who asks for the terminal has it among the apps again, and so has who takes Steam out. A launcher that Kinobu did not put is not touched."""
        self.apt.automatic.discard("xterm")
        self.run_as(UPDATE)
        self.assertEqual(self.there(), [False, False])
        self.w.m.write(str(self.paths[0]), "theirs")
        self.apt.automatic.add("xterm")
        self.run_as(UPDATE)
        self.assertEqual((self.w.m.real(self.paths[0]).read_text(), self.there()), ("theirs", [True, True]))
        del self.apt.pkgs["steam-launcher"]
        self.run_as(UPDATE)
        self.assertEqual((self.there(), gaming.to_hide(self.w.ctx)), ([True, False], {}))

    def test_a_list_made_again(self):
        """It knows them, by what they say."""
        self.w.m.real(self.w.ctx.paths.system_list).unlink()
        open_list(self.w.ctx, writing=True)
        self.assertEqual({self.ledger.find("file", str(path)).program for path in self.paths}, {"steam"})
        self.assertEqual((self.ledger.find("apt", "xterm").sure, self.ledger.find("apt", "steam-launcher").sure), (False, False))


class TestWhatIsNotEssential(unittest.TestCase):
    """A package that one of the apps can do without, and that cannot be put now, does not stop an update."""

    def test_without_internet(self):
        """Each one is a warning, and the rest of the update is done."""
        w = World(chosen=set())
        self.addCleanup(w.close)
        run(w)
        for name in ("gir1.2-gudev-1.0", "gir1.2-ecal-2.0", "libgio-2.0-dev-bin"):
            del w.m.sys.apt.pkgs[name]
        w.ctx.ui.report.warnings.clear()
        with mock.patch.object(w.m.sys.apt, "install", mock.Mock(side_effect=KinobuError("E-APT", "no internet"))):
            run(w, UPDATE)
        self.assertEqual([line.split(":")[1] for line in w.ctx.ui.report.warnings], [" no internet (kinobu update tries again)"] * 3)


class TestSecondUser(unittest.TestCase):
    """Somebody else on a computer that is set up."""

    def test_dictation_and_the_weather(self):
        """They dictate as the first one does; and their city is looked for in the table that has every time zone."""
        w = World(mode=USER, system_writes=False)
        self.addCleanup(w.close)
        w.m.sys.apt.pkgs["handy"] = "0.10.3"
        for _again in range(2):                                    # once: what they change later is theirs
            run(w, USER)
        settings = json.loads(w.home(apps.HANDY_STORE).read_text())["settings"]
        self.assertEqual({key: settings[key] for key in apps.HANDY_SETTINGS}, apps.HANDY_SETTINGS)
        self.assertTrue(w.home(services.RETRY_FILE).exists())
        table = Path(re.search(r'open\("(.+?)"\)', desktop.WEATHER)[1])
        self.assertLessEqual({"Europe/Madrid", "Europe/Amsterdam", "Europe/Stockholm"},
                             {line.split("\t")[2].strip() for line in table.read_text().splitlines() if not line.startswith("#")})

    def test_without_handy(self):
        """Nothing is said of what is not there."""
        w, said = World(mode=USER, system_writes=False), []
        self.addCleanup(w.close)
        with mock.patch.object(w.ctx.ui, "ok", said.append):
            run(w, USER)
        self.assertFalse(w.home(apps.HANDY_STORE).exists() or [line for line in said if "Handy" in line])


class TestWhatEachOneSees(unittest.TestCase):
    """`kinobu check` and `kinobu plan`, for who may use sudo and for who may not."""

    def seen(self, w: World, *words: str) -> tuple[bool, str, str]:
        """(whether it looked at one's own part only, the mode of the plan, what it said)."""
        ui, own, modes = w.ctx.ui, [], []
        start = len(ui.out.getvalue())
        with mock.patch.object(cli, "requirements", lambda _ui, _sys, _paths, user_mode, **_: own.append(user_mode) or []), \
                mock.patch.object(cli, "plan", lambda _ui, ctx, _blocks: modes.append(ctx.mode) or 0), \
                mock.patch.object(cli, "show_hardware"), mock.patch.object(cli, "check_not_too_old"):
            self.assertEqual(cli.run_command(words[0], list(words[1:]), ui, w.m.sys, w.ctx.paths), 0)
        return own[0], modes[0] if modes else "", ui.out.getvalue()[start:]

    def test_each_one_their_part(self):
        """On a computer that is set up, who is no administrator is not told to become one: their own part needs no password."""
        w = World()
        self.addCleanup(w.close)
        w.proc.on("id", "-nG", out="ana users")
        self.assertEqual(self.seen(w, "check")[0], False)                       # not set up yet: somebody who may has to do it
        w.m.write(str(w.ctx.paths.system_version), "0.7.0\n")
        self.assertEqual(self.seen(w, "check")[0], True)
        self.assertEqual(self.seen(w, "plan")[:2], (True, USER))
        w.m.sys.files.system_writes = True
        w.proc.on("id", "-nG", out="tester adm sudo")
        self.assertEqual((self.seen(w, "check")[0], self.seen(w, "plan")[1]), (False, INSTALL))

    def test_the_plan_of_an_update(self):
        """It names no software: an update puts none. The one of another install names what is there."""
        w = World()
        self.addCleanup(w.close)
        w.proc.on("id", "-nG", out="tester adm sudo")
        for path in (w.ctx.paths.system_version, w.ctx.paths.user_version):
            w.m.write(str(path), "0.7.0\n")
        w.m.sys.apt.pkgs["vlc"] = "3"
        _own, mode, said = self.seen(w, "plan")
        self.assertEqual((mode, "Your software" in said), (UPDATE, False))
        _own, mode, said = self.seen(w, "plan", "install")
        self.assertEqual((mode, "VLC" in said, "Google Chrome" in said), (INSTALL, True, False))


class TestAdministrator(unittest.TestCase):
    """The one who updates the computer without having set up their own user."""

    def test_an_update_is_not_a_first_time(self):
        """It has not all that a first time has: the login goes on offering it, and the end says it."""
        w = World(chosen=set())
        self.addCleanup(w.close)
        run(w)
        version = w.m.real(w.ctx.paths.user_version)
        for there in (True, False):
            if not there:
                version.unlink()
            w.ctx.ui.report.next_steps.clear()
            run(w, UPDATE)
            self.assertEqual(version.exists(), there)
            self.assertEqual(any("kinobu user" in line for line in w.ctx.ui.report.next_steps), not there)
        run(w, INSTALL)
        self.assertTrue(version.exists())


class TestVoice(unittest.TestCase):
    """Willow's settings and voices."""

    def test_config_kept(self):
        """The engine the user chose stays; a config without one gets Kokoro."""
        for text, engine in (('{"engine": "piper", "voice": "x"}', "piper"), ("{}", "kokoro")):
            w = World(chosen=set())
            self.addCleanup(w.close)
            w.m.write("/home/tester/.config/kinobu/voice.json", text)
            run(w)
            self.assertEqual(json.loads(w.m.real("/home/tester/.config/kinobu/voice.json").read_text())["engine"], engine)

    def test_a_model_that_was_cut(self):
        """One that a power cut left empty or by halves is brought again; one that is whole, not."""
        w = World(chosen=set())
        self.addCleanup(w.close)
        run(w)
        self.assertEqual(set(voice.SIZES), {*voice.KOKORO, *(f"{v.rsplit('/')[-1]}.onnx" for vs in voice.PIPER.values() for v, *_ in vs)})
        names = [*voice.KOKORO, f"{voice.PIPER[voice.language()][0][0].rsplit('/')[-1]}.onnx.json"]
        for name in names:
            w.m.real(f"{voice.models(w.ctx)}/{name}").write_bytes(b"" if name.endswith("json") else b"fix")
        w.m.sys.net.got.clear()
        run(w)
        self.assertEqual(sorted(url.rsplit("/", 1)[-1] for url in w.m.sys.net.got if "releases/download/model" in url or "piper" in url), sorted(names))

    def test_language(self):
        """Voices exist for the languages offered; others fall back to English."""
        self.assertTrue(set(voice.PIPER) >= {"en", "es"})


class TestTerminal(unittest.TestCase):
    """files/shell/bashrc.sh in a real bash, with a home and tools of the test's own."""

    TOOLS = {"fzf": "echo 'fzf_ready=yes'", "zoxide": "echo 'z() { :; }'", "eza": "", "batcat": "", "fdfind": ""}

    def ask(self, tools, flags="-ic", **more) -> tuple[list[str], str]:
        """What a bash that read the block knows, and its errors."""
        with tempfile.TemporaryDirectory() as home:
            (Path(home) / "bin").mkdir()
            for name in tools:
                tool = Path(home) / "bin" / name
                tool.write_text(f"#!/bin/sh\n{self.TOOLS[name]}\n")
                tool.chmod(0o755)
            (Path(home) / "block").write_text(shell.bashrc_block())
            known = ('source ~/block; echo "${fzf_ready:-}"; type -t z lt bat fd; alias ll; '
                     'echo "${FZF_DEFAULT_OPTS-none} ${BAT_THEME-none}"; [[ $(type -t ls) == file ]] && echo "ls as ever"')
            done = subprocess.run(["/bin/bash", "--norc", flags, known], capture_output=True, text=True, check=False, cwd=home,
                                  stdin=subprocess.DEVNULL, start_new_session=True,
                                  env={"HOME": home, "PATH": f"{home}/bin", "LC_ALL": "C", **more})
        return done.stdout.split("\n"), done.stderr

    def test_tools(self):
        """With all of them; in an agent's shell, none; a value of the person's own is kept."""
        usual = ["alias ll='ls -lhav'"]
        self.assertEqual(self.ask(self.TOOLS)[0][:7], ["yes", "function", "alias", "alias", "alias", *usual, "--color=16 ansi"])
        self.assertEqual(self.ask(self.TOOLS, "-c")[0][:3], ["", *usual, "none none"])
        self.assertIn("--height=9 Nord", self.ask(self.TOOLS, FZF_DEFAULT_OPTS="--height=9", BAT_THEME="Nord")[0])

    def test_each_missing(self):
        """Without one of them, or any, the terminal opens without an error and the others work."""
        for gone in self.TOOLS:
            out, errors = self.ask([name for name in self.TOOLS if name != gone])
            self.assertEqual(out[:5].count("alias") + out[:5].count("function") + out[:1].count("yes"), 4, gone)
            self.assertNotIn("not found", errors, gone)
        self.assertNotIn("not found", self.ask([])[1])

    def test_what_was_theirs(self):
        """Oh My Bash changes what a terminal always did: that comes back, and as the person had it above Kinobu's part."""
        omb = "set -o noclobber\nCDPATH=.:~\nalias cd='cd -v' wget='wget -c'\n"
        said = "shopt -po noclobber; echo \"${CDPATH-none}\"; alias cd wget 2>/dev/null; declare -p kinobu_was 2>/dev/null"
        for theirs, wanted in (("", ["set +o noclobber", "none"]),
                               ("set -o noclobber; CDPATH=/srv; alias cd='pushd'", ["set -o noclobber", "/srv", "alias cd='pushd'"])):
            with self.subTest(theirs), tempfile.TemporaryDirectory() as home:
                (Path(home) / ".oh-my-bash").mkdir()
                (Path(home) / ".oh-my-bash/oh-my-bash.sh").write_text(omb)
                (Path(home) / "block").write_text(shell.bashrc_block())
                done = subprocess.run(["/bin/bash", "--norc", "-ic", f"{theirs}\nsource ~/block\n{said}"], capture_output=True, text=True, check=False,
                                      cwd=home, stdin=subprocess.DEVNULL, start_new_session=True, env={"HOME": home, "PATH": "/nowhere", "LC_ALL": "C"})
                self.assertEqual(done.stdout.splitlines(), wanted, done.stderr)

    def test_which_java(self):
        """The one of now; the one of before when that one could not be downloaded; and none that is not there."""
        with tempfile.TemporaryDirectory() as folder:
            block = shell.bashrc_block().replace("/opt/java", folder)
            known = 'source /dev/stdin <<<"$BLOCK"; echo "${JAVA_HOME:-none}"; type -P java || echo "no java"; declare -F kinobu_path'
            for version in ("", "24.0.1", apps.GRAAL_VERSION):
                there = Path(folder, f"graalvm-jdk-{version}")
                if version:
                    (there / "bin").mkdir(parents=True)
                    (there / "bin/java").write_text("#!/bin/sh\n")
                    (there / "bin/java").chmod(0o755)
                done = subprocess.run(["/bin/bash", "--norc", "-c", known], capture_output=True, text=True, check=False, stdin=subprocess.DEVNULL,
                                      env={"HOME": "/nowhere", "PATH": "/nowhere/bin", "LC_ALL": "C", "BLOCK": block})
                self.assertEqual(done.stdout.split("\n")[:-1], [str(there), f"{there}/bin/java"] if version else ["none", "no java"], done.stderr)

    def test_their_own_java(self):
        """The one that they named, before Kinobu's part of ~/.bashrc, is the one that there is."""
        with tempfile.TemporaryDirectory() as folder:
            (there := Path(folder, f"graalvm-jdk-{apps.GRAAL_VERSION}/bin")).mkdir(parents=True)
            (there / "java").write_text("#!/bin/sh\n")
            (there / "java").chmod(0o755)
            block = shell.bashrc_block().replace("/opt/java", folder)
            for named, java, path in (("/home/x/.sdkman/candidates/java/current", "/home/x/.sdkman/candidates/java/current", "none"),
                                      (f"{folder}/graalvm-jdk-24.0.1", str(there.parent), f"{there}/java")):
                done = subprocess.run(["/bin/bash", "--norc", "-c", 'source /dev/stdin <<<"$BLOCK"; echo "$JAVA_HOME"; type -P java || echo none'],
                                      capture_output=True, text=True, check=False, stdin=subprocess.DEVNULL,
                                      env={"HOME": "/nowhere", "PATH": "/nowhere/bin", "LC_ALL": "C", "BLOCK": block, "JAVA_HOME": named})
                self.assertEqual(done.stdout.split("\n")[:2], [java, path], done.stderr)

    def test_without_its_font(self):
        """No terminal is told to use a font that could not be put. One that is told already, and has it no more, has it with an update."""
        w = World()
        self.addCleanup(w.close)
        dconf, font = w.m.sys.dconf, f"{shell.PTYXIS}/font-name"
        with mock.patch.object(shell, "install_font", side_effect=KinobuError("E-DOWNLOAD", "no internet")):
            run(w)
        self.assertEqual((dconf.read(font), dconf.read(f"{shell.PTYXIS}/use-system-font"), dconf.read(f"{shell.PTYXIS}/restore-session")), ("", "", "false"))
        self.assertFalse(w.home(".config/Code").exists())
        run(w, UPDATE)
        self.assertFalse(w.fonts)
        dconf.write(font, f"'{shell.NERD_FONT_FAMILY} 11'")
        run(w, UPDATE)
        self.assertTrue(w.fonts)

    def test_a_font_that_was_cut(self):
        """With some of its styles only, or out of its place, it is not there: it is put again, whole, and what is not Kinobu's stays."""
        w = World()
        self.addCleanup(w.close)
        w.fonts = True
        self.assertTrue(shell.font_installed(w.ctx))
        w.m.write(f"/home/tester/{shell.FONT_FOLDER}.new/UbuntuSansMonoNerdFontMono-Bold.ttf", "cut")
        self.assertFalse(shell.font_installed(w.ctx))
        w.m.sys.files.remove_user(w.ctx.paths.home / f"{shell.FONT_FOLDER}.new")
        with mock.patch.object(w.proc, "out", lambda argv, **_: ":style=Bold\n"):
            self.assertFalse(shell.font_installed(w.ctx))
        w.m.write(f"/home/tester/{shell.FONT_FOLDER}/UbuntuSansMonoNerdFontMono-Bold.ttf", "cut")
        shell.install_font(w.ctx)
        self.assertEqual(sorted(w.m.sys.files.listdir(w.ctx.paths.home / shell.FONT_FOLDER)), ["UbuntuSansMonoNerdFontMono-Regular.ttf"])

    def test_an_update_brings_them(self):
        """The step is in an install and in an update."""
        w = World(chosen=set())
        self.addCleanup(w.close)
        for mode in (None, UPDATE):
            if mode:
                w.ctx.mode = mode
            self.assertIn("shell.tools", [getattr(step, "id", "") for step in shell.steps(w.ctx)], mode)


class TestShortcuts(unittest.TestCase):
    """Kinobu's keys win; the user's own shortcuts keep their names."""

    def test_keys(self):
        """Accelerators compare and print as the cheat sheet shows them."""
        self.assertEqual(shortcuts.pretty("<Super><Shift>Page_Up"), "Super + Shift + PgUp")
        self.assertEqual(shortcuts.accel_id("<Super><Primary>Left"), shortcuts.accel_id("<Control><Super>left"))
        self.assertEqual(shortcuts.pretty_all("<Super>q <Alt>F4"), "Super + Q  or  Alt + F4")

    def test_the_rule(self):
        """What Trail teaches is true of every key, so one that is added later keeps to it (specs/shortcuts, AC6)."""
        for group, accels, action, target in shortcuts.SHORTCUTS:
            for mods, key in map(shortcuts.split_accel, accels.split()):
                if len(key) != 1 or not key.isalpha():
                    continue
                said = (accels, action)
                match sorted(mods):
                    case ["shift", "super"]:
                        self.assertEqual(group == "Apps", key not in "srt", said)
                        self.assertTrue(group == "Apps" or action in ("Screenshot", "Record the screen", "Copy the text of the screen"), said)
                    case ["primary", "super"]:
                        self.assertTrue(target.startswith(("launch:settings ", "launch:themes")), said)
                    case ["alt", "super"]:
                        self.assertTrue(action.startswith("Mute"), said)

    def test_no_key_twice(self):
        """Each key does one thing. The terminal's are its own, and only there."""
        found = [shortcuts.accel_id(key) for group, accels, *_ in shortcuts.SHORTCUTS if group != "Terminal" for key in accels.split()]
        self.assertEqual(sorted(found), sorted(set(found)))
        self.assertEqual({row[0] for row in shortcuts.SHORTCUTS}, set(shortcuts.GROUPS))

    def test_one_name_in_spanish(self):
        """Trail, Sprout and Willow call a key the same: "Mayús" and "Enter" (specs/from-omarchy, AC22)."""
        texts = json.loads((files_dir() / "i18n/es.json").read_text())
        said = {f"{part}.{key}": text for part, rows in texts.items() for key, text in rows.items()}
        self.assertEqual([key for key, text in said.items() if "Shift" in str(text) or "Intro" in str(text)], [])
        self.assertEqual((said["trail.Shift"], said["trail.Enter"]), ("Mayús", "Enter"))
        self.assertIn("Super+Mayús+Enter", said["welcome.p5.body"])

    def test_the_text_of_the_screen(self):
        """An update from 0.6.0 brings its key and its packages; without internet that is a warning, and the update goes on."""
        w = World(chosen=set())
        self.addCleanup(w.close)
        packages = catalogue.packages_of("screentext")[1]
        self.assertEqual(shortcuts.SHORTCUTS[-1][3], "launch:text")
        real = w.m.sys.apt.install

        def cut(names, **more):
            """No internet for these."""
            if set(names) & set(packages):
                raise KinobuError("E-APT", "no internet")
            real(names, **more)
        with mock.patch.object(shortcuts, "SHORTCUTS", shortcuts.SHORTCUTS[:-1]), mock.patch.object(w.m.sys.apt, "install", cut):
            run(w)
        report, db = w.ctx.ui.report, w.m.sys.dconf.db
        self.assertEqual(report.warnings, ["What reads the text of the screen could not be installed: no internet (kinobu update tries again)"])
        path = shortcuts.custom_path(sum(target.startswith("launch:") for *_, target in shortcuts.SHORTCUTS) - 1)
        self.assertNotIn(path + "binding", db)
        report.warnings.clear()
        run(w, UPDATE)
        self.assertEqual((db[path + "binding"], report.warnings), ("'<Super><Shift>t'", []))
        self.assertTrue(db[path + "command"].endswith("kinobu-launch text'"))
        self.assertTrue(all(map(w.m.sys.apt.installed, packages)))

    def test_another_name_keeps_the_keys(self):
        """From 0.6.0, where Super+M had another name: no key changes."""
        w = World(chosen=set())
        self.addCleanup(w.close)
        was = tuple((group, keys, "Quick settings" if keys == "<Super>m" else action, target)
                    for group, keys, action, target in shortcuts.SHORTCUTS)
        with mock.patch.object(shortcuts, "SHORTCUTS", was):
            run(w)
        before = {k: v for k, v in w.m.sys.dconf.db.items() if "keybinding" in k}
        run(w, UPDATE)
        self.assertEqual({k: v for k, v in w.m.sys.dconf.db.items() if "keybinding" in k}, before)
        self.assertIn("Quick settings menu", w.m.sys.files.read_text(w.ctx.paths.data / "shortcuts.tsv"))

    def test_update(self):
        """From the shortcuts of 0.5.3: the new ones come, each key of a shortcut with a folder of its own, and what the person
        changed stays."""
        w = World(chosen=set())
        self.addCleanup(w.close)
        w.m.sys.ledger.open(w.m.paths, "0.5.3", True)
        old = [("Apps", accels.split()[0], action, target) for _group, accels, action, target in shortcuts.SHORTCUTS
               if target.startswith("launch:")][:11]
        close = "/org/gnome/desktop/wm/keybindings/close"
        old += [("Windows", "<Super>q <Alt>F4", "Close window", close),
                ("Windows", "<Super>h", "Minimise window", "/org/gnome/desktop/wm/keybindings/minimize")]
        with mock.patch.object(shortcuts, "SHORTCUTS", tuple(old)):
            run(w)
        db, path = w.m.sys.dconf.db, shortcuts.custom_path
        self.assertEqual((db[close], db[path(1) + "binding"], path(1, 1) + "binding" in db), ("['<Super>q', '<Alt>F4']", "'<Super>e'", False))
        db[path(2) + "binding"] = "'<Super>F8'"                                  # the browser, by them
        db["/org/gnome/desktop/wm/keybindings/minimize"] = "['<Super>F7']"
        db["/org/gnome/desktop/wm/keybindings/lower"] = "['<Super>b']"         # on the key that they left free
        run(w)
        self.assertEqual(db[close], "['<Super>q', '<Super>w', '<Alt>F4']")
        self.assertEqual((db[path(1) + "binding"], db[path(1, 1) + "binding"]), ("'<Super>e'", "'<Super><Shift>f'"))
        self.assertEqual(db[path(1, 1) + "command"], db[path(1) + "command"])
        self.assertEqual((db[path(2) + "binding"], db["/org/gnome/desktop/wm/keybindings/minimize"]), ("'<Super>F8'", "['<Super>F7']"))
        self.assertEqual(db["/org/gnome/desktop/wm/keybindings/lower"], "['<Super>b']")
        self.assertIn("kinobu-1-2/", db[shortcuts.MEDIA + "/custom-keybindings"])
        self.assertEqual([i for i, always in run(w).applied if not always and "shortcuts" in i], [])

    def test_one_that_the_person_took_out(self):
        """GNOME's Settings empties a shortcut that is deleted, or put back to its own: an update leaves it so, with its key for
        whatever they gave it to; an install brings Kinobu's back."""
        w = World(chosen=set())
        self.addCleanup(w.close)
        w.m.sys.ledger.open(w.m.paths, VERSION, True)
        run(w)
        db, listed = w.m.sys.dconf.db, shortcuts.MEDIA + "/custom-keybindings"
        before = dict(db)
        dictation = next(shortcuts.custom_path(n) for n, (_, _, _, target) in enumerate(s for s in shortcuts.SHORTCUTS if s[3].startswith("launch:"))
                         if target == "launch:dictation")
        source = "/org/gnome/desktop/wm/keybindings/switch-input-source"
        for key in ("name", "command", "binding"):
            del db[dictation + key]
        db[listed] = db[listed].replace(f"'{dictation}', ", "")
        del db[source], db["/org/gnome/desktop/wm/keybindings/close"]
        db["/org/gnome/desktop/wm/keybindings/lower"] = "['<Super>space', '<Super>q']"
        theirs = dict(db)
        for mode in (UPDATE, USER_UPDATE):
            run(w, mode)
            self.assertEqual({k: v for k, v in db.items() if "keybinding" in k}, {k: v for k, v in theirs.items() if "keybinding" in k}, mode)
        run(w, INSTALL)
        self.assertEqual({k: db.get(k) for k in before if "keybinding" in k}, {k: v for k, v in before.items() if "keybinding" in k})

    def test_user_shortcut_loses_kinobu_key(self):
        """A custom shortcut on Super+E loses the keys (a warning); one on other keys is kept."""
        w = World(chosen=set())
        self.addCleanup(w.close)
        db = w.m.sys.dconf.db
        base = shortcuts.MEDIA + "/custom-keybindings/"
        db[shortcuts.MEDIA + "/custom-keybindings"] = f"['{base}custom0/', '{base}custom1/']"
        db[base + "custom0/name"], db[base + "custom0/binding"] = "'Notes'", "'<Super>e'"
        db[base + "custom1/name"], db[base + "custom1/binding"] = "'Music'", "'<Super>F9'"
        run(w)
        self.assertEqual(db[base + "custom0/binding"], "''")
        self.assertEqual(db[base + "custom1/binding"], "'<Super>F9'")
        self.assertIn(f"{base}custom1/", db[shortcuts.MEDIA + "/custom-keybindings"])
        self.assertTrue(any('"Notes"' in x for x in w.ctx.ui.report.warnings))

    def test_a_new_one_of_theirs_changes_nothing(self):
        """Settings puts a new shortcut at the end of the list: there is nothing to do, neither in an update nor in an install."""
        w = World(chosen=set())
        self.addCleanup(w.close)
        w.m.sys.ledger.open(w.m.paths, VERSION, True)
        run(w)
        listed = shortcuts.MEDIA + "/custom-keybindings"
        w.m.sys.dconf.db[listed] = to_gvariant([*from_gvariant(w.m.sys.dconf.db[listed]), listed + "/custom0/"])
        self.assertEqual(shortcuts.missing(w.ctx), {})


class TestTheirs(unittest.TestCase):
    """What the person has in another way is left as it is, and no step stops at it."""

    def test_settings_that_are_no_object(self):
        """Plain JSON, but a list or a word: nothing is written over them."""
        files = (".config/Code/User/settings.json", ".claude/settings.json", ".config/kinobu/voice.json", ".local/share/com.pais.handy/settings_store.json")
        for text in ("[1]", '"x"', "null", "{} // mine"):
            w = World()
            self.addCleanup(w.close)
            for path in files:
                w.m.write(f"/home/tester/{path}", text)
            run(w)
            self.assertEqual([w.m.real(f"/home/tester/{path}").read_text() for path in files], [text] * 4)

    def test_a_tunnel(self):
        """OpenVPN goes on with one of theirs; with none, it is turned off."""
        for there, state in (("/etc/openvpn/work.conf", "enabled"), ("/etc/openvpn/client/README", "disabled")):
            w = World(chosen=set())
            self.addCleanup(w.close)
            w.m.write(there, "x")
            run(w)
            self.assertEqual(w.units["openvpn.service"], state)

    def test_a_uv_of_another_kind(self):
        """Without what its installer leaves it refuses to update itself: it is not asked to, with no warning."""
        for receipt in (True, False):
            w = World(chosen=set())
            self.addCleanup(w.close)
            run(w)
            if not receipt:
                w.m.real("/home/tester/.config/uv/uv-receipt.json").unlink()
            w.proc.calls.clear()
            run(w, UPDATE)
            self.assertEqual(any(argv[-2:] == ["self", "update"] for argv, _ in w.proc.calls), receipt)
            self.assertEqual("left as it is" in w.m.sys.output(), not receipt)


class TestTakenOut(unittest.TestCase):
    """What the person takes out, or has in another way, after Kinobu stays as they left it."""

    def setUp(self):
        """A computer with Kinobu whole, set up some time ago."""
        env = mock.patch.dict("os.environ", {"USER": "tester", "LOGNAME": "tester"})
        env.start()
        self.addCleanup(env.stop)
        self.w = World()
        self.addCleanup(self.w.close)
        self.run_as(INSTALL)

    def run_as(self, mode: str) -> str:
        """A whole run as the command does it, with the list read and written; what it says."""
        start = len(self.w.ctx.ui.out.getvalue())
        self.w.ctx.mode = mode
        open_list(self.w.ctx, writing=True)
        ledger = self.w.m.sys.ledger
        ledger.begin("a run")
        run(self.w, mode)
        ledger.end()
        return self.w.ctx.ui.out.getvalue()[start:]

    def without(self, path: str, begin: str, end: str) -> None:
        """A file of theirs without Kinobu's part."""
        file = self.w.home(path)
        file.write_text(re.sub(re.escape(begin) + ".*?" + re.escape(end), "", file.read_text(), flags=re.S))

    def there(self) -> dict[str, bool]:
        """What of all that they take out is there."""
        w, claude = self.w, json.loads(self.w.home(".claude/settings.json").read_text())
        files = (".claude/skills/kinobu-dev", ".claude/agents/kinobu-inspector.md", ".config/fastfetch/config.jsonc")
        return {**{path: w.home(path).exists() for path in files}, "splash": w.m.real(SPLASH).exists(),
                "login": w.units.get("kinobu-login-screen.service") == "enabled",
                "bashrc": shell.BEGIN in w.home(".bashrc").read_text(), "note": context.BEGIN in w.home(".claude/CLAUDE.md").read_text(),
                "hook": "Stop" in claude.get("hooks", {}), "style": "outputStyle" in claude, "adm": "tester:adm" in w.m.sys.members(),
                **{name: name in w.m.sys.apt.pkgs for name in ("fzf", "handy", "tesseract-ocr")}, "uv": w.home(".local/bin/uv").exists(),
                "pack": self.pack().is_dir()}

    def pack(self) -> Path:
        """The folder of an icon pack."""
        return self.w.m.real(look.pack_folders(self.w.ctx, look.PACKS[0][3])[0])

    def test_steam(self):
        """Taken out, with its 32 bits, no update brings anything of it back; an install where it is ticked does."""
        apt = self.w.m.sys.apt
        ours = {name for name in apt.pkgs if name.startswith("steam-") or name.endswith(":i386")}
        self.assertLessEqual({"steam-launcher", "steam-libs-i386:i386"}, ours)
        for name in ours:
            del apt.pkgs[name]
        apt.foreign.clear()
        for _again in range(2):
            self.run_as(UPDATE)
            self.assertEqual((ours & set(apt.pkgs), apt.foreign), (set(), set()))
        self.run_as(INSTALL)
        self.assertEqual((ours - set(apt.pkgs), apt.foreign), (set(), {"i386"}))

    def test_what_they_take_out(self):
        """No update brings it back, one after another; the rest is there. An install does: it is the way to have all of it again."""
        self.assertEqual(set(self.there().values()), {True}, self.there())
        w = self.w
        self.without(".bashrc", shell.BEGIN, shell.END)
        self.without(".claude/CLAUDE.md", context.BEGIN, context.END)
        for path in (".claude/skills/kinobu-dev", ".claude/agents/kinobu-inspector.md", ".config/fastfetch/config.jsonc", ".local/bin/uv"):
            w.home(path).unlink()
        settings = json.loads(w.home(".claude/settings.json").read_text())
        del settings["hooks"]["Stop"], settings["outputStyle"]
        w.home(".claude/settings.json").write_text(json.dumps(settings))
        for name in ("fzf", "handy", "tesseract-ocr"):
            del w.m.sys.apt.pkgs[name]
        w.edit_group("adm", "tester", add=False)
        shutil.rmtree(w.m.real(SPLASH))
        shutil.rmtree(self.pack())
        for unit in branding.UNITS:
            w.units[unit] = "disabled"
        for _again in range(3):
            said = self.run_as(UPDATE)
            self.assertEqual(set(self.there().values()), {False}, self.there())
        self.assertEqual(said.count("you took it out, and it stays so (kinobu install puts it back)"), 7)
        self.assertTrue(w.home(".claude/skills/kinobu-system").exists())
        self.assertIn("Notification", json.loads(w.home(".claude/settings.json").read_text())["hooks"])
        self.assertEqual(w.ctx.ui.report.warnings, [])
        self.run_as(INSTALL)
        self.assertEqual(set(self.there().values()), {True}, self.there())
        self.assertEqual(w.m.sys.ledger.items("out"), [])

    def test_one_list_of_extensions_and_then_the_other(self):
        """GNOME turns off what goes off, and ends, before the other list changes: with both at once it breaks one of the rest."""
        w = World(chosen=set())                    # it has never turned one off
        self.addCleanup(w.close)
        dconf, order, out = w.m.sys.dconf, [], {*desktop.OFF_EXTENSIONS}
        on, off, _all = desktop.EXTENSION_KEYS
        dconf.db.update({on: to_gvariant([*desktop.OFF_EXTENSIONS, "theirs@x"]), off: "@as []"})
        change, gdbus = dconf._change, w.gdbus
        with mock.patch.object(dconf, "_change", lambda changes: order.append({*changes} & {on, off}) or change(changes)), \
                mock.patch.object(w, "gdbus", lambda rest: order.append("asked") or gdbus(rest)):
            step = desktop.extensions_step()
            self.assertIsNotNone(step.check(w.ctx))
            step.apply(w.ctx)
        self.assertIsNone(step.check(w.ctx))
        self.assertEqual(order, [{off}, "asked", {on}])
        self.assertEqual((out & {*from_gvariant(dconf.db[on])}, {*from_gvariant(dconf.db[off])}), (set(), out))

    def test_what_they_have_in_another_way(self):
        """Neither an update nor another install changes it."""
        w, db = self.w, self.w.m.sys.dconf.db
        ptyxis, folder = "/org/gnome/Ptyxis", desktop.APP_FOLDERS[0][0]
        theirs = {f"{ptyxis}/restore-session": "true", f"{ptyxis}/font-name": "'Mono 14'", desktop.GEARY_KEY: "false",
                  f"{desktop.FOLDERS}/{folder}/apps": "['org.gnome.Loupe.desktop']"}
        self.assertLessEqual(set(theirs), set(db))
        db.update(theirs)
        on, off, _all = desktop.EXTENSION_KEYS
        gone, back = desktop.EGO_EXTENSIONS[0], desktop.OFF_EXTENSIONS[0]
        db[on] = to_gvariant([e for e in from_gvariant(db[on]) if e not in (gone, own.OWN_EXTENSION)] + [back])
        db[off] = to_gvariant([e for e in from_gvariant(db[off]) if e != back])
        w.browser, w.units["openvpn.service"] = "firefox_firefox.desktop", "enabled"
        w.m.sys.apt.pkgs["cloud-init"] = "25.4"
        w.home(".local/bin/codex").write_text("")
        w.home(".config/kinobu/agent").write_text("/home/tester/.local/bin/codex\n")
        w.home(".config/kinobu/ripple.json").unlink()
        w.home(".config/autostart/geary-autostart.desktop").unlink()
        claude, handy = w.home(".claude/settings.json"), w.home(apps.HANDY_STORE)
        claude.write_text(claude.read_text().replace('"verbose": false', '"verbose": true'))
        spoken = json.loads(handy.read_text())
        spoken["settings"].update(selected_language="auto", typing_tool="wtype", custom_words=[])
        handy.write_text(json.dumps(spoken))
        w.m.real("/var/lib/AccountsService/icons/tester").unlink()
        for mode in (UPDATE, INSTALL, UPDATE):
            self.run_as(mode)
            self.assertEqual({key: db[key] for key in theirs}, theirs, mode)
            self.assertEqual(({gone, own.OWN_EXTENSION, back} & set(from_gvariant(db[on])), back in from_gvariant(db[off])), ({back}, False), mode)
            self.assertEqual((w.browser, w.units["openvpn.service"], "cloud-init" in w.m.sys.apt.pkgs), ("firefox_firefox.desktop", "enabled", True), mode)
            self.assertEqual(w.home(".config/kinobu/agent").read_text(), "/home/tester/.local/bin/codex\n", mode)
            self.assertIs(json.loads(claude.read_text())["verbose"], True, mode)
            self.assertEqual(json.loads(handy.read_text())["settings"], spoken["settings"], mode)
            for path in (".config/kinobu/ripple.json", ".config/autostart/geary-autostart.desktop"):
                self.assertFalse(w.home(path).exists(), (mode, path))
            self.assertFalse(w.m.real("/var/lib/AccountsService/icons/tester").exists(), mode)
        self.assertEqual(w.ctx.ui.report.warnings, [])

    def test_geary_at_the_login(self):
        """Its entry, changed by somebody (off, or with a wait), is theirs in an install too; taken out, only an install puts it back."""
        entry = self.w.home(".config/autostart/geary-autostart.desktop")
        ours = entry.read_text()
        for mode in (UPDATE, INSTALL):
            entry.write_text(ours + "X-GNOME-Autostart-enabled=false\n")
            self.run_as(mode)
            self.assertEqual(entry.read_text(), ours + "X-GNOME-Autostart-enabled=false\n", mode)
        for mode, there in ((UPDATE, False), (INSTALL, True)):
            entry.unlink()
            self.run_as(mode)
            self.assertIs(entry.exists(), there, mode)
            entry.touch()

    def test_what_was_theirs_before_the_list(self):
        """A setting that the person had already in another way when the list began: another install leaves it. What has no value at all it puts,
        and a new user begins with all of Kinobu's."""
        w, db, ledger = self.w, self.w.m.sys.dconf.db, self.w.m.sys.ledger
        view, asks = "/org/gnome/nautilus/preferences/default-folder-viewer", "/org/gnome/desktop/screensaver/lock-enabled"
        kinobus = {key: db[key] for key in (view, asks)}
        open_list(w.ctx, writing=True)
        for key in kinobus:
            ledger.lists["user"].pop(("setting", key), None)
            db.pop(key)
        db[view] = "'icon-view'"
        ledger.save()
        self.run_as(INSTALL)
        self.assertEqual((db[view], db[asks]), ("'icon-view'", kinobus[asks]))
        w.m.sys.files.remove_user(w.ctx.paths.user_version)
        self.run_as(INSTALL)
        self.assertEqual(db[view], kinobus[view])

    def test_the_apps_are_theirs(self):
        """Neither the dock nor the order of the apps is ever written; the folders, once: taken out or changed, no run brings them back."""
        db, layout = self.w.m.sys.dconf.db, "/org/gnome/shell/app-picker-layout"
        self.assertEqual(({desktop.DOCK_KEY, layout} & set(db), set(from_gvariant(db[desktop.CHILDREN])) >= {"System", "Settings", "Utilities"}), (set(), True))
        mine = {desktop.DOCK_KEY: "['x.desktop']", layout: "[{'mine': <{'position': <0>}>}]", desktop.CHILDREN: "['Utilities', 'mine']",
                f"{desktop.FOLDERS}/Utilities/apps": "['org.gnome.Papers.desktop', 'x.desktop']", f"{desktop.FOLDERS}/mine/apps": "['org.gnome.Settings.desktop']"}
        db.update(mine)
        for mode in (UPDATE, INSTALL, UPDATE):
            self.run_as(mode)
            self.assertEqual({key: db[key] for key in mine}, mine, mode)

    def test_the_four_are_forgotten(self):
        """The apps that Grove took the place of are not named any more in the dock, in the app grid nor in the list, where a removal would put
        them back from. What the person had made theirs goes on being theirs, in its order; the rest of it is not touched."""
        w, dconf, dock = self.w, self.w.m.sys.dconf, desktop.DOCK_KEY
        settings, mine = (f"{desktop.FOLDERS}/{one}/apps" for one in ("Settings", "Mine"))
        four, gnomes, last = [*own.BEFORE_GROVE], "org.gnome.Settings.desktop", "org.gnome.Extensions.desktop"
        clean = from_gvariant(dconf.read(settings))
        self.assertEqual(clean, [gnomes, desktop.GROVE, last])
        self.assertNotIn("Seasons", self.run_as(UPDATE))

        open_list(w.ctx, writing=True)                                                       # as 0.8.0 left it
        for value in ("@as []", to_gvariant([gnomes, desktop.GROVE, *four, last])):
            dconf.write(settings, value)
        dconf.db.update({desktop.CHILDREN: to_gvariant([*from_gvariant(dconf.read(desktop.CHILDREN)), "Mine"]), mine: to_gvariant(["x.desktop", four[0], desktop.GROVE])})
        dconf.write(mine, to_gvariant(["x.desktop", desktop.GROVE, four[0]]))
        dconf.write(dock, to_gvariant([desktop.GROVE, "a.desktop"]))                         # until 0.8.0 Kinobu wrote the dock
        w.m.sys.ledger.save()
        dconf.db.update({dock: to_gvariant(["a.desktop", desktop.GROVE, four[1], "b.desktop"])})      # the person's
        self.assertTrue(dconf.theirs(dock))
        self.assertIn("Nothing names Seasons, Ripple, Echo and Iris any more", self.run_as(UPDATE))
        self.assertEqual([from_gvariant(dconf.read(key)) for key in (settings, dock, mine)],
                         [clean, ["a.desktop", desktop.GROVE, "b.desktop"], ["x.desktop", desktop.GROVE]])
        self.assertEqual([dconf.theirs(key) for key in (settings, dock, mine)], [False, True, False])
        self.assertEqual(w.m.sys.ledger.find("setting", mine).data, {"was": f"['x.desktop', '{desktop.GROVE}']", "now": f"['x.desktop', '{desktop.GROVE}']"})
        for part in ("user_list", "system_list"):
            self.assertEqual([one for one in four if one in w.m.real(getattr(w.ctx.paths, part)).read_text()], [])
        self.assertNotIn("Seasons", self.run_as(UPDATE))
        w.m.sys.ledger.lists["user"].pop(("setting", dock))                                  # one that Kinobu never wrote is not its own for this
        w.m.sys.ledger.save()
        dconf.db[dock] = to_gvariant([four[1], "b.desktop"])
        self.run_as(UPDATE)
        self.assertEqual((from_gvariant(dconf.read(dock)), w.m.sys.ledger.find("setting", dock)), (["b.desktop"], None))

    def test_no_touchpad(self):
        """The gestures are put all the same, for one that is plugged in later, and it is said."""
        self.assertNotIn("No touchpad was found", self.run_as(INSTALL))
        self.w.ctx.hw = replace(self.w.ctx.hw, touchpad=False)
        self.w.home(".config/kinobu/ripple.json").unlink()
        self.w.m.sys.files.remove_user(self.w.ctx.paths.user_version)
        self.assertIn("No touchpad was found", self.run_as(INSTALL))
        self.assertEqual(json.loads(self.w.home(".config/kinobu/ripple.json").read_text()), {"gestures": own.GESTURES})
        self.assertNotIn("No touchpad was found", self.run_as(UPDATE))

    def with_the_other_one(self, on: bool = False, sure: bool = True, folder: bool = True, brought: bool = True) -> Path:
        """As 0.8.0 left it: Kinobu's own extension puts the wallpapers, and that of before is off, with its list. Its folder."""
        dconf, ledger = self.w.m.sys.dconf, self.w.m.sys.ledger
        place = desktop.extension_folder(self.w.ctx, ORIGINAL)
        shutil.rmtree(self.w.m.real(place), ignore_errors=True)
        open_list(self.w.ctx, writing=True)
        if folder:
            for path in desktop.extension_places(self.w.ctx, ORIGINAL):
                self.w.m.write(str(path / "metadata.json"), "{}")
        if brought:
            ledger.record("extension", ORIGINAL, user=True, program="extensions").sure = sure
        enabled = [one for one in from_gvariant(dconf.db[own.ENABLED]) if one != ORIGINAL]
        dconf.db[own.ENABLED] = to_gvariant([*enabled, ORIGINAL])
        dconf.write(EACH, "['file:///one.jpg', '']")
        ledger.find("setting", EACH).data["look"] = True
        dconf.write(own.ENABLED, to_gvariant(enabled))                       # 0.7.1 took out what was taken for the person's
        if on:
            dconf.db[own.ENABLED] = to_gvariant([*enabled, ORIGINAL])
        ledger.save()
        return self.w.m.real(place)

    def named(self) -> bool:
        """Whether the list of what Kinobu did says anything of it."""
        return ORIGINAL in self.w.m.real(self.w.ctx.paths.user_list).read_text() or EACH in self.w.m.real(self.w.ctx.paths.user_list).read_text()

    def test_the_old_extension_goes(self):
        """The one that put the wallpaper of each workspace before Kinobu's own: its folder, what GNOME kept of it, its setting and its lines, also
        in a list that was made again. A removal does not name it in GNOME's list after that."""
        db = self.w.m.sys.dconf.db
        for mode, sure in ((UPDATE, True), (INSTALL, False), (USER_UPDATE, True)):
            folder, enabled = self.with_the_other_one(sure=sure), db[own.ENABLED]
            self.assertTrue(self.named())
            self.assertIn("used before for the wallpapers is taken out", self.run_as(mode), mode)
            self.assertEqual((folder.exists(), db.get(EACH), db[own.ENABLED], self.named()), (False, None, enabled, False), mode)
            self.assertEqual([path for path in desktop.extension_places(self.w.ctx, ORIGINAL) if self.w.m.sys.files.exists(path)], [], mode)
            before = dict(db)
            self.assertNotIn("used before for the wallpapers", self.run_as(mode), mode)
            self.assertEqual(db, before, mode)

    def test_the_old_extension_stays(self):
        """With whoever has it on, and with whoever brought it themselves: nothing of it is touched, nor its setting."""
        db = self.w.m.sys.dconf.db
        for how in ({"on": True}, {"brought": False}):
            folder, enabled = self.with_the_other_one(**how), db[own.ENABLED]
            for mode in (UPDATE, INSTALL):
                self.assertNotIn("used before for the wallpapers", self.run_as(mode), how)
                self.assertEqual((folder.exists(), db[EACH], db[own.ENABLED]), (True, "['file:///one.jpg', '']", enabled), how)
        self.with_the_other_one(on=True)
        db[own.DISABLED] = to_gvariant([*from_gvariant(db[own.DISABLED]), ORIGINAL])         # off in GNOME's other list, which counts more
        self.run_as(UPDATE)
        self.assertEqual((ORIGINAL in db[own.ENABLED] + db[own.DISABLED], EACH in db, self.named()), (False, False, False))

    def test_the_old_extension_cut(self):
        """The power goes with its folder out and its lines still there, or the person had taken it out: what was left of it goes all the same."""
        db = self.w.m.sys.dconf.db
        for cut in (True, False):
            self.with_the_other_one()
            ledger = self.w.m.sys.ledger
            if cut:
                ledger.begin("one that dies")
            shutil.rmtree(self.w.m.real(desktop.extension_folder(self.w.ctx, ORIGINAL)))
            self.run_as(UPDATE)
            self.assertEqual((EACH in db, self.named()), (False, False), cut)

    def test_a_first_install_has_not_the_other_one(self):
        """It is not asked for, nor on, nor in the list; and there is nothing to be taken from it."""
        w = self.w
        self.assertEqual([url for url in w.m.sys.net.got if "workspace-wallpapers" in url], [])
        self.assertNotIn(ORIGINAL, from_gvariant(w.m.sys.dconf.db[own.ENABLED]))
        self.assertIsNone(w.m.sys.ledger.find("extension", ORIGINAL))
        self.assertFalse(w.m.sys.files.exists(w.ctx.paths.wallpapers))

    def test_after_a_cut(self):
        """A run that dies leaves in the list what it was about to put: that is not something that the person took out."""
        ledger = self.w.m.sys.ledger
        ledger.begin("one that dies")
        ledger.save()
        del self.w.m.sys.apt.pkgs["fzf"]
        self.run_as(UPDATE)
        self.assertIn("fzf", self.w.m.sys.apt.pkgs)


class TestContext(unittest.TestCase):
    """Claude Code's settings and the skills."""

    def test_hooks_keep_other_tools(self):
        """Kinobu's hooks are replaced, another tool's stay."""
        other = {"type": "command", "command": "other-tool"}
        data = {"hooks": {"Stop": [{"hooks": [other, {"type": "command", "command": "/x/kinobu-notify claude done"}]}]}}
        merged = context.with_hooks(data, {"Stop": {"hooks": [{"type": "command", "command": "kinobu-notify new"}]}})
        commands = [h["command"] for g in merged["hooks"]["Stop"] for h in g["hooks"]]
        self.assertEqual(commands, ["other-tool", "kinobu-notify new"])

    def test_hooks_of_the_person(self):
        """One of theirs that names Kinobu's, or that runs it after something of its own, is theirs."""
        for command in ("~/bin/log-my-hours && kinobu-notify claude done", "~/bin/guard.sh  # like kinobu-notify, but mine",
                        "/home/ana/kinobu-notify-guard check it", "kinobu-notify claude done; date >> ~/hours", ["kinobu-notify", "claude"]):
            self.assertFalse(context.is_ours({"type": "command", "command": command}), command)
        w = World(chosen=set())
        self.addCleanup(w.close)
        for group in context.hooks(w.ctx).values():
            self.assertTrue(context.is_ours(group["hooks"][0]), group)

    def test_chosen_style_and_comments(self):
        """A chosen output style is kept; a settings file with comments is left alone."""
        w = World(chosen=set())
        self.addCleanup(w.close)
        w.m.write("/home/tester/.claude/settings.json", '{"outputStyle": "Explanatory"}')
        run(w)
        self.assertEqual(w.settings()["outputStyle"], "Explanatory")
        self.assertFalse(w.settings()["verbose"])
        w2 = World(chosen=set())
        self.addCleanup(w2.close)
        w2.m.write("/home/tester/.claude/settings.json", '// mine\n{"a": 1}')
        run(w2)
        self.assertEqual(w2.m.real("/home/tester/.claude/settings.json").read_text(), '// mine\n{"a": 1}')

    def test_own_skill_folder_kept(self):
        """A folder of the user's own named like a skill is kept, with a warning."""
        w = World(chosen=set())
        self.addCleanup(w.close)
        w.m.write("/home/tester/.claude/skills/kinobu-system/SKILL.md", "mine")
        run(w)
        self.assertEqual(w.m.real("/home/tester/.claude/skills/kinobu-system/SKILL.md").read_text(), "mine")
        self.assertTrue(w.m.real("/home/tester/.claude/skills/kinobu-dev").is_symlink())


class TestMenus(unittest.TestCase):
    """What a computer begins with."""

    def test_ticked_by_default(self):
        """Only these; the rest is for who looks for it (the author, 2026-12-25: no Spotify, OBS, Audacity, HandBrake nor MKVToolNix)."""
        self.assertEqual({one.id for one in catalogue.software() if one.on}, {"chrome", "missioncenter", "vscode", "intellij", "pycharm", "claude"})
        self.assertEqual([one.source for one in catalogue.software() if one.id == "mkvtoolnix"], ["apt:mkvtoolnix-gui"])


class TestTemplates(unittest.TestCase):
    """Every template Kinobu renders is filled completely."""

    def test_no_marks_left(self):
        """Rendered with the values the blocks give, no @MARK@ is left."""
        w = World()
        self.addCleanup(w.close)
        run(w)
        root = w.m.root
        for path in list(root.rglob("*.md")) + list(root.rglob("*.desktop")) + list(root.rglob("*.service")) + \
                list(root.rglob("*.path")) + list((root / "home/tester").rglob(".bashrc")):
            if "versions" not in path.parts:          # the version's own templates are not rendered
                self.assertEqual(common.unfilled(path.read_text()), [], str(path))

    def test_app_grid_folders(self):
        """The three folders, for a new user of the computer too. An app stays in the folder where the person has it, and one that would have a
        single app is not made."""
        for mode in (INSTALL, USER):
            for theirs, settings in ((["x.desktop"], ["org.gnome.Settings.desktop", desktop.GROVE, "org.gnome.Extensions.desktop"]),
                                     (["org.gnome.Settings.desktop", "x.desktop"], [desktop.GROVE, "org.gnome.Extensions.desktop"]),
                                     (["org.gnome.Settings.desktop", "org.gnome.Extensions.desktop"], None)):
                with self.subTest(mode=mode, theirs=theirs):
                    w = World()
                    self.addCleanup(w.close)
                    db, w.ctx.mode = w.m.sys.dconf.db, mode
                    db[desktop.CHILDREN], db[desktop.FOLDERS + "/Old/apps"] = "['Old']", to_gvariant(theirs)
                    run(w, mode)
                    self.assertEqual(from_gvariant(db[desktop.FOLDERS + "/Old/apps"]), theirs)
                    self.assertEqual(from_gvariant(db[desktop.CHILDREN]), ["Old", "System", *(["Settings"] if settings else []), "Utilities"])
                    self.assertEqual(from_gvariant(db.get(desktop.FOLDERS + "/Settings/apps", "")), settings or [])
                    names = [step.id for step in desktop.steps(w.ctx) if hasattr(step, "id")]
                    self.assertEqual(("desktop.settings-folder" in names, blocks.ORDER.index("desktop") < blocks.ORDER.index("own")), (bool(settings), True))
                    self.assertTrue(w.home(".local/share/desktop-directories/Kinobu-Settings.directory").exists())

    def test_files_dir(self):
        """The templates exist where render reads them."""
        self.assertTrue((files_dir() / "apps" / "user-setup.desktop").is_file())


if __name__ == "__main__":
    unittest.main()
