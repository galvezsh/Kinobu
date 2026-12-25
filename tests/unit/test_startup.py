"""What opens at the login (apps/startup.py): reading the entries that others write, and writing ones that GNOME understands."""

import os
import shlex
import signal
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from gi.repository import Gio, GioUnix, GLib

from kinobu.apps import startup
from kinobu.apps.startup import Command, Entry


class Folder(unittest.TestCase):
    """A folder of entries of nobody's, one of the system's, and some programs that are installed."""

    def setUp(self):
        """All of it in a temporary place."""
        held = tempfile.TemporaryDirectory()
        self.addCleanup(held.cleanup)
        self.root = Path(held.name)
        self.folder, self.programs, self.etc = self.root / "autostart", self.root / "bin", self.root / "etc"
        (self.etc / "autostart").mkdir(parents=True)
        self.programs.mkdir()
        for name in ("spotify", "slack", "python3", "geary", "notes"):
            (self.programs / name).write_text("#!/bin/sh\n")
            (self.programs / name).chmod(0o755)
        for patch in (mock.patch.object(startup, "FOLDER", self.folder), mock.patch.object(GLib, "get_system_config_dirs", lambda: [str(self.etc)]),
                      mock.patch.object(GLib, "get_system_data_dirs", lambda: [str(self.root / "share")]),
                      mock.patch.dict(os.environ, PATH=f"{self.programs}:{os.environ['PATH']}", XDG_CURRENT_DESKTOP="ubuntu:GNOME")):
            patch.start()
            self.addCleanup(patch.stop)

    def entry(self, name, *lines, **keys):
        """One of the files."""
        self.folder.mkdir(exist_ok=True)
        path = self.folder / name
        path.write_text("\n".join(["[Desktop Entry]", "Type=Application", *lines, *(f"{key}={value}" for key, value in keys.items())]) + "\n")
        return Entry(path)

    def gnome(self, path):
        """What GNOME reads in it: the command, and whether it is well written."""
        app = GioUnix.DesktopAppInfo.new_from_filename(str(path))
        return app and app.get_commandline()


class TestCommand(Folder):
    """An Exec line."""

    def test_read(self):
        """An app, with a wait or without it, and whoever wrote it; and a line of the shell."""
        for line, words, shell, wait in (("spotify", ("spotify",), "", 0), ('"/usr/bin/nextcloud" --background', ("/usr/bin/nextcloud", "--background"), "", 0),
                                         ("helium %U", ("helium",), "", 0), ('app "--url=%u" "50%%" ""', ("app", "--url=", "50%", ""), "", 0),
                                         ('sh -c "sleep 10; exec spotify"', ("spotify",), "", 10), ("bash -c 'sleep 5 && spotify'", ("spotify",), "", 5),
                                         ('sh -c "sleep 10 || exit; exec spotify"', ("spotify",), "", 10),
                                         ('/bin/sh -c "exec notes \'my file\'"', ("notes", "my file"), "", 0),
                                         ('sh -c "sleep 3; cd ~/x && make"', (), "cd ~/x && make", 3), ('sh -c "A=1 spotify"', (), "A=1 spotify", 0),
                                         ('sh -c "not-there --x"', (), "not-there --x", 0), ('sh -c "exec not-there --x"', ("not-there", "--x"), "", 0),
                                         ('bash -c "sleep 4; source ~/x && make"', ("bash", "-c", "source ~/x && make"), "", 4),
                                         ('sh -c "sleep 900; spotify"', (), "sleep 900; spotify", 0), ('sh -c "echo \'a"', (), "echo 'a", 0),
                                         ('spotify "', (), "", 0), ("", (), "", 0)):
            with self.subTest(line=line):
                self.assertEqual(Command.read(line), Command(words, shell, wait))

    def test_written(self):
        """What is written is read the same, also by GNOME, and the shell receives each word as it was."""
        odd = ("spotify", "a b", 'say "x"', "$HOME `id`", "back\\slash", "50%", "it's", "", "ñ é", "a;b&&c", "new\nline")
        for command in (Command(("spotify",)), Command(odd), Command(odd, "", 7), Command((), 'echo "$HOME" > "a b"; date +%F'),
                        Command((), 'echo "$HOME" > "a b"; date +%F', 120), Command((), "exec a && b", 4)):
            with self.subTest(command=command):
                self.assertEqual(Command.read(command.written()), command)
                file = GLib.KeyFile()
                file.set_string("Desktop Entry", "Exec", command.written())
                again = GLib.KeyFile()
                again.load_from_bytes(GLib.Bytes.new(file.to_data()[0].encode()), GLib.KeyFileFlags.NONE)
                self.assertEqual(Command.read(again.get_string("Desktop Entry", "Exec")), command)
        heard = self.root / "heard"
        (self.programs / "notes").write_text(f'#!/bin/sh\nprintf "[%s]" "$@" >{heard}.new; mv {heard}.new {heard}\n')
        (self.programs / "sleep").write_text(f"#!/bin/sh\necho $1 >{heard}.wait\n")
        (self.programs / "sleep").chmod(0o755)
        for wait in (0, 9):                                                         # as GNOME opens it, and not as we read it
            path = startup.new(self.folder / "a.desktop", Exec=Command(("notes", *odd[1:]), "", wait).written()).path
            context = Gio.AppLaunchContext()
            context.setenv("PATH", os.environ["PATH"])
            GioUnix.DesktopAppInfo.new_from_filename(str(path)).launch([], context)
            for _ in range(500):
                if heard.exists():
                    break
                time.sleep(0.01)
            self.assertEqual(heard.read_text(), "".join(f"[{word}]" for word in odd[1:]))
            heard.unlink()
        self.assertEqual((self.root / "heard.wait").read_text(), "9\n")

    def test_cut(self):
        """A logout stops the wait, and nothing opens: neither an app nor a line with several things in it."""
        there = self.root / "there"
        for command in (Command(("touch", str(there)), "", 60), Command((), f"cd /; touch {there}", 60)):
            with subprocess.Popen(startup.split(command.written()), stderr=subprocess.DEVNULL) as waits:
                time.sleep(0.1)
                sleeping = Path(f"/proc/{waits.pid}/task/{waits.pid}/children").read_text().split()
                self.assertEqual(len(sleeping), 1)
                os.kill(int(sleeping[0]), signal.SIGTERM)
                self.assertNotEqual(waits.wait(5), None)
            self.assertFalse(there.exists())

    def test_same(self):
        """The same program twice; not two scripts of the same Python, nor what only looks alike."""
        for one, two, same in (("spotify", 'sh -c "sleep 10; exec spotify"', True), ("/usr/bin/slack -u", "slack", True),
                               ("env A=1 B=2 /snap/bin/firefox %u", "firefox", True), ("python3 a.py", "python3 b.py", False),
                               ("flatpak run one", "flatpak run two", False), ("slack", "slack-term", False), ("firefox -P me", "firefox -P work", False),
                               ('sh -c "a && b"', 'sh -c "a && b"', False), ("", "", False)):
            with self.subTest(one=one, two=two):
                self.assertEqual((Command.read(one).same(Command.read(two)), Command.read(two).same(Command.read(one))), (same, same))

    def test_fault(self):
        """What the shell would not take, or a program that is not there; and nothing is run."""
        there = self.root / "there"
        for line, wrong in (("spotify", ""), (f"touch {shlex.quote(str(there))}", ""), ("cd /tmp && A=1 spotify -x", ""), ("A=1 whatever", ""), ("(cd /tmp; ls)", ""),
                            ("if true; then ls; fi", ""), ("[ -f x ] && ls", ""), ('"/a b/c" x', ""), ("~/nothing.sh", "unknown"), ("spotfy", "unknown"),
                            ("spotfy; ls", "unknown"), ("echo 'a", "cut"), ("if true; then", "cut"), ("a &&", "cut"), ("  ", "cut"), ("a\0b", "cut")):
            with self.subTest(line=line):
                self.assertEqual(startup.fault(line), wrong)
        self.assertFalse(there.exists())


class TestEntries(Folder):
    """The files of the folder."""

    def test_whose(self):
        """The person's, also a link and one that is not well written; not the system's, nor the person's copy of one of them."""
        self.assertEqual(startup.entries(), [])
        self.entry("a.desktop", Exec="spotify")
        (self.etc / "autostart/system.desktop").write_text("")
        self.entry("system.desktop", Hidden="true")
        (self.root / "share/gnome/autostart").mkdir(parents=True)
        (self.root / "share/gnome/autostart/sound.desktop").write_text("")
        self.entry("sound.desktop", Hidden="true")
        (self.folder / "note.txt").write_text("")
        (self.folder / "b.desktop").symlink_to(self.root / "gone.desktop")
        (self.folder / "c.desktop").write_bytes(b"\xff\xfe nothing")
        self.assertEqual([(one.path.name, one.name, one.on, one.gone(), one.broken()) for one in startup.entries()],
                         [("a.desktop", "a", True, False, False), ("b.desktop", "b", False, True, False), ("c.desktop", "c", False, False, True)])

    def test_not_well_written(self):
        """What cannot be read whole does not open, and is never written over."""
        path = self.entry("a.desktop").path
        for text in ("[Desktop Entry]\nName=Mine\nExec=spotify\nthis is not a key\nIcon=x\n", "Exec=spotify\n"):
            path.write_text(text)
            one = Entry(path)
            self.assertEqual((one.on, one.broken()), (False, True))
            for change in (lambda one=one: one.turn(True), lambda one=one: one.runs(Command(("notes",))), lambda one=one: one.called("b")):
                self.assertRaises(OSError, change)
            self.assertEqual(path.read_text(), text)

    def test_another_program(self):
        """Its app is gone, and the person writes another command: it opens."""
        one = self.entry("a.desktop", Exec="old-game --full", TryExec="old-game")
        self.assertTrue(one.gone())
        one.runs(Command(("old-game",)))
        self.assertTrue(Entry(one.path).gone())
        one.runs(Command(("notes",)))
        self.assertFalse(Entry(one.path).gone())

    def test_opens(self):
        """On or off, as GNOME decides it; and turned on it opens, whatever it was that stopped it."""
        for key, value, opens in (("X-GNOME-Autostart-enabled", "false", False), ("X-GNOME-Autostart-enabled", "true", True), ("Hidden", "true", False),
                                  ("Hidden", "false", True), ("X-systemd-skip", "true", False), ("X-GNOME-HiddenUnderSystemd", "true", False),
                                  ("OnlyShowIn", "KDE;XFCE;", False), ("OnlyShowIn", "GNOME;", True), ("NotShowIn", "GNOME;", False),
                                  ("NotShowIn", "KDE;", True), ("X-GNOME-Autostart-Phase", "Panel", False), ("X-GNOME-Autostart-Phase", "Application", True)):
            with self.subTest(key=key, value=value):
                one = self.entry("a.desktop", Exec="spotify", **{key: value})
                self.assertEqual(one.on, opens)
                one.turn(True)
                self.assertTrue(Entry(one.path).on)
                one.turn(False)
                self.assertFalse(Entry(one.path).on)

    def test_kept(self):
        """A wait changes the command and nothing else: not a comment, a translation, nor another key. Without a wait it is as before."""
        one = self.entry("a.desktop", "# mine", "Name=Mail", "Name[es]=Correo", "X-Other=1", "Exec=geary --gapplication-service", "DBusActivatable=true")
        one.runs(Command(one.command.words, "", 10))
        text = one.path.read_text()
        self.assertEqual(self.gnome(one.path), 'sh -c "sleep 10 || exit; exec geary --gapplication-service"')
        for line in ("# mine", "Name=Mail", "Name[es]=Correo", "X-Other=1"):
            self.assertIn(line + "\n", text)
        self.assertNotIn("DBusActivatable", text)
        again = Entry(one.path)
        again.runs(Command(again.command.words, "", 0))
        self.assertEqual(self.gnome(one.path), "geary --gapplication-service")
        again.called("My mail")
        self.assertEqual((Entry(one.path).name, "Correo" in one.path.read_text()), ("My mail", False))

    def test_a_link(self):
        """GNOME's Settings puts a link to the app's launcher: a change is of the entry, never of the launcher."""
        launcher = self.root / "spotify.desktop"
        launcher.write_text("[Desktop Entry]\nType=Application\nName=Spotify\nExec=spotify %U\n")
        before = launcher.read_text()
        self.folder.mkdir()
        path = self.folder / "spotify.desktop"
        path.symlink_to(launcher)
        one = Entry(path)
        one.runs(Command(one.command.words, "", 10))
        self.assertEqual((launcher.read_text(), path.is_symlink(), Entry(path).command.wait, os.listdir(self.folder)), (before, False, 10, ["spotify.desktop"]))

    def test_gone(self):
        """An app that is not installed any more, by its command or by what it says itself."""
        for keys, gone in (({"Exec": "spotify"}, False), ({"Exec": "not-there"}, True), ({"Exec": "spotify", "TryExec": "not-there"}, True),
                           ({"Exec": 'sh -c "sleep 5; exec not-there"'}, True), ({"Exec": "env A=1 spotify"}, False), ({"Exec": "env A=1 not-there"}, True),
                           ({"Exec": 'sh -c "not-there; true"'}, False), ({}, False)):
            with self.subTest(keys=keys):
                self.assertEqual(self.entry("a.desktop", **keys).gone(), gone)

    def test_twins(self):
        """The same app in two files that are both on."""
        self.entry("a.desktop", Name="One", Exec="spotify")
        two = self.entry("b.desktop", Name="Two", Exec='sh -c "sleep 9; exec spotify"')
        self.entry("c.desktop", Name="Three", Exec="slack")
        self.assertEqual({path.name: name for path, name in startup.twins(startup.entries()).items()}, {"a.desktop": "Two", "b.desktop": "One"})
        two.turn(False)
        self.assertEqual(startup.twins(startup.entries()), {})

    def test_app_of(self):
        """By its file's name, or by its command: of a browser and its web apps, the one most alike."""
        web, browser, other = (mock.Mock(**{"get_id.return_value": f"{name}.desktop", "get_commandline.return_value": line}) for name, line in
                               (("a-web", "spotify --app=x"), ("browser", "/usr/bin/spotify %U"), ("other", "slack")))
        apps = [web, browser, other]
        for name, line, app in (("mine", "spotify", browser), ("mine", 'sh -c "sleep 5; exec spotify --app=x"', web), ("mine", "spotify --hidden", browser),
                                ("other", "spotify", other), ("mine", "notes", None), ("mine", 'sh -c "a && b"', None)):
            with self.subTest(name=name, line=line):
                self.assertIs(startup.app_of(self.entry(f"{name}.desktop", Exec=line), apps), app)

    def test_add(self):
        """An app, by the name of its launcher; a command, by its own; and never over another one, nor over one of the system's."""
        launcher = self.root / "org.nobody.Notes.desktop"
        launcher.write_text("[Desktop Entry]\nType=Application\nName=Notes\nIcon=notes\nExec=notes --new %F\nTryExec=notes\nPath=/tmp\nTerminal=true\n"
                            "DBusActivatable=true\nActions=x;\n[Desktop Action x]\nName=X\nExec=notes\n")
        app = GioUnix.DesktopAppInfo.new_from_filename(str(launcher))
        with mock.patch.object(app, "get_id", lambda: launcher.name):
            one = startup.add_app(app)
            two = startup.add_app(app)
        self.assertEqual((one.path.name, two.path.name, one.name, one.icon, one.command, one.on), ("org.nobody.Notes.desktop", "org.nobody.Notes-2.desktop",
                                                                                                 "Notes", "notes", Command(("notes", "--new")), True))
        read = GioUnix.DesktopAppInfo.new_from_filename(str(one.path))
        self.assertEqual((read.get_commandline(), read.get_string("TryExec"), read.get_string("Path"), read.get_boolean("Terminal"), read.get_boolean("DBusActivatable")),
                         ("notes --new", "notes", "/tmp", True, False))
        (self.etc / "autostart/copia-de-mis-notas.desktop").write_text("")
        mine = startup.add_line("Copia de mis ñotas", 'cp -r ~/Notas "/tmp/a b" && date +%F')
        self.assertEqual((mine.path.name, mine.name, mine.command.line), ("copia-de-mis-notas-2.desktop", "Copia de mis ñotas", 'cp -r ~/Notas "/tmp/a b" && date +%F'))
        self.assertEqual(startup.add_line("日本", "true").path.name, "command.desktop")
        self.assertTrue(self.gnome(mine.path))

    def test_taken_out(self):
        """To the trash, and back as it was; not over another one that came meanwhile."""
        one = self.entry("a.desktop", Exec="spotify")
        link = self.folder / "b.desktop"
        link.symlink_to("/usr/share/applications/b.desktop")
        data, trash = one.path.read_bytes(), []

        class File:
            """In place of the trash of a real folder."""
            def __init__(self, path):
                """Of this file."""
                self.path = path

            def trash(self, _stop):
                """It goes."""
                trash.append(self.path)
                os.unlink(self.path)
        with mock.patch.object(startup.Gio.File, "new_for_path", File):
            taken, other = one.take_out(), Entry(link).take_out()
        self.assertEqual((trash, os.listdir(self.folder)), ([str(one.path), str(link)], []))
        taken.back()
        other.back()
        self.assertEqual((one.path.read_bytes(), os.readlink(link)), (data, "/usr/share/applications/b.desktop"))
        one.path.write_text("another")
        taken.back()
        self.assertEqual(one.path.read_text(), "another")
        with mock.patch.object(startup.Gio.File, "new_for_path", side_effect=GLib.Error("no trash here")), self.assertRaises(OSError):
            one.take_out()
        self.assertTrue(one.path.exists())
