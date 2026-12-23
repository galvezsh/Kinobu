"""Ollama for the whole computer: its package checked, all of it or none, and its service."""

import getpass
import hashlib
import io
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from kinobu import ollama
from kinobu.blocks import ai
from kinobu.engine.runner import Runner
from kinobu.engine.step import INSTALL, UPDATE
from kinobu.errors import E_CHECKSUM, E_COMMAND, E_DOWNLOAD, KinobuError
from kinobu.system.files import Files, sha256_of
from kinobu.system.proc import Proc
from kinobu.ui.term import Ui
from tests.unit.fake import HOME
from tests.unit.world import OLLAMA_API, World, ollama_release

CACHE = f"{HOME}/.cache/kinobu"


class TestOllama(unittest.TestCase):
    """What an install and an update do with it."""

    def setUp(self):
        """A computer with Ollama chosen, and what each command and download was."""
        self.w = World(chosen={"ollama"})
        self.addCleanup(self.w.close)
        self.m, self.net, self.files = self.w.m, self.w.m.sys.net, self.w.m.sys.files
        self.m.sys.ledger.open(self.w.ctx.paths, "0.6.5", writing=True)

    def run_ai(self, mode: str = INSTALL) -> list[str]:
        """The block of the AI tools alone, and its warnings."""
        self.w.ctx.mode = mode
        self.w.ctx.ui.report.warnings.clear()
        Runner(self.w.ctx, [ai.BLOCK]).run()
        return self.w.ctx.ui.report.warnings

    def there(self) -> tuple[str, str]:
        """The version of the program, and the one of its libraries."""
        return self.files.read_text(ollama.PROGRAM), self.files.read_text(f"{ollama.LIBRARY}/libggml.so")

    def left(self) -> list[str]:
        """What an install that ended leaves beside it, or in the person's folder."""
        return [n for n in self.files.listdir("/usr/local/lib") if n != "ollama"] + [n for n in self.files.listdir(CACHE) if "ollama" in n]

    def installed(self, version: str = "0.40.25") -> None:
        """An Ollama that is there already, by its own installer."""
        for path in (ollama.PROGRAM, f"{ollama.LIBRARY}/libggml.so"):
            self.m.write(path, version)
        self.m.write(ollama.UNIT, "[Service]\nEnvironment=OLLAMA_HOST=0.0.0.0\n")
        self.w.units[ollama.SERVICE] = "enabled"

    def update(self, warned: bool = False) -> list[str]:
        """An update, and what was downloaded of Ollama's."""
        self.net.got.clear()
        self.w.proc.calls.clear()
        self.assertEqual(bool(self.run_ai(UPDATE)), warned)
        return [url for url in self.net.got if "ollama" in url and url != OLLAMA_API]

    def test_with_nothing_in_it(self):
        """What was unpacked is not what was expected: it does not take the place of the one that works."""
        self.installed("0.30.0")
        with mock.patch.object(self.files, "unpack"):
            self.assertEqual(self.update(warned=True)[:1], [url for url in self.net.got if "ollama" in url and url != OLLAMA_API][:1])
        self.assertEqual(self.there(), ("0.30.0", "0.30.0"))

    def test_new(self):
        """Its program, its user in the groups of the card, its service on, and the person reads its models."""
        self.assertEqual(self.run_ai(), [])
        self.assertEqual((self.there(), self.left()), (("0.40.25", "0.40.25"), []))
        self.assertEqual(self.w.units[ollama.SERVICE], "enabled")
        self.assertNotIn("PATH=", self.files.read_text(ollama.UNIT))
        self.assertTrue({"ollama:render", "ollama:video", f"{getpass.getuser()}:ollama"} <= self.m.sys.members())
        self.assertEqual([url for url in self.net.got if "ollama.com" in url or "rocm" in url], [])
        self.assertIsNotNone(self.m.sys.ledger.find("tool", "ollama"))

    def test_cut_before_its_service(self):
        """The next run gives it one, and does not download it again."""
        self.installed()
        del self.w.units[ollama.SERVICE]
        self.assertEqual(self.run_ai(), [])
        self.assertEqual((self.w.units[ollama.SERVICE], self.w.proc.ran("tar", "-C")), ("enabled", []))

    def test_in_another_way(self):
        """The snap's, or one in the person's folder, is left as it is: installed, and not updated."""
        self.w.proc.commands.add("ollama")
        self.assertEqual(self.run_ai(), [])
        self.assertEqual(self.update(), [])
        self.assertFalse(self.files.exists(ollama.PROGRAM) or self.files.exists(ollama.UNIT))
        self.assertIn("It was put here in another way", self.m.sys.output())

    def test_the_same_or_newer(self):
        """Nothing is downloaded, and one of before its release is not taken back."""
        for version in ("0.40.25", "0.41.0", "0.41.0-rc1"):
            self.installed(version)
            self.assertEqual((self.update(), self.there()), ([], (version, version)))

    def test_update(self):
        """An older one, or one that does not start, is renewed whole and starts again; the person's service file stays."""
        for version in ("0.31.2", ""):
            self.installed(version)
            self.assertEqual(len(self.update()), 1)
            self.assertEqual((self.there(), self.left()), (("0.40.25", "0.40.25"), []))
            self.assertIn(["systemctl", "try-restart", ollama.SERVICE], self.w.proc.ran("systemctl"))
            self.assertIn("OLLAMA_HOST=0.0.0.0", self.files.read_text(ollama.UNIT))

    def test_with_an_amd_card(self):
        """Its libraries for it come too."""
        self.w.proc.on("lspci", "-d", "1002:", out="03:00.0 VGA compatible controller: Advanced Micro Devices, Inc. [AMD/ATI] Navi 48\n")
        self.installed("0.31.2")
        self.assertEqual([url.rpartition("/")[2] for url in self.update()], ["ollama-linux-amd64.tar.zst", "ollama-linux-amd64-rocm.tar.zst"])

    def test_what_fails_leaves_the_old_one(self):
        """GitHub down, no checksum, a download that is cut, another file, a full disk, a package with other files."""
        good, url = ollama_release("0.40.25"), ollama_release("0.40.25")["assets"][0]["browser_download_url"]
        bare = {**good, "assets": [{**good["assets"][0], "digest": None}]}
        for name, change in (("down", lambda: self.net.json.pop(OLLAMA_API)), ("no files", lambda: self.net.json.update({OLLAMA_API: {"tag_name": "v0.41.0"}})),
                             ("no sum", lambda: self.net.json.update({OLLAMA_API: bare})), ("cut", lambda: self.net.fail.add(url)),
                             ("another", lambda: self.net.bad.add(url)), ("changed later", lambda: self.net.data.update({url: b"x"})),
                             ("full disk", lambda: setattr(self.w, "ollama", None))):
            with self.subTest(name):
                self.net.json[OLLAMA_API] = good
                self.net.fail.clear()
                self.net.bad.clear()
                self.net.data.pop(url, None)
                self.w.ollama = "0.40.25"
                self.installed("0.31.2")
                change()
                self.update(warned=name != "down")
                self.assertEqual((self.there(), self.left()), (("0.31.2", "0.31.2"), []))
                self.assertEqual(self.w.proc.ran("systemctl", "try-restart"), [])

    def test_part_of_another_version(self):
        """What a cut one left of an older version goes, and what it left of this one is what the download goes on with."""
        self.m.write(f"{CACHE}/0.31.2-ollama-linux-amd64.tar.zst.part", "x")
        self.m.write(f"{CACHE}/graalvm.tar.gz.part", "x")
        self.net.fail.add(ollama_release("0.40.25")["assets"][0]["browser_download_url"])
        self.m.write(f"{CACHE}/0.40.25-ollama-linux-amd64.tar.zst.part", "x")
        self.assertEqual(len(self.run_ai()), 1)
        self.assertEqual(sorted(self.files.listdir(CACHE)), ["0.40.25-ollama-linux-amd64.tar.zst.part", "graalvm.tar.gz.part"])


class TestUnpack(unittest.TestCase):
    """An archive given to root, with Ubuntu's tar."""

    def setUp(self):
        """A folder, a real runner and an archive with a program that is its maker's."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.files = Files(Proc(Ui(out=io.StringIO(), tty=False)), self.folder)
        self.archive = self.folder / "x.tar.zst"
        raw = io.BytesIO()
        with tarfile.open(fileobj=raw, mode="w") as tar:
            for name, mode, data in (("bin/ollama", 0o4777, b"#!/bin/sh\n"), ("lib/ollama/big.so", 0o600, os.urandom(3 << 20))):
                info = tarfile.TarInfo(name)
                info.size, info.mode, info.uid, info.gid = len(data), mode, 1000, 1000
                tar.addfile(info, io.BytesIO(data))
        subprocess.run(["zstd", "-q", "-o", str(self.archive)], input=raw.getvalue(), check=True)
        self.sha = hashlib.sha256(self.archive.read_bytes()).hexdigest()

    def test_whole(self):
        """Its files, for everybody to read and nobody to write or to be somebody else with."""
        self.files.unpack("/x.tar.zst", self.sha, "/lib/x.new")
        there = self.folder / "lib/x.new"
        self.assertEqual((there / "lib/ollama/big.so").stat().st_size, 3 << 20)
        self.assertEqual([(there / name).stat().st_mode & 0o7777 for name in (".", "bin/ollama", "lib/ollama", "lib/ollama/big.so")], [0o755, 0o755, 0o755, 0o644])

    def test_another_one_meanwhile(self):
        """What counts is what was given, not what the file has before or after."""
        with self.assertRaises(KinobuError) as caught:
            self.files.unpack("/x.tar.zst", "0" * 64, "/lib/x.new")
        self.assertEqual(caught.exception.code, E_CHECKSUM)

    def test_cut_or_not_an_archive(self):
        """tar says it, and nothing is left waiting."""
        for data in (self.archive.read_bytes()[: 1 << 20], b"<html>", b""):
            self.archive.write_bytes(data)
            with self.assertRaises(KinobuError) as caught:
                self.files.unpack("/x.tar.zst", hashlib.sha256(data).hexdigest(), "/lib/x.new")
            self.assertEqual(caught.exception.code, E_COMMAND)

    def test_who_does_not_read_it_all(self):
        """A program that ends before its input does not hold who gives it; its sum is the one of what it was given."""
        proc = Proc(Ui(out=io.StringIO(), tty=False))
        with self.assertRaises(KinobuError):
            proc.pour(self.archive, ["false"])
        self.assertEqual(proc.pour(self.archive, [sys.executable, "-c", "import sys; sys.stdin.buffer.read()"]), sha256_of(self.archive))


class TestRelease(unittest.TestCase):
    """What GitHub says of a release, whatever its shape."""

    def test_errors(self):
        """Without it, or without a file or its sum, it is said."""
        w = World(chosen={"ollama"})
        self.addCleanup(w.close)
        with self.assertRaises(KinobuError) as caught:
            ollama.archives(w.ctx, None)
        self.assertEqual(caught.exception.code, E_DOWNLOAD)

    def test_the_version_it_says(self):
        """The program's, not the one of a service that is older."""
        w = World(chosen={"ollama"})
        self.addCleanup(w.close)
        for said, wanted in (("ollama version is 0.40.25\n", "0.40.25"), ("ollama version is 0.31.2\nWarning: client version is 0.40.25\n", "0.40.25"),
                             ("Warning: client version is 0.41.0-rc1\n", "0.41.0-rc1"), ("Segmentation fault\n", ""), ("", "")):
            with mock.patch.object(w.proc, "out", return_value=said):
                self.assertEqual(ollama.version(w.ctx), wanted)
