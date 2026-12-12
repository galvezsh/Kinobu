"""`kinobu rollback`: the older version sets the computer up its way and what only the newer one had added goes
(specs/rollback/)."""

import unittest

from kinobu import VERSION
from kinobu.blocks import kinobu as kinobu_block
from kinobu.engine.step import INSTALL, RESTORE, USER_UPDATE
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
                mine, then = ({p: t for p, t in s.items() if p not in lists} for s in (mine, then))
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
        from kinobu.engine.runner import Runner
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
        self.assertEqual(kinobu_block.others(self.w.ctx), ["0.4.9"])

    def test_welcome_again(self):
        """Installed again on purpose, it is forgotten (AC7)."""
        self.files.put(self.paths.skipped, f"{VERSION}\n")
        run(self.w, INSTALL)
        self.assertFalse(self.files.exists(self.paths.skipped))


if __name__ == "__main__":
    unittest.main()
