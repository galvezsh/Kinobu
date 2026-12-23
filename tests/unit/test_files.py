"""What is the person's is never lost: their files changed in place, whatever is in them."""

import json
import os
import tempfile
import unittest
from pathlib import Path

from kinobu.engine.step import REMOVE_USER
from kinobu.errors import E_FILE, KinobuError
from kinobu.undo import stays, undo
from tests.unit.fake import Machine

BEGIN, END = "# >>> kinobu >>>", "# <<< kinobu <<<"
BASHRC, SETTINGS = "/home/tester/.bashrc", "/home/tester/.claude/settings.json"


class TestTheirs(unittest.TestCase):
    """Kinobu's block in a file of the person's, and its keys in their JSON."""

    def setUp(self):
        """A fresh machine, whose changes are written down."""
        self.m = Machine(mode=REMOVE_USER)
        self.addCleanup(self.m.close)
        self.ctx, self.f = self.m.ctx, self.m.sys.files
        self.f.ledger.open(self.ctx.paths, "1.0", writing=True)

    def there(self, path: str, raw: bytes):
        """A file with these bytes; where it really is."""
        real = self.m.real(path)
        real.parent.mkdir(parents=True, exist_ok=True)
        real.write_bytes(raw)
        return real

    def out_again(self, kind: str, path: str) -> None:
        """What `kinobu remove` does with it."""
        item = self.f.ledger.find(kind, path)
        self.assertEqual(stays(self.ctx, item), "")
        undo(self.ctx, item)

    def test_every_byte_of_theirs_stays(self):
        """Text that is not UTF-8, a page break, Windows' line ends, no line end at the end: all as it was, with the block and
        when it goes."""
        for theirs in (b"alias a\xf1o='date'\n", b"one\n\x0ctwo\x0bthree\n", "a\u2028b\x85c\n".encode(), b"a\r\nb\r\n",
                       b"", b"\n\n\n", b"#!/bin/bash\n\xff\xfe\n"):
            with self.subTest(theirs):
                real = self.there(BASHRC, theirs)
                self.assertTrue(self.f.block(BASHRC, BEGIN, END, "ours"))
                self.assertEqual(real.read_bytes(), theirs + f"{BEGIN}\nours\n{END}\n".encode())
                self.assertFalse(self.f.block(BASHRC, BEGIN, END, "ours"))
                if theirs:
                    self.assertEqual(self.m.real(f"{BASHRC}.kinobu.bak").read_bytes(), theirs)
                self.out_again("block", BASHRC)
                self.assertEqual(real.read_bytes() if real.exists() else b"", theirs)
        self.there(BASHRC, b"last")
        self.f.block(BASHRC, BEGIN, END, "ours")
        self.assertEqual(self.m.real(BASHRC).read_bytes(), f"last\n{BEGIN}\nours\n{END}\n".encode())

    def test_a_mark_that_is_missing(self):
        """Without the mark of its end, what comes after Kinobu's block is still the person's."""
        real = self.there(BASHRC, f"before\n{BEGIN}\nours\nafter\nmore\n".encode())
        self.f.block(BASHRC, BEGIN, END, "ours")
        self.assertEqual(real.read_text(), f"before\n{BEGIN}\nours\n{END}\nafter\nmore\n")
        self.assertFalse(self.f.block(BASHRC, BEGIN, END, "ours"))
        # Of another version: not one line of it goes, because half a statement would stop the shell there
        real.write_text(f"{BEGIN}\nif true; then\n  a=1\nfi\nb=2\n")
        self.f.block(BASHRC, BEGIN, END, "if true; then\n  a=2\nfi")
        self.assertEqual(real.read_text(), f"{BEGIN}\nif true; then\n  a=2\nfi\n{END}\nif true; then\n  a=1\nfi\nb=2\n")
        # The same, twice in the file: the whole one is Kinobu's
        real.write_text(f"{BEGIN}\na\n{BEGIN}\nours\n{END}\nb\n")
        self.f.block(BASHRC, BEGIN, END, "ours")
        self.assertEqual(real.read_text(), f"{BEGIN}\nours\n{END}\na\nb\n")
        # When it goes, nobody knows where it ended: it stays, and the person is told
        real.write_text(f"before\n{BEGIN}\nours\nafter\n")
        self.assertIn("by hand", stays(self.ctx, self.f.ledger.find("block", BASHRC)))
        self.assertEqual(self.f.without_block(BASHRC, BEGIN, END), real.read_text())

    @unittest.skipIf(os.geteuid() == 0, "root reads everything")
    def test_a_file_that_cannot_be_read(self):
        """It is not an empty one: nothing is written over it."""
        self.f.block(BASHRC, BEGIN, END, "ours")
        self.f.edit_json(SETTINGS, lambda d: {**d, "ours": 1})
        for path in (BASHRC, SETTINGS):
            real = self.there(path, b"theirs")
            real.chmod(0)
            with self.assertRaises(KinobuError) as e:
                if path == BASHRC:
                    self.f.block(path, BEGIN, END, "new")
                else:
                    self.f.edit_json(path, lambda d: {**d, "ours": 2})
            self.assertEqual(e.exception.code, E_FILE)
            kind = "block" if path == BASHRC else "json"
            self.assertIn("cannot be read", stays(self.ctx, self.f.ledger.find(kind, path)))
            real.chmod(0o600)
            self.assertEqual(real.read_bytes(), b"theirs")

    def test_a_link_stays_a_link(self):
        """Who keeps their settings in a folder of their own, with links: what changes is the file, not the link."""
        for path, change in ((BASHRC, lambda: self.f.block(BASHRC, BEGIN, END, "ours")),
                             (SETTINGS, lambda: self.f.edit_json(SETTINGS, lambda d: {**d, "ours": 1}))):
            theirs = self.there("/home/tester/dotfiles/one", b"{}\n" if path == SETTINGS else b"mine\n")
            real = self.m.real(path)
            real.parent.mkdir(parents=True, exist_ok=True)
            real.symlink_to(theirs)
            change()
            self.assertTrue(real.is_symlink())
            self.assertIn("ours", theirs.read_text())
            self.out_again("block" if path == BASHRC else "json", path)
            self.assertTrue(real.is_symlink())
            self.assertNotIn("ours", theirs.read_text())
        # One that leads out of what this run may touch (here, out of the pretend computer) becomes a file, as before
        with tempfile.TemporaryDirectory() as outside:
            other = Path(outside) / "theirs"
            other.write_text("mine\n")
            real = self.m.real(BASHRC)
            real.unlink()
            real.symlink_to(other)
            self.f.block(BASHRC, BEGIN, END, "ours")
            self.assertFalse(real.is_symlink())
            self.assertEqual(other.read_text(), "mine\n")

    def test_the_order_of_a_json(self):
        """Their keys stay in their order and with their indentation; the new one goes at the end."""
        real = self.there(SETTINGS, b'{\n    "zebra": 1,\n    "apple": {\n        "y": 1,\n        "b": 2\n    }\n}\n')
        self.f.edit_json(SETTINGS, lambda d: {**d, "ours": True})
        self.assertEqual(real.read_text(), '{\n    "zebra": 1,\n    "apple": {\n        "y": 1,\n        "b": 2\n    },\n    "ours": true\n}\n')
        self.out_again("json", SETTINGS)
        self.assertEqual(list(json.loads(real.read_text())), ["zebra", "apple"])
        self.assertIn('\n    "zebra"', real.read_text())
        self.there(SETTINGS, b'{"name": "a\xf1o"}')
        self.f.edit_json(SETTINGS, lambda d: {**d, "ours": True})
        self.assertIn(b'"a\xf1o"', real.read_bytes())

    def test_who_may_read_it(self):
        """The copy that is kept of a file is as private as the file."""
        real = self.there(SETTINGS, b'{"env": {"KEY": "secret"}}\n')
        real.chmod(0o600)
        self.f.edit_json(SETTINGS, lambda d: {**d, "ours": True})
        for path in (SETTINGS, f"{SETTINGS}.kinobu.bak"):
            self.assertEqual(self.m.real(path).stat().st_mode & 0o777, 0o600, path)

    def test_a_folder_where_a_link_goes(self):
        """A folder of the person's with that name is not Kinobu's to take: it says so."""
        self.there("/home/tester/.claude/skills/kinobu-dev/SKILL.md", b"theirs")
        with self.assertRaises(KinobuError) as e:
            self.f.link_user("/usr/local/share/kinobu/skills/kinobu-dev", "/home/tester/.claude/skills/kinobu-dev")
        self.assertEqual(e.exception.code, E_FILE)
        self.assertTrue(self.m.real("/home/tester/.claude/skills/kinobu-dev/SKILL.md").is_file())


if __name__ == "__main__":
    unittest.main()
