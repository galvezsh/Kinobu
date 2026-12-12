"""`kinobu remove` on the simulated Ubuntu: the computer from before the install (specs/remove/)."""

import unittest
from unittest import mock

from kinobu import blocks
from kinobu.adopt import open_list
from kinobu.blocks import remove
from kinobu.engine.runner import Runner
from kinobu.engine.step import INSTALL, REMOVE, REMOVE_USER, Block
from kinobu.errors import KinobuError
from tests.unit.fake import HOME
from tests.unit.world import World

EVERYTHING = {"cli", "devbase", "gnomeapps", "geary", "helpers", "handy", "java", "uv", "extensions", "looks", "support"}
BY_DEFAULT = {"extensions", "looks", "support"}
UBUNTU = {"/usr/local", "/usr/local/bin", "/usr/local/lib", "/usr/local/share", "/etc/systemd", "/etc/systemd/user",
          "/etc/systemd/user/graphical-session.target.wants",
          *(f"{HOME}/{f}" for f in (".config", ".local/bin", ".local/state", ".local/state/kinobu"))}    # a real one has them
STATE = f"{HOME}/.local/state/kinobu/"


def state_of(world: World) -> dict:
    """The whole computer: its files, packages, snaps, units, groups and settings."""
    root = world.m.root
    return {
        "files": {"/" + str(p.relative_to(root)): str(p.readlink()).encode() if p.is_symlink() else p.read_bytes()
                  for p in root.rglob("*") if p.is_file() or p.is_symlink()},
        "folders": {"/" + str(p.relative_to(root)) for p in root.rglob("*") if p.is_dir() and not p.is_symlink()},
        "packages": set(world.m.sys.apt.pkgs), "snaps": set(world.snaps), "settings": dict(world.m.sys.dconf.db),
        "units": {u: s for u, s in world.units.items() if s != "disabled"}, "browser": world.browser, "npm": world.npm_prefix,
        "user units": {u for u, s in world.user_units.items() if s == "enabled"},
        "global units": {u for u, s in world.global_units.items() if s == "enabled"},
    }


def run(world: World, mode: str, chosen: set[str] | None = None) -> Runner:
    """A whole run of a mode, with its list open, the way cli.apply does it."""
    ctx = world.ctx
    ctx.mode = mode
    if chosen is not None:
        ctx.chosen = set(chosen)
    ctx.sys.files.system_writes = mode != REMOVE_USER
    open_list(ctx, writing=True)
    chain = blocks.for_mode(mode)
    ctx.blocks = tuple(b.name for b in chain)
    runner = Runner(ctx, chain)
    runner.run()
    return runner


class RemoveTest(unittest.TestCase):
    """A computer with Kinobu and, from before it, things of the person's own."""

    def setUp(self):
        """The computer before, and an install with the whole menu."""
        self.w = World()
        self.addCleanup(self.w.close)
        self.sys, self.files = self.w.ctx.sys, self.w.ctx.sys.files
        self.menu = set(self.w.ctx.chosen)
        self.before = state_of(self.w)
        run(self.w, INSTALL)
        self.report = self.sys.ui.report
        self.assertEqual(self.report.warnings, [])
        self.sys.net.got.clear()

    def same_as_before(self) -> None:
        """The computer is the one from before the install, with these exceptions."""
        after, before = state_of(self.w), self.before
        left = {p for p in after["files"] if p not in before["files"] and not p.startswith(STATE)}
        self.assertEqual(left, {
            "/var/lib/AccountsService/icons/tester",                       # the account picture is the person's now
            f"{HOME}/.local/share/com.pais.handy/settings_store.json",     # each program's own data stays
        } & left)
        self.assertEqual({p: after["files"].get(p) for p in before["files"]}, before["files"])
        empty = {f for f in after["folders"] - before["folders"] - UBUNTU if f.startswith((HOME, "/usr/local", "/etc"))}
        self.assertEqual({f for f in empty if not any(p.startswith(f + "/") for p in after["files"])}, set())
        self.assertEqual(before["packages"] - after["packages"], {"cloud-init"})     # Kinobu's cleaning: the end says how
        self.assertEqual(after["packages"] - before["packages"], set())
        for what in ("snaps", "settings", "units", "browser", "npm", "user units", "global units"):
            self.assertEqual(after[what], before[what], what)


class TestEverything(RemoveTest):
    """With every program ticked."""

    def test_the_computer_from_before(self):
        """Nothing is left, nothing is downloaded, nothing is said to stay (AC11, AC12)."""
        run(self.w, REMOVE, self.menu | EVERYTHING)
        self.same_as_before()
        self.assertEqual(self.sys.net.got, [])
        self.assertEqual((self.report.stays, self.report.settings_kept, self.report.warnings), ([], 0, []))
        self.assertIn("the start-up screen", self.report.reboots)
        self.assertTrue(any("install --no-install-recommends cloud-init" in s for s in self.report.next_steps))
        self.assertEqual([i for i in self.sys.ledger.items()], [])

    def test_cut_at_every_block(self):
        """Cut at each block in turn and run again: the same end (AC13)."""
        for index in range(len(remove.BLOCKS)):
            with self.subTest(block=index):
                self.setUp()

                def fail(ctx, whole=remove.BLOCKS[index]):
                    """The first step of the block's, then the power goes out."""
                    yield next(iter(whole.steps(ctx)))
                    raise KinobuError("E-TEST", "cut")

                cut = [*remove.BLOCKS]
                cut[index] = Block("cut", "", "", fail)
                with mock.patch.object(remove, "BLOCKS", tuple(cut)), self.assertRaises(KinobuError):
                    run(self.w, REMOVE, self.menu | EVERYTHING)
                run(self.w, REMOVE, self.menu | EVERYTHING)
                self.same_as_before()

    def test_install_again(self):
        """An install afterwards is like the first one, and the old copies of the settings keep apart (AC17)."""
        self.w.m.write(f"{STATE}dconf-1.ini", "old")
        run(self.w, REMOVE, self.menu | EVERYTHING)
        self.assertTrue(self.files.exists(f"{STATE}old-dconf-1.ini"))
        clock = "/org/gnome/desktop/interface/clock-format"
        self.sys.dconf.db[clock] = "'mine'"
        run(self.w, INSTALL, self.menu)
        self.assertEqual(self.report.warnings, [])
        run(self.w, REMOVE, self.menu | EVERYTHING)
        self.assertEqual(self.sys.dconf.db[clock], "'mine'")


class TestByDefault(RemoveTest):
    """With the answers that come by default: the programs stay."""

    def test_programs_stay(self):
        """The programs stay whole, with their sources, and what makes them work (AC9)."""
        run(self.w, REMOVE, BY_DEFAULT)
        for package in ("google-chrome-stable", "code", "handy"):
            self.assertIn(package, self.sys.apt.pkgs)
        self.assertNotIn("papirus-icon-theme", self.sys.apt.pkgs)
        for path in ("/etc/apt/sources.list.d/vscode.sources", "/etc/udev/rules.d/60-uinput-uaccess.rules"):
            self.assertTrue(self.files.exists(path), path)
        self.assertEqual(self.w.user_units["ydotool.service"], "enabled")
        self.assertIn("export JAVA_HOME=/opt/java/", self.files.read_text(f"{HOME}/.bashrc"))
        self.assertFalse(self.files.exists("/usr/local/share/kinobu") or self.files.exists("/usr/local/bin/kinobu"))
        self.assertEqual(self.report.stays, [])

    def test_what_the_person_changed(self):
        """A file and a setting changed after Kinobu stay, and the end says so (AC5, AC14)."""
        clock = "/org/gnome/desktop/interface/clock-format"
        self.sys.dconf.db[clock] = "'mine'"
        changed = next(i.name for i in self.sys.ledger.items("file") if not i.program and i.name.startswith(HOME))
        self.w.m.write(changed, "mine")
        run(self.w, REMOVE, BY_DEFAULT)
        self.assertEqual(self.sys.dconf.db[clock], "'mine'")
        self.assertEqual(self.files.read_text(changed), "mine")
        self.assertEqual(self.report.stays, [f"~{changed.removeprefix(HOME)}: you changed it"])
        self.sys.ui.summary(None, None, self.w.ctx.paths.home)
        self.assertIn("1 GNOME setting(s) that you changed yourself", self.sys.output())

    def test_own_pictures_stay(self):
        """The person's own themes and pictures stay when they are not ticked, and only them."""
        folder = f"{HOME}/.local/share/kinobu/wallpapers"
        for name in ("mine.jpg", "factory.jpg"):
            self.w.m.write(f"{folder}/{name}", "x")
        self.w.ctx.kept = (f"{folder}/mine.jpg",)
        run(self.w, REMOVE, BY_DEFAULT)
        self.assertEqual(self.files.listdir(f"{HOME}/.local/share/kinobu"), ["wallpapers"])
        self.assertEqual(self.files.listdir(folder), ["mine.jpg"])

    def test_a_needed_package_stays(self):
        """One that would take the desktop stays, and the end says which and why (AC10)."""
        self.sys.apt.pkgs["gdm3"] = "50"
        self.sys.apt.needs = {"papirus-icon-theme": {"gdm3"}}
        run(self.w, REMOVE, BY_DEFAULT)
        self.assertIn("papirus-icon-theme", self.sys.apt.pkgs)
        self.assertEqual(self.report.stays, ["papirus-icon-theme: gdm3 needs it"])

    def test_plan(self):
        """`plan` changes nothing and says what would stay."""
        self.sys.dconf.db["/org/gnome/desktop/interface/clock-format"] = "'mine'"
        ctx, before = self.w.ctx, state_of(self.w)
        ctx.mode, ctx.plan, ctx.chosen = REMOVE, True, set(BY_DEFAULT)
        runner = Runner(ctx, blocks.for_mode(REMOVE))
        runner.run()
        self.assertGreater(runner.planned, 10)
        self.assertEqual(state_of(self.w), before)
        self.assertEqual(self.report.settings_kept, 1)


class TestOneUser(RemoveTest):
    """`kinobu remove user`."""

    def test_only_the_home(self):
        """Nothing outside the home changes, no password is asked, and the mark is there (AC1, AC16)."""
        before = state_of(self.w)
        self.sys.proc.calls.clear()
        run(self.w, REMOVE_USER, BY_DEFAULT)
        after = state_of(self.w)
        self.assertEqual([argv for argv, root in self.sys.proc.calls if root], [])
        for what in ("packages", "snaps", "units", "global units"):
            self.assertEqual(after[what], before[what])
        self.assertEqual({p: t for p, t in after["files"].items() if not p.startswith(HOME)},
                         {p: t for p, t in before["files"].items() if not p.startswith(HOME)})
        self.assertEqual(self.files.listdir(f"{HOME}/.config/kinobu"), ["removed"])
        self.assertIn("export JAVA_HOME=", self.files.read_text(f"{HOME}/.bashrc"))
        self.assertEqual(self.report.stays, [])
        again = run(self.w, REMOVE_USER, BY_DEFAULT)
        self.assertEqual([i for i, always in again.applied if not always], [])
        self.assertEqual(self.files.listdir(f"{HOME}/.config/kinobu"), ["removed"])

    def test_install_brings_it_back(self):
        """A later run of Kinobu's deletes the mark."""
        run(self.w, REMOVE_USER, BY_DEFAULT)
        run(self.w, INSTALL, self.menu)
        self.assertFalse(self.files.exists(f"{HOME}/.config/kinobu/removed"))


if __name__ == "__main__":
    unittest.main()
