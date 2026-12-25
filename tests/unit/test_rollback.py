"""`kinobu rollback`: the older version sets the computer up its way and what only the newer one had added goes
(specs/rollback/)."""

import contextlib
import json
import unittest
from unittest import mock

from kinobu import VERSION, cli, rollback
from kinobu.blocks import desktop, own
from kinobu.blocks import kinobu as kinobu_block
from kinobu.engine.runner import Runner
from kinobu.engine.step import INSTALL, RESTORE, UPDATE, USER_UPDATE, Block
from kinobu.errors import KinobuError
from kinobu.look.wallpapers import EACH, ORIGINAL
from kinobu.system.ledger import KINDS, SYSTEM, USER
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
        self.files.put("/usr/local/share/applications/os.kinobu.New.desktop", "new")          # an app of Kinobu's that this version has not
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

    def as_before(self) -> set[str]:
        """The files, the services and the settings are what they were with this version; the packages that there are besides."""
        after = state_of(self.w)
        lists = {str(self.paths.system_list), str(self.paths.user_list), str(self.paths.skipped)}
        for what in ("files", "units", "settings"):
            mine, then = after[what], self.before[what]
            if what == "files":
                mine, then = ({p: t for p, t in s.items() if p not in lists and not p.endswith(".ini")} for s in (mine, then))
            self.assertEqual(mine, then, what)
        return after["packages"] - self.before["packages"]

    def test_restore(self):
        """What only the newer one added goes, its program stays and is named, nothing is downloaded."""
        run(self.w, RESTORE)
        self.assertEqual(self.as_before(), {"new-program"})
        self.assertIn(f"Kinobu {NEW} also installed new-program: they stay", self.sys.output())
        self.assertEqual([i.name for i in self.ledger.items("future")], ["something"])
        self.assertEqual(self.sys.net.got, [])
        self.assertEqual(self.sys.proc.ran("apt-get"), [])
        self.assertEqual(self.files.read_text(self.paths.skipped), f"{NEW}\n")
        self.assertEqual(self.sys.ui.report.warnings, [])

    def test_what_the_newer_one_wrote_down_first(self):
        """A program added with it keeps what it lives on, and a user who began with it their part: this one wants them too. (Not a
        group that it put somebody in: the next update does it again.)"""
        for item in self.ledger.items(*KINDS[SYSTEM] - {"group"}, *KINDS[USER]):
            item.version = NEW
        self.ledger.save()
        run(self.w, RESTORE)
        self.as_before()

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

    def test_grove(self):
        """A Kinobu before 0.8.0 would leave its launcher and its icon, which open nothing there: they go before. Not for one that has it; and
        what cannot be taken out stops nobody."""
        for name in (self.paths.applications / desktop.GROVE, self.paths.icons / "hicolor/scalable/apps/os.kinobu.Grove.svg"):
            self.files.put(name, "x")
        grove = own.launchers(self.w.ctx, (desktop.GROVE,))
        self.assertEqual(len(grove), 2)
        for to, stay in (("8.0.0", grove), ("0.7.1", [])):
            with self.assertRaises(Handed):
                rollback.switch(self.sys, self.paths, NEW, to, execv=self.execv)
            self.assertEqual(own.launchers(self.w.ctx, (desktop.GROVE,)), stay)
        self.files.put(self.paths.applications / desktop.GROVE, "x")
        with mock.patch.object(self.files, "remove", side_effect=OSError(5, "no")), self.assertRaises(Handed):
            rollback.switch(self.sys, self.paths, NEW, "0.7.1", execv=self.execv)

    def test_the_wallpapers(self):
        """To one that has another extension for them: its list and its place go back to it, and the file goes last (AC7 of
        specs/wallpapers). To one that has Kinobu's own, nothing of it is touched."""
        db, file, scheme = self.sys.dconf.db, self.paths.wallpapers, "/org/gnome/desktop/interface/color-scheme"
        pair = ["file:///day.jpg", "file:///night.jpg"]

        def back(said, to="0.7.0", **settings):
            """What there is after it: the list of the other one, whether it is on, and whether the file is there."""
            db.clear()
            db.update({own.ENABLED: "['a@b']", own.DISABLED: f"['c@d', '{ORIGINAL}']", EACH: "['file:///old.jpg']", **settings})
            self.w.m.write(str(file), said)
            with self.assertRaises(Handed):
                rollback.switch(self.sys, self.paths, VERSION, to, execv=self.execv)
            return db.get(EACH), ORIGINAL in db[own.ENABLED] and ORIGINAL not in db[own.DISABLED], self.files.exists(file)
        whole = json.dumps({"each": [pair, "file:///two's.jpg", ""]})
        self.assertEqual(back(whole), ("""['file:///day.jpg', "file:///two's.jpg", '']""", True, False))
        self.assertEqual(back(whole, **{scheme: "'prefer-dark'"}), ("""['file:///night.jpg', "file:///two's.jpg", '']""", True, False))
        self.assertEqual(db[own.ENABLED], f"['a@b', '{ORIGINAL}']")
        self.assertEqual(back('{"each": ["file:///new.jpg"], "off": true}'), ("['file:///old.jpg']", False, False))
        self.assertEqual(back("{"), ("['file:///old.jpg']", True, False))
        self.assertEqual(back(whole, "0.7.1"), ("['file:///old.jpg']", False, True))
        self.files.remove_user(file)
        with self.assertRaises(Handed):                          # nobody had it: nothing is done
            rollback.switch(self.sys, self.paths, VERSION, "0.7.0", execv=self.execv)
        self.assertEqual((db[EACH], self.sys.ui.report.warnings), ("['file:///old.jpg']", []))

    def test_the_wallpapers_are_written_down(self):
        """The list of what Kinobu did says that it turned the other one on, as 0.7.0 had it: a removal takes it out. A list that cannot be
        read is left for that version, which makes it again."""
        db, ledger = self.sys.dconf.db, self.sys.ledger
        for broken in (False, True):
            ledger.open(self.paths, VERSION, writing=True)
            db[own.ENABLED] = "['a@b']"
            self.sys.dconf.write(own.ENABLED, "['a@b', 'shell@kinobu.os']")
            ledger.save()
            if broken:
                self.w.m.write(str(self.paths.user_list), "{")
            self.w.m.write(str(self.paths.wallpapers), '{"each": ["file:///new.jpg"]}')
            with self.assertRaises(Handed):
                rollback.switch(self.sys, self.paths, VERSION, "0.7.0", execv=self.execv)
            self.assertEqual(db[own.ENABLED], f"['a@b', 'shell@kinobu.os', '{ORIGINAL}']")
            if broken:
                self.assertEqual(self.files.read_text(self.paths.user_list), "{")
                continue
            ledger.open(self.paths, "0.7.0", writing=False)
            item = ledger.find("setting", own.ENABLED)
            self.assertEqual((item.data["added"], item.data["taken"], item.version), (["shell@kinobu.os", ORIGINAL], [], VERSION))

    def test_the_wallpapers_cannot_go_back(self):
        """It is said, the pictures are still in their file, and the way back goes on."""
        self.w.m.write(str(self.paths.wallpapers), '{"each": ["file:///new.jpg"]}')
        with mock.patch.object(self.sys.dconf, "write", side_effect=KinobuError("E-TEST", "no")), self.assertRaises(Handed):
            rollback.switch(self.sys, self.paths, VERSION, "0.7.0", execv=self.execv)
        self.assertIn("choose them again in Seasons", self.sys.output())
        self.assertTrue(self.files.exists(self.paths.wallpapers))
        self.assertEqual(rollback.linked(self.sys, self.paths), "0.7.0")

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
