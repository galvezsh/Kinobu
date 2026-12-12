"""The list of what Kinobu installed (specs/installed/)."""

import json
import unittest

from kinobu.system.ledger import Ledger, merge
from tests.unit.fake import Machine

KEY = "/org/gnome/mutter/dynamic-workspaces"


class TestLists(unittest.TestCase):
    """Writing things down and reading them again."""

    def setUp(self):
        """A machine and its open list."""
        self.m = Machine()
        self.addCleanup(self.m.close)
        self.ledger = self.opened()

    def opened(self, writing: bool = True) -> Ledger:
        """The lists read again from the disk."""
        ledger = Ledger(self.m.sys.files)
        self.missing = ledger.open(self.m.paths, "0.5.0", writing)
        return ledger

    def test_closed_until_open(self):
        """A closed list writes nothing down."""
        ledger = Ledger(self.m.sys.files)
        self.assertIsNone(ledger.record("apt", "code", user=False))
        ledger.save()
        self.assertEqual(ledger.items(), [])
        self.assertFalse(self.m.sys.files.exists(self.m.paths.system_list))

    def test_first_values_are_kept(self):
        """Recorded twice: what was before, the version and the program stay; the new value is the last one."""
        self.ledger.program = "geary"
        self.ledger.record("setting", KEY, user=True, was="true", now="false")
        self.ledger.save()
        ledger = self.opened()
        ledger.version = "0.6.0"
        item = ledger.record("setting", KEY, user=True, was="false", now="true")
        self.assertEqual((item.data["was"], item.data["now"], item.version, item.program), ("true", "true", "0.5.0", "geary"))
        self.assertEqual(len(ledger.items("setting")), 1)

    def test_one_list_for_the_computer_and_one_for_the_user(self):
        """Each thing in its file: the computer's readable by everyone, the user's only theirs."""
        self.ledger.record("apt", "code", user=False)
        self.ledger.record("setting", KEY, user=True, was=None, now="false")
        self.ledger.save()
        for path, name, mode in ((self.m.paths.system_list, "code", 0o644), (self.m.paths.user_list, KEY, 0o600)):
            real = self.m.real(path)
            self.assertEqual([i["name"] for i in json.loads(real.read_text())["items"]], [name])
            self.assertEqual(real.stat().st_mode & 0o777, mode)

    def test_a_user_run_leaves_the_computers_list(self):
        """Without system writes only the user's list is written."""
        self.m.sys.files.system_writes = False
        self.ledger.record("apt", "code", user=False)
        self.ledger.record("setting", KEY, user=True, was=None, now="false")
        self.ledger.save()
        self.assertFalse(self.m.sys.files.exists(self.m.paths.system_list))
        self.assertTrue(self.m.sys.files.exists(self.m.paths.user_list))

    def test_plan_writes_nothing(self):
        """Opened only to look, nothing is saved."""
        ledger = self.opened(writing=False)
        ledger.record("apt", "code", user=False)
        ledger.save()
        self.assertFalse(self.m.sys.files.exists(self.m.paths.system_list))

    def test_unreadable_lists(self):
        """A list that is not one is missing, and it is kept next to the new one."""
        path = str(self.m.paths.system_list)
        for text in ("[]", "not json", '{"format": 99, "items": []}', '{"format": 1, "items": [{"kind": 3}]}'):
            with self.subTest(text=text):
                self.m.write(path, text)
                ledger = self.opened()
                self.assertIn("system", self.missing)
                ledger.record("apt", "code", user=False)
                ledger.save()
                self.assertEqual(self.m.real(path + ".broken").read_text(), text)
                self.opened()
                self.assertNotIn("system", self.missing)

    def test_unknown_kinds_are_kept(self):
        """What a newer Kinobu wrote is read and written back as it is."""
        raw = {"kind": "moon", "name": "x", "version": "0.9.0", "date": "", "sure": True, "program": "", "phase": [1]}
        self.m.write(str(self.m.paths.system_list), json.dumps({"format": 1, "items": [raw]}))
        ledger = self.opened()
        ledger.record("apt", "code", user=False)
        ledger.save()
        self.assertEqual(json.loads(self.m.real(self.m.paths.system_list).read_text())["items"][0], raw)

    def test_prune_and_forget(self):
        """What is gone leaves the list; a forgotten list is deleted and written no more."""
        self.ledger.record("apt", "code", user=False)
        self.ledger.record("apt", "vlc", user=False)
        self.ledger.prune(lambda item: item.name == "vlc")
        self.ledger.save()
        self.assertEqual([i.name for i in self.opened().items()], ["code"])
        self.ledger.forget("system")
        self.ledger.record("apt", "gimp", user=False)
        self.ledger.save()
        self.assertFalse(self.m.sys.files.exists(self.m.paths.system_list))

    def test_own_folders(self):
        """Kinobu's own folders and its backups go whole: nothing inside is written down."""
        for path, own in (("/usr/local/share/kinobu/skills/x", True), ("/usr/local/lib/kinobu", True),
                          ("/home/tester/.config/kinobu/look.toml", True), ("/home/tester/.bashrc.kinobu.bak", True),
                          ("/usr/local/share/kinobu-other", False), ("/home/tester/.bashrc", False)):
            self.assertEqual(self.ledger.keeps(path), not own, path)


class TestMerge(unittest.TestCase):
    """Lists Kinobu shares with the user."""

    def test_only_kinobus_changes(self):
        """The user adds and removes items between two runs: only Kinobu's are noted."""
        entry: dict = {}
        merge(entry, ["theirs", "ding"], ["theirs", "dock", "blur"])
        self.assertEqual(entry, {"added": ["dock", "blur"], "taken": ["ding"]})
        # They took "blur" out, put "ding" back and added "new": Kinobu does its part again
        merge(entry, ["theirs", "dock", "ding", "new"], ["theirs", "dock", "new", "blur"])
        self.assertEqual(entry, {"added": ["dock", "blur"], "taken": ["ding"]})

    def test_kinobu_takes_its_own_out(self):
        """An item Kinobu added and later drops is not noted as taken from the user, and the other way round."""
        entry: dict = {}
        merge(entry, [], ["old"])
        merge(entry, ["old", "x"], ["x", "new"])
        self.assertEqual(entry, {"added": ["new"], "taken": []})
        entry = {}
        merge(entry, ["a"], [])
        merge(entry, [], ["a"])
        self.assertEqual(entry, {"added": [], "taken": []})

    def test_json_items(self):
        """Items may be JSON objects (the agents' hooks)."""
        entry: dict = {}
        merge(entry, [{"a": 1}], [{"a": 1}, {"b": [2]}])
        self.assertEqual(entry, {"added": [{"b": [2]}], "taken": []})


if __name__ == "__main__":
    unittest.main()
