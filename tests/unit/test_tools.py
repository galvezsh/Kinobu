"""The system tools: login screen, boot splash, the agents' notifier."""

import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from kinobu.tools import boot_splash, login_screen, notify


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
        quiet = mock.patch.object(notify, "quiet", side_effect=self.sent.append)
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
        self.assertIn("✅ project", argv)
        self.assertIn("Done all", argv)

    def test_rate_limit_said_plainly(self):
        """A usage limit is said in the desktop language."""
        self.hook("failed", {"session_id": "s2", "error": "rate_limit"})
        self.assertIn(notify.t("limit"), self.sent[0])

    def test_compacted_reminds_context(self):
        """After a compaction the agent is told to read CONTEXT.md again."""
        self.assertIn("CONTEXT.md", self.hook("compacted", {}))

    def test_permission_without_desktop_notifies(self):
        """No display: a notice instead of Gate, and no decision printed (the terminal decides)."""
        env = {k: "" for k in ("WAYLAND_DISPLAY", "DISPLAY")}
        out = self.hook("permission", {"session_id": "s3", "tool_name": "Bash",
                                       "tool_input": {"command": "rm -rf build"}}, **env)
        self.assertEqual(out, "")
        self.assertIn("Bash: rm -rf build", self.sent[0])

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
