"""What happens now and then in the parts that change the computer (system/, undo.py, the list): a busy APT, an answer that does not come,
a list that was cut. Each line of them has to have been run once before it is run on somebody's computer."""

import errno
import io
import json
import locale
import os
import runpy
import struct
import tarfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from kinobu import adopt, listing, removal, selfupdate, undo
from kinobu.engine.step import REMOVE
from kinobu.errors import E_APT, E_COMMAND, E_UPDATE, KinobuError
from kinobu.system import System, camera
from kinobu.system import files as files_module
from kinobu.system.apt import STATUS, WAIT_LIMIT, Apt
from kinobu.system.dconf import Dconf
from kinobu.system.ledger import Item, uncut
from kinobu.system.net import Net, Release
from kinobu.system.proc import Proc
from kinobu.ui.term import Ui
from tests.unit.fake import HOME, Machine

SETTINGS = f"{HOME}/.claude/settings.json"


class Seldom(unittest.TestCase):
    """A pretend computer whose list is open."""

    def setUp(self):
        """Nothing in it."""
        self.m = Machine(mode=REMOVE)
        self.addCleanup(self.m.close)
        self.ctx, self.files, self.proc = self.m.ctx, self.m.sys.files, self.m.sys.proc
        self.m.sys.ledger.open(self.m.paths, "1.0", writing=True)

    def fails(self, code: str, do, *args, **more) -> str:
        """It stops with this fault; what it says."""
        with self.assertRaises(KinobuError) as caught:
            do(*args, **more)
        self.assertEqual(caught.exception.code, code)
        return str(caught.exception)


class TestApt(Seldom):
    """APT as it is, with the commands' answers made up."""

    def setUp(self):
        """The real one, that waits without waiting."""
        super().setUp()
        self.slept = []
        self.apt = Apt(self.proc, self.files, self.m.sys.net, sleep=self.slept.append)

    def test_the_lock(self):
        """Who has it, by /proc/locks: not who waits for it, nor who has another file's."""
        self.m.write("/var/lib/dpkg/lock", "")
        number = self.m.real("/var/lib/dpkg/lock").stat().st_ino
        self.m.write("/proc/locks", f"1: POSIX  ADVISORY  WRITE 11 fd:01:{number + 1} 0 EOF\n1: -> POSIX  ADVISORY  WRITE 12 fd:01:{number} 0 EOF\nshort\n")
        self.assertIsNone(self.apt.lock_holder())
        self.m.write("/proc/locks", f"2: POSIX  ADVISORY  WRITE 4321 fd:01:{number} 0 EOF\n")
        self.assertEqual(self.apt.lock_holder(), 4321)

    def test_somebody_else_has_it(self):
        """It is said who, now and then how long, and it goes on by itself."""
        for name, said in (("unattended-upgr", "automatic updates"), ("packagekitd", "The Software app"), ("synaptic", "Another program (synaptic)"),
                           ("", "Another program (PID 7)")):
            self.m.write("/proc/7/comm", f"{name}\n")
            with mock.patch.object(self.apt, "lock_holder", side_effect=[7] * 62 + [None]):
                self.apt.wait_idle()
            self.assertIn(said, self.m.sys.output())
        self.assertIn("Still waiting (5 min)", self.m.sys.output())
        self.assertIn("The system is free", self.m.sys.output())
        self.assertEqual(set(self.slept), {5})

    def test_it_never_ends(self):
        """An hour, and no more."""
        with mock.patch.object(self.apt, "lock_holder", return_value=7):
            self.assertIn("still busy after 60 minutes", self.fails(E_APT, self.apt.wait_idle))
        self.assertEqual(sum(self.slept), WAIT_LIMIT)

    def test_cut_and_no_way_to_end_it(self):
        """What was halfway cannot be finished: nothing else is tried."""
        self.proc.on("dpkg-query", out="installed ok\nhalf-configured ok\n")
        self.proc.on("apt-get", code=100)
        with mock.patch("kinobu.system.apt.APT_GET", ["apt-get"]):
            self.assertIn("could not be finished", self.fails(E_APT, self.apt.repair))

    def test_asked_once(self):
        """Forty packages in a run are one question, and another one when dpkg has written something; one that cannot be answered is no answer."""
        for path in STATUS:
            self.m.write(path + "/x" if path.endswith("updates") else path, "x")
        self.proc.on("dpkg-query", out="a installed\nb installed\nb config-files\nc unpacked\n")
        self.assertEqual([self.apt.states(one) for one in "abcd"], [{"installed"}, {"installed", "config-files"}, {"unpacked"}, set()])
        self.assertEqual((self.apt.all_there(), len(self.proc.calls)), ({"a", "b", "c"}, 1))
        self.m.write(STATUS[0], "other")
        self.proc.on("dpkg-query", code=2)
        self.fails(E_COMMAND, self.apt.installed, "a")
        self.fails(E_COMMAND, self.apt.installed, "a")
        self.proc.on("dpkg-query", out="d installed\n")
        self.assertEqual((self.apt.installed("a"), self.apt.installed("d")), (False, True))
        self.m.write(f"{STATUS[1]}/0001", "x")                    # it is changing something now
        self.proc.on("dpkg-query", out="")
        self.assertFalse(self.apt.installed("d"))

    def test_what_dpkg_says(self):
        """Versions, of what is there and of what only left its settings; what there is to install; and who asks for a restart."""
        self.proc.on("dpkg-query", out="a installed\n")
        self.proc.on("dpkg-query", "-W", "-f=${Version}", out="2.1-1\n")
        self.assertEqual(self.apt.version("a"), "2.1-1")
        self.proc.on("dpkg-query", out="a config-files\n")
        self.assertEqual(self.apt.version("a"), "")
        both = ("dpkg-query", "-W", "-f=${db:Status-Status} ${Version}")
        self.proc.on(*both, out="config-files 1.9")
        self.assertEqual(self.apt.left_version("a"), "1.9")
        self.proc.on(*both, out="installed 2.1")
        self.assertEqual(self.apt.left_version("a"), "")
        for policy, there in (("a:\n  Installed: (none)\n  Candidate: 1.0\n", True), ("a:\n  Candidate: (none)\n", False), ("", False)):
            self.proc.on("apt-cache", "policy", out=policy)
            self.assertEqual(self.apt.candidate("a"), there)
        self.proc.on("dpkg", "--compare-versions", "1", "ge", "2", code=1)
        self.assertEqual((self.apt.version_ge("1", "2"), self.apt.version_ge("2", "1")), (False, True))
        self.assertEqual(self.apt.reboot_required(), [])
        self.m.write("/var/run/reboot-required", "")
        self.assertEqual(self.apt.reboot_required(), ["the system"])
        self.m.write("/var/run/reboot-required.pkgs", "linux\nlibc6\nlinux\n")
        self.assertEqual(self.apt.reboot_required(), ["libc6", "linux"])


class TestFiles(Seldom):
    """Files that are root's, and what was in the way."""

    def test_a_folder_that_a_cut_left(self):
        """What was for a moment, of more than a day ago and of the person, goes; that of now stays."""
        big = self.m.real("/big")
        for name, age in (("kinobu-old", 2 * files_module.DAY), ("kinobu-now", 0), ("other", 2 * files_module.DAY)):
            (big / name).mkdir(parents=True)
            os.utime(big / name, (time.time() - age,) * 2)
        there = files_module.Files(self.proc, Path("/"))
        with mock.patch.object(files_module, "BIG_TMP", str(big)):
            mine = there.temp_dir()
        self.assertEqual(sorted(one.name for one in big.iterdir()), sorted(("kinobu-now", "other", mine.name)))
        there.cleanup()

    def test_by_root(self):
        """In a folder that is not the person's, root makes and takes out."""
        self.m.write("/opt/thing", "x")
        with mock.patch.object(self.files, "writable", return_value=False):
            self.files.mkdir("/opt/a/b")
            self.assertTrue(self.files.remove("/opt/thing"))
        self.assertTrue(all(root for _argv, root in self.proc.calls))
        self.assertEqual(self.proc.calls[-1][0], ["rm", "-rf", str(self.m.real("/opt/thing"))])
        self.assertIn(str(self.m.real("/opt/a/b")), " ".join(" ".join(argv) for argv, _root in self.proc.calls[:-1]))

    def test_unpacked_by_root(self):
        """The folder is root's too."""
        self.m.write("/tmp/a.tar.zst", "x")
        with mock.patch.object(self.files, "writable", return_value=False), mock.patch.object(self.files, "_folders") as folders:
            self.files.unpack("/tmp/a.tar.zst", files_module.sha256_of(self.m.real("/tmp/a.tar.zst")), "/opt/a")
        folders.assert_called_once_with(self.m.real("/opt/a"))

    def test_something_else_in_the_way(self):
        """A file where a folder goes, and half a link of a cut run."""
        source = self.m.real("/source")
        source.mkdir()
        (source / "one").write_text("1")
        self.m.write("/opt/tree", "a file")
        self.files.install_tree(source, "/opt/tree")
        self.assertEqual(self.files.read_text("/opt/tree/one"), "1")
        self.m.write("/opt/link.new", "half")
        self.assertTrue(self.files.link("/opt/tree", "/opt/link"))
        self.assertEqual((self.files.read_link("/opt/link"), self.files.exists("/opt/link.new")), ("/opt/tree", False))

    def test_a_link_of_the_person(self):
        """The one that is so already is not made again; a file in its place gives way."""
        link = f"{HOME}/.config/link"
        self.m.write(link, "mine")
        self.assertTrue(self.files.link_user("/opt/one", link))
        self.assertFalse(self.files.link_user("/opt/one", link))
        self.assertEqual(self.files.read_link(link), "/opt/one")

    def test_json_that_is_not_an_object(self):
        """A list is left alone, and what goes with a closed list is not written down."""
        self.m.write(SETTINGS, "[1]")
        self.assertIsNone(self.files.edit_json(SETTINGS, lambda data: {**data, "a": 1}))
        self.assertEqual(self.files.read_text(SETTINGS), "[1]")
        closed = Machine()
        self.addCleanup(closed.close)
        self.assertTrue(closed.sys.files.edit_json(SETTINGS, lambda data: {**data, "a": 1}))
        self.assertEqual(json.loads(closed.sys.files.read_text(SETTINGS)), {"a": 1})
        self.files.remove_user(SETTINGS)
        self.m.sys.ledger.silent = True
        self.assertTrue(self.files.edit_json(SETTINGS, lambda data: {**data, "a": 1}))
        self.m.sys.ledger.silent = False
        self.assertIsNone(self.m.sys.ledger.find("json", SETTINGS))

    def test_a_run_for_one_user(self):
        """It writes nothing in the system's folders."""
        user = Machine(system_writes=False)
        self.addCleanup(user.close)
        user.write("/source/one", "1")
        user.sys.files.install_tree(user.real("/source"), "/opt/tree")
        self.assertFalse(user.sys.files.exists("/opt/tree"))


class TestTheRest(Seldom):
    """dconf, the services, the camera, GitHub's answers."""

    def test_dconf(self):
        """What is written as it was does not count; a list with nothing of Kinobu's leaves the list; its dump, and whether there is a session."""
        dconf = self.m.sys.dconf
        self.assertTrue(dconf.write("/a/b", "1"))
        self.assertFalse(dconf.write("/a/b", "1"))
        shared = "/org/gnome/shell/enabled-extensions"
        dconf.write(shared, "['x', 'ours']")
        self.assertIsNotNone(self.m.sys.ledger.find("setting", shared))
        dconf.write(shared, "@as []")
        self.assertIsNone(self.m.sys.ledger.find("setting", shared))
        real = Dconf(self.proc, self.m.sys.ledger)
        self.proc.on("dconf", "dump", out="[/]\na=1\n")
        self.assertEqual(real.dump("/a/"), "[/]\na=1\n")
        for bus, there in (("unix:path=/x", True), ("", False)):
            with mock.patch.dict(os.environ, DBUS_SESSION_BUS_ADDRESS=bus):
                self.assertEqual(real.available(), there)

    def test_systemd_says_nothing(self):
        """That is not a service that is off."""
        self.proc.on("systemctl", out="", code=1)
        self.assertIn("could not say", self.fails(E_COMMAND, self.m.sys.unit_state, "x.service"))

    def test_the_camera(self):
        """What the system says is what the camera says; one that fails while it is asked is not one."""
        system = System.__new__(System)
        with mock.patch.object(camera, "infrared", return_value="/dev/video2"), mock.patch.object(camera, "configured", return_value=""):
            self.assertEqual((system.infrared(), system.howdys_camera()), ("/dev/video2", ""))

        def asked(_fd, what, buffer):
            """It says that it is a camera, and then it goes."""
            if what == camera.VIDIOC_QUERYCAP:
                struct.pack_into("<I", buffer, camera.DEVICE_CAPS, camera.CAN_CAPTURE)
                return 0
            raise OSError(errno.ENODEV, "gone")
        self.m.write("/dev/video9", "")
        with mock.patch.object(camera.fcntl, "ioctl", asked):
            self.assertFalse(camera.is_infrared(self.m.real("/dev/video9")))

    def test_the_camera_by_itself(self):
        """As `kinobu-face` runs it: with nothing told to Howdy, there is none."""
        with mock.patch.object(Path, "read_text", side_effect=OSError), self.assertRaises(SystemExit) as end:
            runpy.run_path(camera.__file__, run_name="__main__")
        self.assertEqual(end.exception.code, 1)

    def test_a_log_that_cannot_be_written(self):
        """The command runs all the same."""
        proc = Proc(Ui(out=io.StringIO(), tty=False))
        proc.ui.log_path = self.m.root
        self.assertTrue(proc.ok(["true"]))

    def test_github(self):
        """A release is asked for once; a project with none yet is not one that does not answer."""
        net = Net(self.proc, self.files)
        with mock.patch.object(net, "get_json", side_effect=[{"tag_name": "v1.2"}, None, None]) as asked:
            self.assertEqual([net.latest("a/b").version, net.latest("a/b").version], ["1.2", "1.2"])
            self.assertIsNone(net.latest("a/silent"))
            net.gone.add("https://api.github.com/repos/a/new/releases/latest")
            self.assertEqual(net.latest("a/new").version, "")
        self.assertEqual(asked.call_count, 3)

    def test_a_release_that_is_not_whole(self):
        """No list of sums, or no archive in it; a link and a folder inside one; a file that Ollama always has and is not there."""
        release = Release({"tag_name": "v9.9", "assets": [{"name": "SHA256SUMS", "browser_download_url": "https://x/s"}]})
        self.assertIn("incomplete", self.fails(E_UPDATE, selfupdate.fetch, self.m.sys.ui, self.m.sys, release))
        self.m.sys.net.text["https://x/s"] = "0" * 64 + "  other\n"
        self.assertIn("incomplete", self.fails(E_UPDATE, selfupdate.fetch, self.m.sys.ui, self.m.sys, release))
        file = io.BytesIO()
        with tarfile.open(fileobj=file, mode="w") as tar:
            for name, kind in (("k/link", tarfile.SYMTYPE), ("k/folder", tarfile.DIRTYPE)):
                one = tarfile.TarInfo(name)
                one.type, one.linkname = kind, "there"
                tar.addfile(one)
        file.seek(0)
        with tarfile.open(fileobj=file) as tar:
            self.assertEqual(selfupdate.packed(tar), {"link": "-> there"})


class TestTheList(Seldom):
    """What was written down, by hand, by another version or cut."""

    def item(self, kind: str, name: str, **data) -> Item:
        """One of the list."""
        return self.m.sys.ledger.record(kind, name, user=True, **data)

    def test_json_that_is_gone(self):
        """Nothing to put back in a file that is not JSON any more, nor in an object that the person took out."""
        self.m.write(SETTINGS, "// mine\n{}")
        undo.undo_json(self.ctx, self.item("json", SETTINGS, keys={"a": {"was": None, "now": 1}}))
        self.assertEqual(self.files.read_text(SETTINGS), "// mine\n{}")
        data = {"other": 1}
        undo.restore_key(data, "gone.list", {"added": ["x"], "taken": []})
        self.assertEqual(data, {"other": 1})

    def test_a_list_shared_with_the_person(self):
        """Kinobu's go, theirs stay, and what it took out comes back once."""
        data = {"a": {"list": ["mine", "ours", "back"]}, "b": ["ours"], "c.d": 5}
        undo.restore_key(data, "a.list", {"added": ["ours"], "taken": ["back", "gone"]})
        undo.restore_key(data, "b", {"added": ["ours"]})
        undo.restore_key(data, "c.d", {"was": None, "now": 5})
        undo.restore_key(data, "e.f", {"was": None, "now": 5})
        self.assertEqual(data, {"a": {"list": ["mine", "back", "gone"]}})

    def test_an_extension(self):
        """GNOME does not look for it any more; a name that is a path is nobody's."""
        enabled = undo.desktop.EXTENSION_KEYS[0]
        self.m.sys.dconf.db[enabled] = "['a@b', 'mine@x']"
        self.m.write(f"{HOME}/.cache/a@b/x", "kept")
        undo.undo_extension(self.ctx, self.item("extension", "a@b"))
        undo.undo_extension(self.ctx, self.item("extension", "../.."))
        self.assertEqual((self.m.sys.dconf.db[enabled], self.files.exists(f"{HOME}/.cache/a@b"), self.files.exists(HOME)), ("['mine@x']", False, True))

    def test_a_service_that_is_another_way_now(self):
        """It is the person's."""
        self.proc.on("systemctl", out="disabled\n", code=1)
        undo.undo_unit(self.ctx, self.item("unit", "user:x.service", was="disabled", now="enabled"))
        self.assertEqual(self.proc.ran("systemctl", "--user", "disable"), [])

    def test_rebuilt(self):
        """What a run that was cut put in a shared list is added to what was known; a file of settings that is not JSON has none."""
        old, new = (Item("json", "x", data={"added": added}) for added in (["a"], ["a", "b"]))
        there = {("json", "x"): old}
        adopt.complete(there, {("json", "x"): new})
        self.assertEqual(old.data["added"], ["a", "b"])
        self.m.write(SETTINGS, "{ // mine")
        self.assertEqual(adopt.read_json(self.ctx, self.m.paths.home / ".claude/settings.json"), {})
        font, added = f"{HOME}/.config/JetBrains/Idea/options/terminal-font.xml", []
        with mock.patch.object(adopt, "render", return_value="font"):
            self.m.write(font, "font")
            adopt.user_files(self.ctx, lambda kind, name, **_more: added.append((kind, str(name))))
        self.assertEqual(added, [("file", font)])

    def test_what_cannot_be_known(self):
        """A service that systemd does not answer about is not gone."""
        self.proc.on("systemctl", out="", code=1)
        self.assertFalse(adopt.gone(self.ctx)(Item("unit", "system:x.service")))

    def test_a_folder_left_empty(self):
        """The one that was made for a file, after a removal that was cut: it is still in the list, to be taken out."""
        folder, ledger = f"{HOME}/.config/made", self.m.sys.ledger
        self.files.put_user(f"{folder}/one", "1")
        item = ledger.find("file", f"{folder}/one")
        self.m.real(f"{folder}/one").unlink()
        self.assertTrue(adopt.gone(self.ctx)(item))
        ledger.cut = {ledger.part(item)}
        self.assertFalse(adopt.gone(self.ctx)(item))

    def test_read(self):
        """A date that is not one is said as it is; with nothing to take out nobody is asked."""
        self.addCleanup(locale.setlocale, locale.LC_TIME, locale.setlocale(locale.LC_TIME))
        locale.setlocale(locale.LC_TIME, "C")                    # GTK, in another test, brings the desktop's
        self.assertEqual((listing.spoken_date("2026-12-12"), listing.spoken_date("once")), ("12 Dec 2026", "once"))
        with mock.patch.object(removal, "items", return_value=[]):
            self.assertEqual(removal.choose(self.m.sys.ui, self.ctx, checklist=self.fail), set())

    def test_written_by_another_thread(self):
        """Signals are the main one's: another writes without them."""
        done = []

        def write():
            """As it is."""
            with uncut():
                done.append(1)
        thread = threading.Thread(target=write)
        thread.start()
        thread.join()
        self.assertEqual(done, [1])


if __name__ == "__main__":
    unittest.main()
