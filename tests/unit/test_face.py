"""Face unlock: its package, its block and its command (specs/face/)."""

import gettext
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from xml.etree import ElementTree

from kinobu import face
from kinobu.blocks import face as block
from kinobu.engine.step import INSTALL, REMOVE, UPDATE
from kinobu.paths import files_dir
from kinobu.system import camera
from kinobu.tools import face as command
from tests.unit.test_remove import run
from tests.unit.world import World


class FaceTest(unittest.TestCase):
    """The simulated Ubuntu with only face unlock chosen."""

    def setUp(self):
        """Ready to run the block."""
        self.w = World(chosen={"face"})
        self.addCleanup(self.w.close)
        self.sys, self.apt = self.w.ctx.sys, self.w.ctx.sys.apt

    def warnings(self) -> list[str]:
        """The run's warnings."""
        return self.sys.ui.report.warnings

    def built(self) -> bool:
        """True when a package was put together since the last time."""
        calls, self.w.proc.calls = self.w.proc.calls, []
        return any(argv[0] == "dpkg-deb" and "-b" in argv for argv, _ in calls)


class TestPackage(FaceTest):
    """What is built and when."""

    def test_install_without_a_camera(self):
        """It is installed and waits: no camera is named (AC2, AC6)."""
        run(self.w, INSTALL)
        self.assertEqual(self.warnings(), [])
        self.assertEqual(self.apt.version("kinobu-face"), face.version())
        self.assertEqual(self.w.proc.ran("howdy"), [])
        self.assertEqual({i.program for i in self.sys.ledger.items("apt") if i.name in ("kinobu-face", "cmake")}, {"face"})

    def test_what_is_in_it(self):
        """None of Howdy's scripts nor its PAM profile, which is for everything; Kinobu's settings and gate."""
        run(self.w, INSTALL)
        built, modes = self.w.built, self.w.modes
        for name in face.LEFT_OUT:
            self.assertFalse([b for b in built if b == name or b.startswith(name + "/")]
                             if name not in ("DEBIAN/postinst", "DEBIAN/prerm") else b"pip" in built[name], name)
        self.assertNotIn("lib/security/howdy/compare.py", built)
        for name in ("compare.py", "pam_howdy.so", "dlib/__init__.py", "_dlib_pybind11.cpython-314-x86_64-linux-gnu.so"):
            self.assertIn(f"usr/lib/security/howdy/{name}", built)
        self.assertEqual(built["etc/howdy/config.ini"].decode(),
                         "suppress_unknown = true\ntimeout = 3\nworkaround = off\ndark_threshold = 80\ndevice_path = none\n")
        self.assertEqual(built["etc/howdy/dlib-data/shape_predictor_5_face_landmarks.dat"], b"model")
        self.assertIn(b"Default: no", built["usr/share/pam-configs/kinobu-face"])
        self.assertEqual(built["usr/lib/kinobu-face/camera.py"], Path(camera.__file__).read_bytes())
        self.assertTrue(built["usr/lib/security/howdy/compare.py"].startswith(b"import os, signal\nos.environ.update({'OPENCV_"))
        self.assertTrue(built["usr/lib/security/howdy/compare.py"].endswith(b"signal.alarm(12)\n"))
        compile(built["usr/lib/security/howdy/compare.py"], "compare.py", "exec")
        policy = built["usr/share/polkit-1/actions/os.kinobu.face.policy"]
        action = ElementTree.fromstring(policy).find("action")
        languages = [None, *sorted(p.stem for p in (files_dir() / "i18n").glob("*.json") if p.stem != "en")]
        for tag in ("description", "message"):
            self.assertEqual([e.get("{http://www.w3.org/XML/1998/namespace}lang") for e in action.findall(tag)], languages)
        self.assertIn(b">/usr/local/bin/kinobu-face<", policy)
        self.assertIn(b"python3 (>= 3.", built["DEBIAN/control"])
        self.assertNotIn(b"@", b"".join(built[f"DEBIAN/{n}"] for n in ("control", "postinst", "prerm", "postrm")))
        self.assertEqual((modes["usr/lib/kinobu-face/gate"], modes["etc/howdy/models"], modes["etc/howdy/config.ini"],
                          modes["DEBIAN/postinst"]), (0o755, 0o711, 0o644, 0o755))
        self.assertNotIn(b"config.ini", built["DEBIAN/md5sums"])

    def test_a_bad_download(self):
        """Another SHA-256: nothing is taken apart, built or installed, and the run goes on (AC11)."""
        for url in (face.HOWDY_URL[0], face.DLIB_URL[0], f"{face.MODELS}shape_predictor_5_face_landmarks.dat.bz2"):
            with self.subTest(url=url):
                self.setUp()
                self.sys.net.bad.add(url)
                run(self.w, INSTALL)
                self.assertFalse(self.apt.installed("kinobu-face"))
                self.assertEqual(self.w.proc.ran("dpkg-deb"), [])
                self.assertEqual(len(self.warnings()), 1)
                self.assertIn("the password works as always", self.warnings()[0])

    def test_updates(self):
        """Nothing with the same version; built again with another Python; nothing where it is not (AC13)."""
        run(self.w, INSTALL)
        self.assertTrue(self.built())
        run(self.w, UPDATE, set())
        self.assertFalse(self.built())
        self.apt.pkgs["kinobu-face"] = "3.0.2+kinobu1~py3.13"
        run(self.w, UPDATE, set())
        self.assertTrue(self.built())
        # One of a newer Kinobu, after a rollback: APT would not go back to this one
        self.apt.pkgs["kinobu-face"] = face.version().replace(f"kinobu{face.REVISION}", f"kinobu{face.REVISION + 1}")
        run(self.w, UPDATE, set())
        self.assertFalse(self.built())
        # Ubuntu's new Python made APT take it out: it comes back
        del self.apt.pkgs["kinobu-face"]
        self.apt.left["kinobu-face"] = "3.0.2+kinobu1~py3.13"
        run(self.w, UPDATE, set())
        self.assertTrue(self.built())
        # The person took it out: it does not
        del self.apt.pkgs["kinobu-face"]
        self.apt.left["kinobu-face"] = face.version()
        run(self.w, UPDATE, set())
        self.assertFalse(self.built())
        self.assertFalse(self.apt.installed("kinobu-face"))

    def test_not_chosen(self):
        """Nothing is downloaded or installed."""
        run(self.w, INSTALL, set())
        self.assertFalse(self.built())
        self.assertFalse([u for u in self.sys.net.got if "howdy" in u])

    def test_the_camera(self):
        """With one, Howdy is told; one that is gone is looked for again."""
        self.sys.camera = "/dev/v4l/by-path/pci-video2"
        self.w.m.write(self.sys.camera, "")
        run(self.w, INSTALL)
        self.assertEqual(self.w.proc.ran("howdy"), [["howdy", "set", "device_path", self.sys.camera]])
        self.assertIn(["sync", "-f", str(self.w.m.real(block.CONFIG))], self.w.proc.ran("sync"))
        self.assertIsNone(block.camera_check(self.w.ctx))
        self.w.m.real(self.sys.camera).unlink()
        self.sys.camera = "/dev/v4l/by-path/pci-video4"
        self.assertIsNotNone(block.camera_check(self.w.ctx))

    def test_a_darker_room(self):
        """APT keeps the settings of one installed before: Howdy's own value is renewed, the user's is not."""
        run(self.w, INSTALL)
        for before, after in (("60", "80"), ("45", "45")):
            self.w.m.write(block.CONFIG, f"dark_threshold = {before}\ncertainty = 3.5\ndevice_path = none\n")
            run(self.w, UPDATE)
            self.assertEqual((block.setting(self.w.ctx, "dark_threshold"), block.setting(self.w.ctx, "certainty")),
                             (after, "3.5"))

    def test_the_lock_screen_in_every_language(self):
        """The package brings Howdy's messages in the languages of Kinobu, as gettext reads them."""
        run(self.w, INSTALL)
        for path in sorted((files_dir() / "i18n").glob("*.json")):
            texts = json.loads(path.read_text(encoding="utf-8"))["iris"]
            said = gettext.GNUTranslations(io.BytesIO(self.w.built[f"usr/share/locale/{path.stem}/LC_MESSAGES/howdy.mo"]))
            for message, key in face.MESSAGES.items():
                self.assertEqual(said.gettext(message), texts[key])
            self.assertEqual(texts["lock_hello"].count("{}"), 1)

    def test_who_turned_it_off(self):
        """A new version of the package leaves it off, and one that is put again turns it on (its postinst, with a pretend pam-auth-update)."""
        folder = Path(self.w.m.root)
        text = (files_dir() / "face/postinst").read_text().replace("/var/lib/pam/seen", str(folder / "seen"))
        for seen, wanted in ((None, "--package --enable kinobu-face"), ("unix\n", "--package --enable kinobu-face"), ("unix\nkinobu-face\n", "--package")):
            if seen is not None:
                (folder / "seen").write_text(seen)
            done = subprocess.run(["sh", "-c", f"pam_auth_update() {{ echo \"$@\"; }}\n{text.replace('pam-auth-update', 'pam_auth_update')}", "postinst", "configure", ""],
                                  capture_output=True, text=True, check=True)
            self.assertEqual(done.stdout.strip(), wanted)

    def test_remove(self):
        """`kinobu remove` takes it out with the rest, ticked by default."""
        run(self.w, INSTALL)
        run(self.w, REMOVE, {"face"})
        self.assertFalse(self.apt.installed("kinobu-face") or self.apt.installed("cmake"))
        self.assertIn("git", self.apt.pkgs)


class TestGate(unittest.TestCase):
    """Who may be asked for their face: somebody at this computer, with their session locked, and an infrared camera."""

    def setUp(self):
        """The gate of the package, with a pretend `loginctl` and a pretend camera."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        text = (files_dir() / "face/face-gate").read_text()
        last = "exec /usr/bin/python3 -I -S /usr/lib/kinobu-face/camera.py"
        self.assertEqual(text.count(last), 1)
        self.gate = self.folder / "gate"
        self.gate.write_text(text.replace(last, 'exit "$CAMERA"'))
        fake = self.folder / "loginctl"
        fake.write_text(f"""#!{sys.executable}
import json, os, sys
what, *rest = sys.argv[1:]
name, sessions = rest[rest.index("--") + 1], json.loads(os.environ["SESSIONS"])
if what == "show-user":
    print(" ".join(sessions) if name == "ana" else "")
else:
    for key in [rest[i + 1] for i, arg in enumerate(rest) if arg == "-p"]:
        print(f"{{key}}={{sessions[name][key]}}")
""")
        fake.chmod(0o755)

    def asks(self, *sessions, camera=0, service="gdm-password", user="ana", rhost=None):
        """True when the camera would be asked. A session: its state, locked, and what is not as at this computer's."""
        told = {str(i): {"Class": "user", "Type": "wayland", "State": state, "Remote": "no", "LockedHint": locked, **more}
                for i, (state, locked, more) in enumerate(sessions, 2)}
        env = {"PATH": f"{self.folder}:/usr/bin:/bin", "SESSIONS": json.dumps(told), "CAMERA": str(camera), "PAM_SERVICE": service, "PAM_USER": user}
        done = subprocess.run(["sh", str(self.gate)], env=env | ({} if rhost is None else {"PAM_RHOST": rhost}), capture_output=True, check=False)
        self.assertEqual((done.stdout, done.stderr, done.returncode in (0, 1)), (b"", b"", True))
        return done.returncode == 0

    def test_who(self):
        """Only there: every other door asks for the password."""
        locked = ("active", "yes", {})
        for name, wanted, sessions, more in (
                ("the lock screen", True, [locked], {}),
                ("with another person's session in front", True, [("online", "yes", {})], {}),
                ("in X11, and a service of theirs", True, [("active", "no", {"Class": "manager", "Type": "unspecified"}), ("active", "yes", {"Type": "x11"})], {}),
                ("without an infrared camera", False, [locked], {"camera": 1}),
                ("nobody logged in", False, [], {}),
                ("a remote login, with their session open here", False, [("active", "no", {})], {"rhost": "0.0.0.0"}),
                ("a remote login, with it locked", False, [locked], {"rhost": "192.0.2.7"}),
                ("logged out, with something of theirs that goes on", False, [("closing", "no", {}), ("closing", "yes", {})], {}),
                ("open, not locked", False, [("active", "no", {})], {}),
                ("only a remote desktop", False, [("active", "yes", {"Remote": "yes"})], {}),
                ("a text console", False, [("active", "yes", {"Type": "tty"})], {}),
                ("sudo", False, [locked], {"service": "sudo"}),
                ("a name that is an option", False, [locked], {"user": "-Hroot@host"}),
                ("no name", False, [locked], {"user": ""})):
            with self.subTest(name):
                self.assertIs(self.asks(*sessions, **more), wanted)

    def test_the_camera_that_howdy_has(self):
        """Its port may have a common webcam now, which a photo could deceive: it is asked what it is, each time."""
        config, grey = self.folder / "config.ini", {"/dev/v4l/by-path/ir"}
        with mock.patch.object(camera, "is_infrared", lambda path: str(path) in grey):
            for text, wanted in (("[video]\ndevice_path = /dev/v4l/by-path/ir\n", "/dev/v4l/by-path/ir"), ("device_path=/dev/v4l/by-path/ir", "/dev/v4l/by-path/ir"),
                                 ("device_path = /dev/v4l/by-path/webcam\n", ""), ("device_path = none\n", ""), ("", ""), ("# device_path = /dev/v4l/by-path/ir\n", "")):
                config.write_text(text)
                self.assertEqual(camera.configured(config), wanted)
            config.write_bytes(b"\xff\xfe")
            self.assertEqual((camera.configured(config), camera.configured(self.folder / "none")), ("", ""))

    def test_it_runs_alone(self):
        """The copy of the package has nothing of Kinobu's beside it, nor Python's extras."""
        copy = self.folder / "camera.py"
        copy.write_text(Path(camera.__file__).read_text().replace("/etc/howdy/config.ini", str(self.folder / "config.ini")))
        (self.folder / "config.ini").write_text("device_path = /dev/null\n")
        done = subprocess.run(["/usr/bin/python3", "-I", "-S", str(copy)], capture_output=True, check=False, env={}, cwd="/")
        self.assertEqual((done.returncode, done.stderr), (1, b""))


class TestCommand(unittest.TestCase):
    """`kinobu-face`: one word for each thing that can happen (AC7, AC8, AC9)."""

    def setUp(self):
        """A computer with a camera and Howdy's programs pretended."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.camera = "/dev/v4l/by-path/pci-video2"
        self.answers: list[tuple[int, str]] = []
        self.asked: list[tuple[str, ...]] = []
        for name, value in (("configured", lambda: self.camera), ("MODELS", Path(folder.name)), ("infrared", lambda: ""),
                            ("howdy", self.howdy)):
            patch = mock.patch.object(command, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(os.umask, os.umask(0o022))

    def howdy(self, *argv: str) -> tuple[int, str]:
        """The next answer."""
        self.asked.append(argv)
        return self.answers.pop(0)

    def test_check(self):
        """How compare.py ends."""
        for code, word in ((0, "ok"), (10, "none"), (11, "noface"), (13, "dark"), (14, "busy"), (1, "error")):
            self.answers = [(code, "")]
            self.assertEqual(command.check("ana"), word)
        self.camera = ""
        self.answers = [(14, "")]
        self.assertEqual(command.check("ana"), "nocamera")

    def test_add(self):
        """What `howdy add` says; a face that was added is tried, and it is said that it is added though it was not seen then."""
        for said, word in (("All frames were too dark, please", "dark"), ("Camera saw only black frames", "dark"),
                           ("No face detected, aborting", "noface"), ("Multiple faces detected", "several"),
                           ("Traceback", "error")):
            self.answers = [(1, said)]
            self.assertEqual(command.add("ana"), word)
        for code, word in ((11, "added"), (14, "added"), (0, "ok")):
            self.answers = [(0, ""), (code, "")]
            self.assertEqual(command.add("ana"), word)
        self.assertEqual(self.asked[-2][1:5], ("-U", "ana", "add", "-y"))
        self.assertEqual(self.asked[-1][1:], (command.COMPARE, "ana"))

    def test_the_camera_is_looked_for(self):
        """One plugged into another port is set; without any, or with a common one in its port, it says so and asks nothing."""
        self.camera = ""
        self.assertEqual((command.add("ana"), self.asked), ("nocamera", []))
        self.answers = [(0, ""), (1, "No face")]
        with mock.patch.object(command, "infrared", lambda: "/dev/v4l/by-path/other"):
            command.add("ana")
        self.assertEqual(self.asked[0][1:], ("set", "device_path", "/dev/v4l/by-path/other"))

    def test_clear_only_their_own(self):
        """The other person's face stays."""
        for user in ("ana", "luis"):
            (command.MODELS / f"{user}.dat").touch()
        self.assertEqual((command.clear("ana"), command.clear("ana")), ("ok", "ok"))
        self.assertEqual([p.name for p in command.MODELS.glob("*.dat")], ["luis.dat"])

    def test_who_asks(self):
        """Without pkexec, without root, as root itself or with other words it refuses."""
        with mock.patch.object(sys, "stderr", io.StringIO()), mock.patch.object(sys, "stdout", io.StringIO()), \
                mock.patch.dict(os.environ, {"PKEXEC_UID": str(os.getuid())}):
            self.assertEqual(command.main(["check"]), 2)                # not root
            with mock.patch.object(command.os, "geteuid", lambda: 0):
                for argv in ([], ["add", "ana"], ["list"]):
                    self.assertEqual(command.main(argv), 2)
                for uid in ("0", "", "ana"):
                    with mock.patch.dict(os.environ, {"PKEXEC_UID": uid}):
                        self.assertEqual(command.main(["check"]), 2)
                del os.environ["PKEXEC_UID"]
                self.assertEqual(command.main(["check"]), 2)
        self.assertEqual(self.asked, [])

    def test_texts(self):
        """The page has a text for every word, in every language."""
        for language in (files_dir() / "i18n").glob("*.json"):
            texts = json.loads(language.read_text(encoding="utf-8"))["iris"]
            for key in (*(f"why_{w}" for w in command.WORDS if w != "ok"), "done_add", "done_check", "done_clear"):
                self.assertIn(key, texts, language.name)


if __name__ == "__main__":
    unittest.main()
