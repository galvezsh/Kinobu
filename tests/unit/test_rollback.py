"""`kinobu rollback`: the older version sets the computer up its way and what only the newer one had added goes
(specs/rollback/)."""

import contextlib
import unittest
from unittest import mock

from kinobu import VERSION, cli, rollback
from kinobu.blocks import kinobu as kinobu_block
from kinobu.blocks import shell
from kinobu.blocks.apps import door_files
from kinobu.engine.runner import Runner
from kinobu.engine.step import INSTALL, RESTORE, UPDATE, USER, USER_UPDATE, Block
from kinobu.errors import KinobuError
from kinobu.selfupdate import as_tuple
from kinobu.system.ledger import BROUGHT
from tests.unit.fake import HOME
from tests.unit.test_remove import run, state_of
from tests.unit.world import World

NEW = "9.0.0"
CLOCK, NEW_KEY = "/org/gnome/desktop/interface/clock-format", "/org/gnome/desktop/interface/new-key"


class RollbackTest(unittest.TestCase):
    """A computer with this version, and then one that a newer Kinobu changed."""

    def setUp(self):
        """An install, and what 9.0.0 did after it."""
        self.w = World()
        self.addCleanup(self.w.close)
        self.sys, self.files, self.paths = self.w.ctx.sys, self.w.ctx.sys.files, self.w.ctx.paths
        run(self.w, INSTALL)
        self.before = state_of(self.w)
        self.ledger = self.sys.ledger
        self.ledger.version = NEW
        self.files.put("/usr/local/share/applications/new.desktop", "new")
        self.files.put_user(f"{HOME}/.config/new/file", "new")
        self.sys.dconf.write(NEW_KEY, "'x'")
        self.sys.unit("disable", "ModemManager.service")
        self.sys.apt.pkgs["new-program"] = "1"
        self.ledger.record("apt", "new-program", user=False)
        self.ledger.record("future", "something", user=True, unknown=1)
        self.ledger.save()
        self.files.put(self.paths.skipped, f"{NEW}\nunfinished\n")
        self.sys.net.got.clear()
        self.sys.proc.calls.clear()


class TestGoingBack(RollbackTest):
    """The older version's part."""

    def test_restore(self):
        """What only the newer one added goes, its program stays and is named, nothing is downloaded."""
        run(self.w, RESTORE)
        after = state_of(self.w)
        lists = {str(self.paths.system_list), str(self.paths.user_list), str(self.paths.skipped)}
        for what in ("files", "units", "settings"):
            mine, then = after[what], self.before[what]
            if what == "files":
                mine, then = ({p: t for p, t in s.items() if p not in lists and not p.endswith(".ini")} for s in (mine, then))
            self.assertEqual(mine, then, what)
        self.assertEqual(after["packages"] - self.before["packages"], {"new-program"})
        self.assertIn(f"Kinobu {NEW} also installed new-program: they stay", self.sys.output())
        self.assertEqual([i.name for i in self.ledger.items("future")], ["something"])
        self.assertEqual(self.sys.net.got, [])
        self.assertEqual(self.sys.proc.ran("apt-get"), [])
        self.assertEqual(self.files.read_text(self.paths.skipped), f"{NEW}\n")
        self.assertEqual(self.sys.ui.report.warnings, [])

    def test_what_the_person_changed_stays(self):
        """As in a removal."""
        self.sys.dconf.db[NEW_KEY] = "'mine'"
        run(self.w, RESTORE)
        self.assertEqual(self.sys.dconf.db[NEW_KEY], "'mine'")

    def test_another_user(self):
        """The others go back at their next login: only their part (AC8)."""
        self.files.system_writes = False
        self.w.ctx.mode = USER_UPDATE
        from kinobu import blocks
        from kinobu.adopt import open_list
        open_list(self.w.ctx, writing=True)
        Runner(self.w.ctx, blocks.for_mode(USER_UPDATE)).run()
        self.assertFalse(self.files.exists(f"{HOME}/.config/new"))
        self.assertTrue(self.files.exists("/usr/local/share/applications/new.desktop"))
        self.assertEqual([argv for argv, root in self.sys.proc.calls if root], [])

    def test_the_version_kept(self):
        """The one left goes at once, and is never the one before (AC12)."""
        self.files.remove(self.paths.versions)
        for name in (VERSION, NEW, "0.4.9"):
            self.w.m.write(f"{self.paths.versions}/{name}/kinobu", "")
        self.assertEqual(kinobu_block.others(self.w.ctx), [NEW])
        self.files.remove(self.paths.skipped)
        self.assertEqual(kinobu_block.others(self.w.ctx), [])

    def test_an_update_left_at_its_question(self):
        """Its version is there and was never the active one: it does not take the place of the one from before, nor go."""
        self.files.remove(self.paths.versions)
        self.files.remove(self.paths.skipped)
        for name in (VERSION, NEW, "0.4.9", "0.4.10", "0.5.0.new", "theirs"):
            self.w.m.write(f"{self.paths.versions}/{name}/kinobu", "")
        self.assertEqual(kinobu_block.others(self.w.ctx), ["0.4.9", "0.5.0.new"])          # the last one, of a run that was cut

    def test_welcome_again(self):
        """Installed again on purpose, it is forgotten (AC7)."""
        self.files.put(self.paths.skipped, f"{VERSION}\n")
        run(self.w, INSTALL)
        self.assertFalse(self.files.exists(self.paths.skipped))


class TestByNumber(unittest.TestCase):
    """Going back to a version that takes out all that has a number above its own, programs' things too (the ones before 0.6.5)."""

    def setUp(self):
        """This version over an older one, on a computer with no programs of the menu."""
        self.w = World()
        self.addCleanup(self.w.close)
        self.paths, self.ledger = self.w.ctx.paths, self.w.ctx.sys.ledger
        self.menu = set(self.w.ctx.chosen)

    def after(self, older: str, mode: str = INSTALL) -> set[tuple[str, str]]:
        """What the older one would take out after a run of this one."""
        self.w.m.write(f"{self.paths.versions}/{older}/kinobu", "")
        run(self.w, mode, self.menu)
        return {(i.kind, i.name) for part in ("system", "user") for i in self.ledger.lists[part].values()
                if i.kind not in BROUGHT and as_tuple(i.version) > as_tuple(older)}

    def test_what_a_program_lives_on(self):
        """Its source, its key, its door and its service stay with it."""
        run(self.w, INSTALL, set())
        for item in self.ledger.items():
            item.version = "0.6.4"
        self.ledger.save()
        gone = self.after("0.6.4")
        there = {i.name for i in self.ledger.items("file", "unit")}
        for name in (*map(str, door_files(self.w.ctx)), "system:ollama.service", "/etc/apt/sources.list.d/docker.sources"):
            self.assertIn(name, there)
        # Kinobu's own go, and an install brings them: Iris in the app grid, and the terminal's font in VS Code
        self.assertEqual({name for _, name in gone if "Iris" not in name}, {f"{HOME}/{shell.VSCODE_SETTINGS}"})
        self.assertEqual({i.version for i in self.ledger.items("apt") if i.program == "docker"}, {VERSION})      # its end names them

    def test_a_user_who_begins_with_this_one(self):
        """The whole of their part would go at their next login."""
        run(self.w, INSTALL)
        for path in (self.paths.user_version, self.paths.user_list):
            self.w.ctx.sys.files.remove_user(path)
        self.ledger.lists["user"].clear()
        self.assertEqual({one for one in self.after("0.6.4", USER) if self.ledger.lists["user"].get(one)}, set())
        self.assertGreater(len(self.ledger.lists["user"]), 10)

    def test_one_that_looks(self):
        """With 0.6.5 or later the numbers are the true ones: it looks at what it wants itself."""
        with mock.patch.object(rollback, "VERSION", NEW):
            self.assertEqual(rollback.by_number(self.w.ctx.sys, self.paths), "")
            for name, says in (("0.6.4", "0.6.4"), ("0.5.0", "0.6.4"), ("9.0.1", "0.6.4"), ("0.6.5", "")):
                self.w.m.write(f"{self.paths.versions}/{name}/kinobu", "")
                self.assertEqual(rollback.by_number(self.w.ctx.sys, self.paths), says)


class Handed(Exception):
    """The older version took over (exec never returns)."""


class TestSwitching(unittest.TestCase):
    """The newer version's part: which version, the screen, and the hand-over."""

    def setUp(self):
        """9.0.0 over this version, which came over an old one."""
        self.w = World()
        self.addCleanup(self.w.close)
        self.sys, self.files, self.paths = self.w.ctx.sys, self.w.ctx.sys.files, self.w.ctx.paths
        self.w.m.write(str(self.paths.system_version), f"{NEW}\n")
        for name in ("0.4.0", VERSION, NEW, "junk", f"{NEW}.old"):
            self.w.m.write(f"{self.paths.versions}/{name}/kinobu", "")
        self.files.link(f"versions/{NEW}", self.paths.current)
        self.runs_from(NEW)
        self.execv = mock.Mock(side_effect=Handed)
        for patch in (mock.patch.object(cli, "requirements", lambda *a, **k: []), mock.patch.object(cli, "only_one", lambda *a, **k: contextlib.nullcontext()),
                      mock.patch.object(cli, "has_tty", lambda: True), mock.patch.object(rollback.os, "execv", self.execv)):
            patch.start()
            self.addCleanup(patch.stop)

    def runs_from(self, version: str) -> None:
        """This code is now the installed version of that number."""
        for patch in (mock.patch.object(rollback, "VERSION", version),
                      mock.patch.object(rollback, "installed_prefix", lambda: self.paths.prefix)):
            patch.start()
            self.addCleanup(patch.stop)

    def command(self, enter: bool = True) -> int:
        """`kinobu rollback`."""
        real = rollback.switch
        with mock.patch.object(cli, "wait_enter", lambda ui, text: enter), \
                mock.patch.object(rollback, "switch", lambda *a: real(*a, execv=self.execv)):
            return cli.run_command("rollback", [], self.sys.ui, self.sys, self.paths)

    def test_target(self):
        """The newest one before the active one; this one when it is older than the active one."""
        self.assertEqual(rollback.target(self.sys, self.paths), VERSION)
        self.files.remove(self.paths.versions / VERSION)
        self.assertEqual(rollback.target(self.sys, self.paths), "0.4.0")
        self.files.remove(self.paths.versions / "0.4.0")
        self.assertEqual(rollback.target(self.sys, self.paths), "")
        self.runs_from(VERSION)
        self.assertEqual(rollback.target(self.sys, self.paths), VERSION)

    def test_a_failed_update(self):
        """The link is new and the version's file still old: there is a way back (AC11)."""
        self.files.put(self.paths.system_version, f"{VERSION}\n")
        self.assertEqual((rollback.active(self.sys, self.paths), rollback.target(self.sys, self.paths)), (NEW, VERSION))
        self.assertEqual(rollback.way_back(self.sys, self.paths), VERSION)
        self.files.remove(self.paths.versions / VERSION)
        self.assertEqual(rollback.way_back(self.sys, self.paths), "")

    def test_nowhere_to_go(self):
        """None, or one that cannot come back: it says so and changes nothing (AC6)."""
        self.files.remove(self.paths.versions / VERSION)
        for text in ("0.4.0 does not know how to come back", "There is no earlier Kinobu"):
            with self.assertRaises(KinobuError) as error:
                self.command()
            self.assertIn(text, error.exception.message)
            self.files.remove(self.paths.versions / "0.4.0")
        self.assertFalse(self.files.exists(self.paths.skipped))

    def test_q(self):
        """Nothing is written (AC1)."""
        before = state_of(self.w)
        self.assertEqual(self.command(enter=False), cli.EXIT_CANCELLED)
        self.assertEqual(state_of(self.w), before)
        self.assertIn(f"Going back from Kinobu {NEW} to {VERSION}", self.sys.output())

    def test_the_hand_over(self):
        """The older version's own launcher carries on."""
        with self.assertRaises(Handed):
            self.command()
        self.execv.assert_called_once_with("/bin/sh", ["sh", f"{self.paths.versions}/{VERSION}/kinobu", "update",
                                                       "--restore"])
        self.assertEqual(rollback.active(self.sys, self.paths), VERSION)

    def test_cut_after_each_write(self):
        """Cut after each write and run again by the version `current` names: the same end (AC9)."""
        for done in range(1, 4):
            with self.subTest(writes=done):
                self.setUp()
                count = iter(range(10))

                def limited(real, count=count, done=done):
                    """The power goes out after some writes."""
                    def call(*args, **more):
                        if next(count) >= done:
                            raise KeyboardInterrupt
                        return real(*args, **more)
                    return call

                with mock.patch.object(self.files, "put", limited(self.files.put)), \
                        mock.patch.object(self.files, "link", limited(self.files.link)), \
                        self.assertRaises((KeyboardInterrupt, Handed)):
                    self.command()
                self.runs_from(rollback.linked(self.sys, self.paths))
                self.assertEqual(rollback.pending(self.sys, self.paths), done == 3)
                if done == 3:
                    with mock.patch.object(cli, "restore", return_value=7):
                        self.assertEqual(self.command(), 7)
                else:
                    with self.assertRaises(Handed):
                        self.command()
                self.assertEqual(self.files.read_link(self.paths.current), f"versions/{VERSION}")
                self.assertEqual(self.files.read_text(self.paths.system_version), f"{VERSION}\n")
                self.assertEqual(self.files.read_text(self.paths.skipped), f"{NEW}\nunfinished\n")

    def test_a_failure_names_it(self):
        """A failed update says how to go back, only when there is where to (AC11)."""
        ctx = self.w.ctx
        ctx.mode = UPDATE
        self.files.put(self.paths.system_version, f"{VERSION}\n")

        def fail(ctx):
            """Something goes wrong."""
            raise KinobuError("E-TEST", "It broke")
            yield

        with mock.patch.object(Runner, "start_log"), mock.patch.object(cli, "backup_settings"):
            self.assertEqual(cli.apply(self.sys.ui, ctx, [Block("x", "X", "", fail)]), cli.EXIT_ERROR)
            self.assertIn(f"To go back to Kinobu {VERSION}: kinobu rollback", self.sys.output())
            self.sys.ui.out.truncate(0)
            self.files.remove(self.paths.versions / VERSION)
            cli.apply(self.sys.ui, ctx, [Block("x", "X", "", fail)])
            self.assertNotIn("kinobu rollback", self.sys.output())

    def test_restore_is_not_for_people(self):
        """`update --restore` only runs from the active installed version."""
        self.runs_from(VERSION)
        with self.assertRaises(KinobuError):
            cli.run_command("update", ["--restore"], self.sys.ui, self.sys, self.paths)


if __name__ == "__main__":
    unittest.main()
