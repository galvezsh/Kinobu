"""Face unlock: its package, its block and its command (specs/face/)."""

import unittest

from kinobu import face
from kinobu.blocks import face as block
from kinobu.engine.step import INSTALL, REMOVE, UPDATE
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
                         "suppress_unknown = true\ntimeout = 3\nworkaround = off\ndevice_path = none\n")
        self.assertEqual(built["etc/howdy/dlib-data/shape_predictor_5_face_landmarks.dat"], b"model")
        self.assertIn(b"Default: no", built["usr/share/pam-configs/kinobu-face"])
        self.assertIn(b">/usr/local/bin/kinobu-face<", built["usr/share/polkit-1/actions/os.kinobu.face.policy"])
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
        self.assertTrue(block.camera_set(self.w.ctx))
        self.w.m.real(self.sys.camera).unlink()
        self.assertFalse(block.camera_set(self.w.ctx))

    def test_remove(self):
        """`kinobu remove` takes it out with the rest, ticked by default."""
        run(self.w, INSTALL)
        run(self.w, REMOVE, {"face"})
        self.assertFalse(self.apt.installed("kinobu-face") or self.apt.installed("cmake"))
        self.assertIn("git", self.apt.pkgs)


if __name__ == "__main__":
    unittest.main()
