"""kinobu update and GitHub releases: what is checked before a new version runs, and the release tool."""

import functools
import hashlib
import importlib.util
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from kinobu import REPOSITORY, selfupdate
from kinobu.engine.runner import Lock
from kinobu.errors import E_CHECKSUM, E_LOCK, E_SIGNATURE, E_UPDATE, KinobuError
from kinobu.paths import ROOT
from tests.unit.fake import Machine
from tests.unit.world import tar_bytes

NEW = "9.9.0"
BASE = "https://github.com/galvezsh/Kinobu/releases/download/v9.9.0/"
API = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"


def release_tar(version: str = NEW) -> bytes:
    """A release archive holding that version."""
    top = f"kinobu-{NEW}"
    return tar_bytes({f"{top}/kinobu": b"#!/bin/sh\n", f"{top}/src/kinobu/__init__.py": f'VERSION = "{version}"\n'.encode(),
                      f"{top}/files/x.txt": b"x"})


class TestSelfUpdate(unittest.TestCase):
    """A newer release is checked, unpacked and handed the run; anything wrong stops it."""

    def setUp(self):
        """An installed Kinobu on a fake machine, a release on a fake GitHub."""
        self.m = Machine()
        self.addCleanup(self.m.close)
        for target, value in (("is_checkout", False), ("installed_prefix", self.m.paths.prefix)):
            patcher = mock.patch.object(selfupdate, target, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.data = release_tar()
        sha = hashlib.sha256(self.data).hexdigest()
        net = self.m.sys.net
        self.release = {"tag_name": f"v{NEW}", "prerelease": False, "assets": [
            {"name": f"kinobu-{NEW}.tar.gz", "browser_download_url": BASE + f"kinobu-{NEW}.tar.gz",
             "digest": f"sha256:{sha}"},
            {"name": "SHA256SUMS", "browser_download_url": BASE + "SHA256SUMS"}]}
        net.json[API] = self.release
        net.text[BASE + "SHA256SUMS"] = f"{sha}  kinobu-{NEW}.tar.gz\n"
        net.data[BASE + f"kinobu-{NEW}.tar.gz"] = self.data
        self.execs = []
        self.lock = Lock(self.m.root / "run.lock")
        patcher = mock.patch("kinobu.engine.runner.Lock", lambda _path: Lock(self.m.root / "run.lock"))
        patcher.start()
        self.addCleanup(patcher.stop)

    def switch(self, ask=None):
        """Run maybe_switch, recording the exec instead of doing it."""
        selfupdate.maybe_switch(self.m.ctx.ui, self.m.sys, self.m.paths, execv=lambda *a: self.execs.append(a), ask=ask)

    def installed(self) -> Path:
        """Where the new version would be."""
        return self.m.real(self.m.paths.versions / NEW)

    def test_newer_release_runs(self):
        """Checked, unpacked into versions/X.Y.Z, then its update carries on (--continued)."""
        self.switch()
        self.assertTrue((self.installed() / "src/kinobu/__init__.py").is_file())
        self.assertEqual(self.execs[0][1][-2:], ["update", "--continued"])
        self.assertTrue(self.execs[0][1][1].endswith(f"versions/{NEW}/kinobu"))

    def test_one_that_is_there_already(self):
        """Another window may be running from it, waiting for an answer: the same one is not put there again; one left halfway is."""
        self.switch()
        there = self.installed().stat().st_ino
        self.switch()
        self.assertEqual(self.installed().stat().st_ino, there)
        (self.installed() / "kinobu").unlink()
        self.switch()
        self.assertTrue((self.installed() / "kinobu").is_file())
        self.assertEqual(len(self.execs), 3)

    def test_what_changes_on_the_way(self):
        """Between the check and root's copy the person types their password, and any program of theirs can write in the folder it
        comes from: a file that is other, one more (Python takes a compiled one without a look at its source) or one less stops it,
        and what was copied goes. The archive is read once: changed after the check, it is not unpacked."""
        def write(name: str, text: bytes = b"other") -> None:
            """Something of theirs, in the unpacked release."""
            path = next(self.m.sys.files.temp_dir().glob("release/*")) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.unlink(missing_ok=True) if text is None else path.write_bytes(text)

        for name, text in (("src/kinobu/__init__.py", b"other"), ("src/kinobu/__pycache__/cli.cpython-314.pyc", b"x"), ("files/x.txt", None)):
            with mock.patch.object(self.m.sys.proc, "sudo_start", lambda name=name, text=text: write(name, text)):
                self.assert_stopped(E_CHECKSUM)
        real = self.m.sys.net.download
        with mock.patch.object(self.m.sys.net, "download", lambda url, dest, **kw: [real(url, dest, **kw), dest.write_bytes(release_tar("9.9.8"))]):
            self.assert_stopped(E_CHECKSUM)
        self.switch()
        self.assertEqual(len(self.execs), 1)

    def test_two_at_once(self):
        """While another run has the computer, nothing of it changes."""
        self.lock.acquire()
        self.addCleanup(self.lock.release)
        with self.assertRaises(KinobuError) as e:
            self.switch()
        self.assertEqual(e.exception.code, E_LOCK)
        self.assertFalse(self.installed().exists())

    def test_the_one_the_person_went_back_from(self):
        """It comes only with a yes; a newer one than that comes without a question (specs/rollback/ AC7)."""
        self.m.write(str(self.m.paths.skipped), f"{NEW}\n")
        questions = []
        for ask in (None, questions.append):
            self.switch(ask)
            self.assertEqual(self.execs, [])
        self.assertIn(f"You went back from Kinobu {NEW}", questions[0])
        self.assertIn("Staying with Kinobu", self.m.sys.output())
        self.switch(lambda text: True)
        self.assertEqual(len(self.execs), 1)
        self.m.write(str(self.m.paths.skipped), "0.5.5\n")
        self.switch()
        self.assertEqual(len(self.execs), 2)

    def test_same_or_older_does_nothing(self):
        """No newer release: nothing downloaded, nothing run."""
        self.release["tag_name"] = "v0.0.1"
        self.switch()
        self.assertEqual(self.execs, [])
        self.assertFalse(self.installed().exists())

    def test_prerelease_ignored(self):
        """A pre-release is never installed by update."""
        self.release["prerelease"] = True
        self.switch()
        self.assertEqual(self.execs, [])

    def test_versions(self):
        """They compare as numbers; what is not one is before them all."""
        order = ("nonsense", "0.3.10", "0.4.0", "0.9.9", "0.10.0")
        self.assertEqual(sorted(reversed(order), key=selfupdate.as_tuple), list(order))
        self.assertEqual([selfupdate.as_tuple(one) for one in ("0.6", "0.6.5.new", "1.0.0-rc1", "")], [()] * 4)

    def test_no_release_yet(self):
        """GitHub says that there is none: this one is the latest, and nothing is wrong."""
        self.m.sys.net.gone.add(API)
        del self.m.sys.net.json[API]
        self.switch()
        self.assertEqual((self.execs, self.m.sys.ui.report.warnings), ([], []))
        self.assertIn("is the latest", self.m.sys.output())

    def test_offline_goes_on(self):
        """GitHub cannot be asked: a warning, the installed version is applied again."""
        del self.m.sys.net.json[API]
        self.switch()
        self.assertEqual(self.execs, [])
        self.assertEqual(len(self.m.sys.ui.report.warnings), 1)

    def assert_stopped(self, code: str):
        """The update stops with that error and nothing is installed."""
        with self.assertRaises(KinobuError) as e:
            self.switch()
        self.assertEqual(e.exception.code, code)
        self.assertFalse(self.installed().exists())
        self.assertEqual(self.execs, [])

    def test_digest_mismatch(self):
        """GitHub's digest and SHA256SUMS disagree: stopped."""
        self.release["assets"][0]["digest"] = "sha256:" + "0" * 64
        self.assert_stopped(E_CHECKSUM)

    def test_not_in_sums(self):
        """The archive is not listed in SHA256SUMS: stopped."""
        self.m.sys.net.text[BASE + "SHA256SUMS"] = "0" * 64 + "  other.tar.gz\n"
        self.assert_stopped(E_CHECKSUM)

    def test_wrong_version_inside(self):
        """An archive that holds another version: stopped."""
        data = release_tar("1.0.0")
        sha = hashlib.sha256(data).hexdigest()
        self.m.sys.net.data[BASE + f"kinobu-{NEW}.tar.gz"] = data
        self.m.sys.net.text[BASE + "SHA256SUMS"] = f"{sha}  kinobu-{NEW}.tar.gz\n"
        self.release["assets"][0]["digest"] = f"sha256:{sha}"
        self.assert_stopped(E_UPDATE)

    def test_signature_required_with_key(self):
        """A running version that ships the release key refuses an unsigned or badly signed release."""
        files = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, files)
        (files / selfupdate.RELEASE_KEY).write_text("key")
        with mock.patch.object(selfupdate, "files_dir", return_value=files):
            self.assert_stopped(E_SIGNATURE)                    # no SHA256SUMS.asc at all
            self.release["assets"].append({"name": "SHA256SUMS.asc", "browser_download_url": BASE + "SHA256SUMS.asc"})
            self.m.sys.net.text[BASE + "SHA256SUMS.asc"] = "signature"
            self.m.sys.proc.on("gpgv", code=1)
            self.assert_stopped(E_SIGNATURE)                    # a signature that does not verify
            self.m.sys.proc.rules.clear()
            self.switch()                                       # a good one
            self.assertEqual(len(self.execs), 1)
            made = next(argv for argv, _ in self.m.sys.proc.calls if "--dearmor" in argv)
            self.assertIn("--homedir", made)                    # the person's gpg.conf may have a line that gpg does not know

    def test_checkout_never_replaced(self):
        """A git checkout (developer mode) is never swapped for a release."""
        with mock.patch.object(selfupdate, "is_checkout", return_value=True):
            self.switch()
        self.assertEqual(self.m.sys.net.got, [])


class TestReleaseTool(unittest.TestCase):
    """tools/release.py."""

    def setUp(self):
        """Load the tool."""
        spec = importlib.util.spec_from_file_location("release", ROOT / "tools" / "release.py")
        self.tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.tool)

    def test_reproducible_and_tracked_only(self):
        """The same files give the same bytes; only tracked, shipped files, nothing local."""
        files = self.tool.tracked()
        self.assertIn("src/kinobu/__init__.py", files)
        self.assertIn("kinobu", files)
        self.assertFalse(any(f.startswith(("tests/", "specs/", "lib/")) or f == "CONTEXT.md" for f in files))
        sample = [f for f in files if f.startswith("src/kinobu/") and f.endswith(".py")][:5]
        self.assertEqual(self.tool.archive("kinobu-x", sample), self.tool.archive("kinobu-x", sample))

    @unittest.skipUnless(shutil.which("gpg") and shutil.which("gpgv"), "no gpg here")
    def test_signed_with_the_key_that_computers_have(self):
        """The one of files/release-key.asc, though gpg would take another; without that key, no release."""
        run = functools.partial(subprocess.run, check=True, stderr=subprocess.DEVNULL)
        with tempfile.TemporaryDirectory(prefix="kgpg") as home, mock.patch.dict(os.environ, GNUPGHOME=home), \
                mock.patch.object(self.tool.subprocess, "run", run):
            try:
                for who in ("another", "release"):
                    run(["gpg", "--batch", "--passphrase", "", "--quick-gen-key", f"{who}@example.org", "ed25519", "sign", "never"])
                sums, key = Path(home) / "SHA256SUMS", Path(home) / "key.asc"
                sums.write_text("x\n")
                key.write_bytes(run(["gpg", "--armor", "--export", "release@example.org"], stdout=subprocess.PIPE).stdout)
                self.assertTrue(self.tool.sign(sums, key).is_file())
                shown = run(["gpg", "--with-colons", "--fingerprint", "release@example.org"], stdout=subprocess.PIPE, text=True).stdout
                whose = next(line.split(":")[9] for line in shown.splitlines() if line.startswith("fpr:"))
                run(["gpg", "--batch", "--yes", "--delete-secret-keys", whose])
                with self.assertRaises(subprocess.CalledProcessError):
                    self.tool.sign(sums, key)
            finally:
                run(["gpgconf", "--kill", "all"])


if __name__ == "__main__":
    unittest.main()
