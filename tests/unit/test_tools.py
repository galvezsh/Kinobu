"""The system tools: login screen, boot splash, the agents' notifier."""

import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from kinobu.tools import boot_splash, do, login_screen, notify


class TestLoginScreen(unittest.TestCase):
    """The build is read-only on this computer (it writes only the file it is given)."""

    @unittest.skipUnless(login_screen.SOURCE.is_file() and shutil.which("glib-compile-resources"),
                         "Ubuntu's Yaru login theme or glib-compile-resources missing")
    def test_build_holds_everything_and_the_picture(self):
        """Every resource of Ubuntu's theme is kept and Kinobu's picture added."""
        out = Path(tempfile.mkdtemp()) / "theme.gresource"
        self.addCleanup(shutil.rmtree, out.parent)
        login_screen.build(out)
        built = login_screen.resources(out)
        self.assertLessEqual(set(login_screen.resources(login_screen.SOURCE)), set(built))
        self.assertIn(f"/{login_screen.PICTURE}", built)

    def test_stamp_follows_the_build_and_shell(self):
        """The stamp changes with GNOME Shell's version (F: a Shell update rebuilds the theme)."""
        with mock.patch.object(login_screen, "shell_version", return_value="GNOME Shell 50.1"):
            first = login_screen.stamp()
        with mock.patch.object(login_screen, "shell_version", return_value="GNOME Shell 50.2"):
            self.assertNotEqual(first, login_screen.stamp())

    def test_failed_build_falls_back(self):
        """A build that fails removes Kinobu's theme: Ubuntu's comes back."""
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        calls = []
        with mock.patch.object(login_screen, "target", return_value=folder / "gdm-theme.gresource"), \
                mock.patch.object(login_screen, "registered", return_value=True), \
                mock.patch.object(login_screen, "alternatives", side_effect=lambda *a: calls.append(a)), \
                mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual(login_screen.fall_back("test"), 1)
        self.assertEqual(calls[0][0], "--remove")
        self.assertFalse(folder.exists())

    def test_needs_root(self):
        """Changing the system without sudo is refused."""
        if os.geteuid() == 0:
            self.skipTest("running as root")
        with mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual(login_screen.main([]), 1)
            self.assertEqual(boot_splash.main(["--remove"]), 1)


class TestBootSplash(unittest.TestCase):
    """The theme folder is assembled from the version's frames."""

    def test_build(self):
        """The theme file and every frame are copied."""
        out = Path(tempfile.mkdtemp()) / "kinobu"
        self.addCleanup(shutil.rmtree, out.parent)
        boot_splash.build(out)
        self.assertTrue((out / "kinobu.plymouth").is_file())
        self.assertTrue((out / "throbber-0001.png").is_file())
        self.assertEqual(len(boot_splash.stamp()), 65)


    def test_the_order(self):
        """What says that it is done is the last thing, also when it goes: a run that is cut before does it all again."""
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        target, ran, code = folder / "kinobu", [], [0]
        shown = {"--query": lambda: f"Alternative: {target / 'kinobu.plymouth'}\nValue: {target / 'kinobu.plymouth'}\n"}

        def initramfs(argv, **_how):
            """The minute that it takes: what there is on the disk then."""
            ran.append((argv[0], target.is_dir(), (target / "built-from").is_file()))
            return mock.Mock(returncode=code[0])

        def tool(*argv: str) -> int:
            """The command as root, on a folder of nobody's."""
            with mock.patch.object(boot_splash.os, "geteuid", return_value=0), mock.patch.object(boot_splash, "TARGET", target), \
                    mock.patch.object(boot_splash, "THEMES", folder), mock.patch.object(boot_splash, "FILE", target / "kinobu.plymouth"), \
                    mock.patch.object(boot_splash.shutil, "which", return_value="/usr/sbin/x"), \
                    mock.patch.object(boot_splash, "alternatives", lambda *a: mock.Mock(stdout=shown.get(a[0], str)())), \
                    mock.patch.object(boot_splash.subprocess, "run", initramfs), mock.patch("sys.stdout", io.StringIO()):
                return boot_splash.main(list(argv))

        self.assertEqual((tool(), ran.pop()), (0, ("update-initramfs", True, False)))
        self.assertEqual((tool("--if-needed"), ran), (0, []))                                   # nothing to do
        (target / "built-from").unlink()
        self.assertEqual((tool("--if-needed"), len(ran), ran.pop()[0]), (0, 1, "update-initramfs"))
        self.assertEqual((tool("--remove"), ran.pop(), target.exists()), (0, ("update-initramfs", True, True), False))
        code[0] = 1
        self.assertEqual((tool(), ran.pop(), (target / "built-from").exists()), (1, ("update-initramfs", True, False), False))
        self.assertEqual((tool("--remove"), target.exists()), (1, False))


class TestDoBefore(unittest.TestCase):
    """What each action of kinobu-do gives back: the action that undoes it."""

    SAYS = {"get-volume @DEFAULT_AUDIO_SINK@": "Volume: 0.45 [MUTED]", "get-volume @DEFAULT_AUDIO_SOURCE@": "Volume: 1.00",
            "-l -c backlight": "Device 'x' of class 'backlight'", "backlight -m": "x,backlight,30,60%,50",
            "kinobu-theme current": "gruvbox dark dark", "color-scheme": "'default'", "night-light-enabled": "false",
            "show-banners": "false", "radio wifi": "enabled", "bluetoothctl show": "Powered: no",
            "inspect @DEFAULT_AUDIO_SOURCE@": '  * media.class = "Audio/Source"'}

    def did(self, *argv, says=None, works=True):
        """What an action did, with the commands pretended."""
        says = self.SAYS if says is None else says
        found = lambda *cmd: next((v for k, v in says.items() if k in " ".join(cmd)), "")  # noqa: E731
        with mock.patch.object(do, "ok", return_value=works) as ok, mock.patch.object(do, "out", side_effect=found), \
                mock.patch.object(do, "background"), mock.patch.object(do, "need"), \
                mock.patch.object(do, "has_bluetooth", return_value=True), \
                mock.patch.object(do.shutil, "which", return_value="/usr/bin/x"), mock.patch.object(do.time, "sleep"), \
                mock.patch.object(do.subprocess, "run") as self.run_:
            self.run_.return_value = mock.Mock(stdout="done", stderr="", returncode=0 if works else 1)
            did = do.ACTIONS[argv[0]](list(argv[1:]))
        self.ran = [call.args for call in ok.call_args_list]
        return did

    def test_before(self):
        """Each one gives the value that there was, as the action that sets it."""
        theme = ("theme", "gruvbox", "--palette", "dark")
        for argv, before in ((("volume", "up"), ("volume", "45")), (("volume", "unmute"), ("volume", "mute")),
                             (("mic", "mute"), ("mic", "unmute")), (("brightness", "20"), ("brightness", "60")),
                             (("night-light", "on"), ("night-light", "off")), (("dnd", "off"), ("dnd", "on")),
                             (("wifi", "off"), ("wifi", "on")), (("bluetooth", "on"), ("bluetooth", "off")),
                             (("style", "light"), theme), (("theme", "nord"), theme)):
            self.assertEqual(self.did(*argv).before, before, argv)
            self.assertTrue(self.did(*before).text, before)        # and it is an action that is taken

    def test_without_a_theme(self):
        """Dark or light is GNOME's own then."""
        self.assertEqual(self.did("style", "dark", says={**self.SAYS, "kinobu-theme current": "none"}).before, ("style", "light"))

    def test_exact_palette(self):
        """A palette called like a mode is put back as the palette that it is."""
        self.did("theme", "gruvbox", "--palette", "dark")
        self.assertEqual(self.run_.call_args.args[0][1:], ["set", "gruvbox", "--palette", "dark"])
        self.did("theme", "gruvbox", "dark")
        self.assertEqual(self.run_.call_args.args[0][1:], ["set", "gruvbox", "--mode", "dark"])

    def test_not_known(self):
        """Nothing to put back when it cannot be read, when nothing was done, or when there is no way."""
        for argv in (("volume", "40"), ("volume", "mute"), ("dnd", "on"), ("wifi", "off"), ("style", "dark")):
            self.assertEqual(self.did(*argv, says={}).before, (), argv)
        self.assertEqual(self.did("theme", "none-such", works=False).before, ())
        self.assertEqual(self.did("wifi", "off", works=False), do.Did(""))
        for argv in (("media", "next"), ("settings", "sound"), ("seasons",), ("status",)):
            self.assertEqual(self.did(*argv).before, (), argv)

    def test_nobody_answers(self):
        """A command that waits for what is not there is left, and with no adapter Bluetooth is not even asked for."""
        with mock.patch.object(do, "LONGEST", 0.05):
            self.assertEqual(do.out("sleep", "9"), "")
        self.assertFalse(do.ok("sleep", "9", longest=0.05))
        with mock.patch.object(do, "has_bluetooth", return_value=False), mock.patch.object(do, "out", return_value="") as out, \
                mock.patch.object(do, "ok") as ok:
            with self.assertRaises(do.Fail):
                do.bluetooth("on")
            self.assertIn("Bluetooth: not available", do.status().text)
            self.assertNotIn("bluetoothctl", [call.args[0] for call in (*out.call_args_list, *ok.call_args_list)])

    def test_no_microphone(self):
        """With none, PipeWire gives the speakers in its place: they are not muted, nor told as a microphone."""
        speakers = {**self.SAYS, "inspect @DEFAULT_AUDIO_SOURCE@": '  * media.class = "Audio/Sink"'}
        for says in (speakers, {}):
            with mock.patch.object(do.subprocess, "run"), self.assertRaises(do.Fail):
                self.did("mic", "mute", says=says)
            self.assertIn("Microphone: none", self.did("status", says=says).text)
        self.assertIn("Microphone: on", self.did("status").text)

    def test_one_reminder(self):
        """Undoing a reminder takes that one, and nothing but a reminder's name is taken."""
        before = self.did("remind", "5", "-20%", "in", "${SHOP}").before
        argv = self.ran[0]                     # as it was said, though it begins with a dash or has a sign of systemd's
        self.assertEqual((argv[-1], "--expand-environment=no" in argv, '-- "$1" "$2"' in argv[-4]), ("-20% in ${SHOP}", True, True))
        self.did(*before)
        self.assertEqual(self.ran, [("systemctl", "--user", "stop", f"{before[2]}.timer")])
        self.did("remind", "cancel", "pipewire")
        self.assertEqual(self.ran, [("systemctl", "--user", "stop", "kinobu-remind-*.timer")])


class TestNotify(unittest.TestCase):
    """The hooks never fail the agent and say things plainly."""

    def setUp(self):
        """A runtime folder of its own; notices are captured, not sent."""
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        env = {"XDG_RUNTIME_DIR": self.dir, "KINOBU_NOTIFY_SOUND": "false", "LANG": "en_US.UTF-8"}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.sent = []
        quiet = mock.patch.object(notify, "quiet", side_effect=lambda argv, **texts: self.sent.append(
            [*argv, *(f"private {name}={text}" for name, text in texts.items())]))
        quiet.start()
        self.addCleanup(quiet.stop)

    def hook(self, event, data, **env):
        """Run one hook; its printed output."""
        out = io.StringIO()
        with mock.patch.dict(os.environ, env), mock.patch("sys.stdin", io.StringIO(json.dumps(data))), \
                mock.patch("sys.stdout", out):
            self.assertEqual(notify.main(["claude", event]), 0)
        return out.getvalue()

    def test_short_tasks_do_not_notify(self):
        """A task under the minimum ends quietly; a long one notifies once."""
        data = {"session_id": "s1", "cwd": "/home/x/project"}
        self.hook("start", data)
        self.hook("done", data)
        self.assertEqual(self.sent, [])
        self.hook("start", data)
        self.hook("done", {**data, "last_assistant_message": "**Done** all"}, KINOBU_NOTIFY_MIN_SECONDS="0")
        self.assertEqual(len(self.sent), 1)
        argv = self.sent[0]
        self.assertIn("private summary=✅ project", argv)
        self.assertIn("private body=Done all", argv)

    def test_rate_limit_said_plainly(self):
        """A usage limit is said in the desktop language."""
        self.hook("failed", {"session_id": "s2", "error": "rate_limit"})
        self.assertIn(f"private body={notify.t('limit')}", self.sent[0])

    def test_compacted_reminds_context(self):
        """After a compaction the agent is told to read CONTEXT.md again."""
        self.assertIn("CONTEXT.md", self.hook("compacted", {}))

    def test_permission_without_desktop_notifies(self):
        """No display: a notice instead of Gate, and no decision printed (the terminal decides)."""
        env = {k: "" for k in ("WAYLAND_DISPLAY", "DISPLAY")}
        out = self.hook("permission", {"session_id": "s3", "tool_name": "Bash",
                                       "tool_input": {"command": "rm -rf build"}}, **env)
        self.assertEqual(out, "")
        self.assertIn("private body=Bash: rm -rf build", self.sent[0])

    def test_questions_and_plans_are_not_permissions(self):
        """A question or a plan of the agent's opens no Gate, whose "Allow" would not answer it: a notice says it."""
        env = {"WAYLAND_DISPLAY": "wayland-9"}
        question = {"session_id": "s5", "cwd": "/home/x/shop", "tool_name": "AskUserQuestion"}
        with mock.patch.object(notify, "gate", side_effect=AssertionError("Gate opened")):
            for tool_input, said in (({"questions": [{"question": "Which color?"}]}, "Which color?"), ({}, notify.t("idle")),
                                     ({"questions": "?"}, notify.t("idle")), (None, notify.t("idle"))):
                self.assertEqual(self.hook("permission", {**question, "tool_input": tool_input}, **env), "")
                self.assertIn(f"private body={said}", self.sent[-1])
            self.hook("permission", {**question, "tool_name": "ExitPlanMode", "tool_input": {"plan": "1. Look"}}, **env)
            self.assertIn(f"private body={notify.t('plan')}", self.sent[-1])

    def test_private_texts(self):
        """What the person's notices and permissions say never goes in a command line, which every user can read: the window
        gets it, and what that opens does not."""
        code = "from kinobu.tools import notify; import os; print(notify.given()['body'], notify.TEXTS in os.environ)"
        env = {"PYTHONPATH": str(Path(notify.__file__).parents[2])}
        with mock.patch.dict(os.environ, env):
            done = subprocess.run([sys.executable, "-c", code], env=notify.private(body="-ñ\n"), capture_output=True, text=True, check=True)
        self.assertEqual(done.stdout, "-ñ\n False\n")
        with mock.patch.object(notify, "gate", return_value="") as gate, mock.patch.object(notify.time, "sleep"):
            self.hook("permission", {"session_id": "s3", "cwd": "/home/x/secret", "tool_name": "Bash", "tool_input": {"command": "cat diary"}},
                      WAYLAND_DISPLAY="wayland-9")
        self.assertNotIn("diary", " ".join(gate.call_args.args[0]))
        self.assertEqual(gate.call_args.kwargs, {"project": "secret", "detail": "cat diary"})

    def test_gate(self):
        """Gate's answer is the one given; a yes in the terminal closes it, and a session that says nothing does not."""
        def ask(code, *states):
            """What Gate gives back with a window that runs this code, while the session says these states."""
            said = iter(states)
            with mock.patch.object(notify, "session_state", side_effect=lambda _s: next(said, states[-1] if states else "")):
                return notify.gate([sys.executable, "-c", code], "s6", 3)

        self.addCleanup(signal.signal, signal.SIGTERM, signal.getsignal(signal.SIGTERM))
        self.assertEqual(ask("print('allow')"), "allow")
        self.assertEqual(ask("print('deny')"), "deny")
        late = "import time; time.sleep(2.5); print('allow')"
        self.assertEqual(ask(late), "allow")
        self.assertEqual(ask(late, "busy"), "allow")            # not waiting yet: the classifier is still at it
        start = time.monotonic()
        self.assertEqual(ask("import time; time.sleep(30)", "waiting", "busy"), "")
        self.assertLess(time.monotonic() - start, 5)

    def test_session_state(self):
        """Read from Claude Code's own list; anything unexpected is no answer."""
        for out, state in (('[{"sessionId": "a", "status": "idle"}, {"sessionId": "b", "status": "waiting"}]', "waiting"),
                           ('[{"sessionId": "a"}]', ""), ("{}", ""), ("error: unknown command", "")):
            with mock.patch.object(notify.subprocess, "run", return_value=mock.Mock(stdout=out)):
                self.assertEqual(notify.session_state("b"), state, out)
        with mock.patch.object(notify.subprocess, "run", side_effect=OSError):
            self.assertEqual(notify.session_state("b"), "")

    def test_sounds(self):
        """Each event has its own sound, and there are three ways of silencing them."""
        session = {"session_id": "s4", "cwd": "/home/x/project"}
        cases = (("done", {}, "finished"), ("done", {"status": "error"}, "failed"), ("failed", {"error": "overloaded"}, "failed"),
                 ("waiting", {"message": "Which one?"}, "answer"), ("permission", {"tool_name": "Bash"}, "permission"))
        echo = Path(self.dir) / "echo.json"
        env = {"KINOBU_NOTIFY_SOUND": "true", "KINOBU_NOTIFY_MIN_SECONDS": "0", "WAYLAND_DISPLAY": "", "DISPLAY": ""}

        def played(event, data, **settings):
            """The sounds one hook plays."""
            self.sent.clear()
            with mock.patch.object(notify, "ECHO", echo), \
                    mock.patch.object(notify, "setting", side_effect=lambda _s, key: settings.get(key.replace("-", "_"), "true")), \
                    mock.patch.object(notify.shutil, "which", side_effect=lambda name: name == "canberra-gtk-play"):
                self.hook(event, {**session, **data}, **env)
            for mark in Path(self.dir).glob("kinobu-notify/*.done"):
                mark.unlink()
            self.assertEqual(sum("notice" in argv for argv in self.sent), 1, event)     # the notice itself always comes
            return [argv[1] for argv in self.sent if argv[0] == "canberra-gtk-play"]

        for event, data, sound in cases:
            file = notify.SOUNDS / f"agent-{sound}.oga"
            self.assertTrue(file.is_file(), file)
            self.assertEqual(played(event, data), [f"--file={file}"], event)
            self.assertEqual(played(event, data, show_banners="false"), [])
            self.assertEqual(played(event, data, event_sounds="false"), [])
        for text, heard in (('{"agent_sounds": false}', 0), ('{"off": ["usb"], "agent_sounds": true}', 1), ("[]", 1), ("{", 1)):
            echo.write_text(text)
            self.assertEqual(len(played("done", {})), heard, text)

    def test_notice(self):
        """One that replaces the last: what it says may begin with a dash, and an app may have its own picture."""
        from kinobu.apps import notice
        number = Path(self.dir) / "willow.id"
        for written, last in (("", "0"), ("?", "0"), ("7\n", "7")):
            number.write_text(written)
            notify.notice("Willow", "normal", "✅ Willow", "--no", number, "os.kinobu.Voice", "os.kinobu.Voice")
            self.assertIn(f"--replace-id={last}", self.sent[-1])
        bus = mock.Mock()
        bus.call_sync.side_effect = [notice.GLib.Error("not yours"), mock.Mock(unpack=lambda: (9,))]
        with mock.patch.object(notice.Gio, "bus_get_sync", return_value=bus), mock.patch.object(notice.GLib, "MainLoop"), \
                mock.patch.object(notice.GLib, "timeout_add_seconds"), mock.patch.object(notice.GLib, "unix_signal_add"):
            texts = dict(one.removeprefix("private ").split("=", 1) for one in self.sent[-1] if one.startswith("private "))
            with mock.patch.dict(os.environ, notify.private(**texts)):
                notice.main([one for one in self.sent[-1][6:] if not one.startswith("private ")])
        self.assertEqual(number.read_text(), f"9 {os.getpid()}\n")
        name, last, icon, title, body, actions, hints, _wait = bus.call_sync.call_args[0][4].unpack()
        self.assertEqual((name, last, icon, title, body, actions), ("Willow", 0, "os.kinobu.Voice", "✅ Willow", "--no", ["default", ""]))
        self.assertEqual(hints["image-path"], "os.kinobu.Voice")

    def test_take_away(self):
        """The program that gave the last notice is told to close it, and no other; once it has ended, its number is free."""
        file = Path(self.dir) / "a.id"
        self.assertEqual(notify.take_away(file), 0)
        for argument, told in ((f"--id-file={file}", True), ("--id-file=/other", False)):
            with subprocess.Popen([sys.executable, "-c", "import sys; print(flush=True); sys.stdin.read()", argument], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE) as program:
                program.stdout.readline()
                file.write_text(f"7 {program.pid}\n")
                self.assertEqual(notify.take_away(file), 0 if told else 7)
                if told:
                    self.assertEqual(program.wait(5), -signal.SIGTERM)
            self.assertEqual(notify.take_away(file), 7)
        file.write_text("7\n")                 # of a Kinobu before 0.5.2
        self.assertEqual(notify.take_away(file), 7)

    def test_bad_input_never_fails(self):
        """Broken JSON or an unknown event exits 0."""
        out = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO("not json")), mock.patch("sys.stdout", out):
            self.assertEqual(notify.main(["claude", "nonsense"]), 0)

    def test_short(self):
        """Markdown is dropped and long texts cut."""
        self.assertEqual(notify.short("[link](http://x) `code`"), "link code")
        self.assertEqual(len(notify.short("a" * 500)), 180)


if __name__ == "__main__":
    unittest.main()
