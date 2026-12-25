"""One thing put back as it was before Kinobu (undo.py, specs/remove/ AC5, AC6, AC7, AC14)."""

import json
import unittest
from unittest import mock

from kinobu import undo
from kinobu.blocks import desktop, own, shell
from kinobu.engine.step import REMOVE, REMOVE_USER
from kinobu.errors import KinobuError
from kinobu.system.ledger import Item
from tests.unit.fake import HOME, Machine

ENABLED = desktop.EXTENSION_KEYS[0]
PICTURE = "/org/gnome/desktop/background/picture-uri"
BEGIN, END = "# >>> kinobu >>>", "# <<< kinobu <<<"


class UndoTest(unittest.TestCase):
    """A computer whose list is open."""

    def setUp(self):
        """An empty home and the mode of a removal."""
        self.m = Machine(mode=REMOVE)
        self.addCleanup(self.m.close)
        self.files, self.dconf, self.ledger = self.m.sys.files, self.m.sys.dconf, self.m.sys.ledger
        self.ledger.open(self.m.paths, "0.5.0", writing=True)

    def back(self, *kinds: str) -> list[str]:
        """Undo what is in the list as a removal does; why the ones that stayed did."""
        reasons = []
        for item in undo.ordered(self.ledger.items(*kinds)):
            why = undo.stays(self.m.ctx, item)
            if why:
                reasons.append(why)
            else:
                undo.undo(self.m.ctx, item)
            self.ledger.drop(item)
        self.assertEqual(self.ledger.items(*kinds), [])
        return reasons


class TestFiles(UndoTest):
    """Files, folders, links, blocks and JSON files."""

    def test_file_and_its_folders(self):
        """The file goes, with the folders made for it; a folder with something else stays."""
        self.m.write(f"{HOME}/.config/mine", "x")
        self.files.put_user(f"{HOME}/.config/a/b/one", "1")
        self.files.put_user(f"{HOME}/.config/a/two", "2")
        self.assertEqual(self.back(), [])
        self.assertEqual(self.files.listdir(f"{HOME}/.config"), ["mine"])

    def test_changed_or_older_file(self):
        """A file the person changed stays, and so does one from before Kinobu."""
        self.files.put_user(f"{HOME}/.config/one", "1")
        self.m.write(f"{HOME}/.config/one", "mine")
        self.m.write(f"{HOME}/.config/two", "old")
        self.files.put_user(f"{HOME}/.config/two", "new")
        self.assertEqual(sorted(self.back()), [undo.OLDER, undo.CHANGED])
        self.assertEqual(self.files.read_text(f"{HOME}/.config/one"), "mine")

    def test_link(self):
        """A link goes; one that points somewhere else now stays."""
        self.files.link_user("/a", f"{HOME}/.x/one")
        self.files.link_user("/a", f"{HOME}/.x/two")
        self.m.real(f"{HOME}/.x/two").unlink()
        self.m.real(f"{HOME}/.x/two").symlink_to("/mine")
        self.assertEqual(self.back(), [undo.CHANGED])
        self.assertEqual(self.files.listdir(f"{HOME}/.x"), ["two"])

    def test_tree(self):
        """A folder of Kinobu's goes; one that was there stays."""
        self.m.write("/opt/java/new/x", "")
        self.m.write("/opt/java/old/x", "")
        self.ledger.record("tree", "/opt/java/new", user=False, there=False, made="/opt/java")
        self.ledger.record("tree", "/opt/java/old", user=False, there=True, made="")
        self.assertEqual(self.back(), [undo.OLDER])
        self.assertEqual(self.files.listdir("/opt/java"), ["old"])

    def test_theirs_in_a_folder_of_kinobus(self):
        """Oh My Bash with something of the person's in its custom/, or a font of theirs next to the terminal's: it stays whole."""
        bash, font = f"{HOME}/.oh-my-bash", f"{HOME}/{shell.FONT_FOLDER}"
        for theirs, said, code in ((False, "", 0), (True, "!! custom/aliases/mine.aliases.sh\n", 0), (True, "", 128)):
            self.m.write(f"{bash}/oh-my-bash.sh", "x")
            self.m.write(f"{font}/UbuntuSansMonoNerdFontMono-Bold.ttf", "x")
            self.m.sys.proc.on("git", "-C", bash, "status", out=said, code=code)           # 128: git cannot say it
            if theirs:
                self.m.write(f"{font}/Mine.ttf", "x")
            for path in (bash, font):
                self.ledger.record("tree", path, user=True, there=False, made="")
            self.assertEqual(self.back(), [undo.THEIRS] * 2 if theirs else [])
            self.assertEqual([self.files.exists(path) for path in (bash, font)], [theirs] * 2)

    def test_folders_made_for_it(self):
        """A person's thing takes no folder that they could not remove themselves, nor follows a link of theirs."""
        for path in ("/srv/roots/inside", f"{HOME}/.x"):
            self.m.real(path).mkdir(parents=True)
        self.m.real(f"{HOME}/.x/way").symlink_to(self.m.real("/srv/roots/inside"))
        with mock.patch.object(self.files, "writable", return_value=False), mock.patch.object(self.files, "_sys") as sudo:
            self.files.prune_made(f"{HOME}/.x/way/file", f"{HOME}/.x", user=True)
            self.files.prune_made("/srv/roots/inside/file", "/srv/roots/inside", user=True)
            sudo.assert_not_called()
            self.files.prune_made("/srv/roots/inside/file", "/srv/roots/inside", user=False)
            sudo.assert_called_once()

    def test_block(self):
        """~/.bashrc is byte for byte the one from before, with what the person wrote after the block."""
        path, before = f"{HOME}/.bashrc", "alias a=b\n\n\nexport X=1\n"
        self.m.write(path, before)
        self.files.block(path, BEGIN, END, "kinobu")
        self.files.p(path).write_text(self.files.read_text(path) + "\n# mine, no line end")
        self.assertEqual(self.back(), [])
        self.assertEqual(self.files.read_text(path), before + "\n# mine, no line end")
        self.assertFalse(self.files.exists(f"{path}.kinobu.bak"))

    def test_block_of_a_new_file(self):
        """A file Kinobu made goes when nothing else is in it."""
        self.files.block(f"{HOME}/.claude/CLAUDE.md", BEGIN, END, "kinobu")
        self.assertEqual(self.back(), [])
        self.assertFalse(self.files.exists(f"{HOME}/.claude"))

    def test_java_stays(self):
        """With a Java that stays, ~/.bashrc keeps the lines that make it work."""
        path = f"{HOME}/.bashrc"
        self.m.write("/opt/java/graalvm-jdk-25/bin/java", "")
        for chosen, mode, stays in ((set(), REMOVE, True), ({"java"}, REMOVE, False), ({"java"}, REMOVE_USER, True)):
            self.m.write(path, "mine\n")
            self.m.ctx.chosen, self.m.ctx.mode = chosen, mode
            self.files.block(path, BEGIN, END, "kinobu")
            self.back()
            self.assertEqual("export JAVA_HOME=/opt/java/graalvm-jdk-25\n" in self.files.read_text(path), stays)
            self.assertNotIn("kinobu", self.files.read_text(path))
        self.m.ctx.chosen = set()
        for name in ("25.0.9", "25.0.10", "25.0.11.new", "25.0.10.old"):
            self.m.write(f"/opt/java/graalvm-jdk-{name}/bin/java", "")
        self.assertIn("JAVA_HOME=/opt/java/graalvm-jdk-25.0.10\n", undo.java_lines(self.m.ctx))

    def test_json(self):
        """Kinobu's keys go or come back, names with dots too; the person's and what they changed stay."""
        path = f"{HOME}/.claude/settings.json"
        before = {"model": "x", "terminal.integrated.fontFamily": "Mono", "hooks": {"Stop": [{"mine": 1}]}}
        ours = {"hooks": [{"type": "command", "command": "/usr/local/bin/kinobu-notify claude stop"}]}
        self.m.write(path, json.dumps(before))

        def change(data: dict) -> dict:
            """What a block does."""
            data["terminal.integrated.fontFamily"] = "Kinobu"
            data["statusLine"] = {"type": "command"}
            data["theme"] = "kinobu"
            data["hooks"]["Stop"].append(ours)
            data["hooks"]["Start"] = [ours]
            return data

        self.files.edit_json(path, change)
        now = json.loads(self.files.read_text(path))
        now["theme"] = "mine"
        self.m.write(path, json.dumps(now))
        self.assertEqual(self.back(), [])
        self.assertEqual(json.loads(self.files.read_text(path)), {**before, "theme": "mine"})

    def test_hooks(self):
        """Kinobu's go wherever the person has them now, and with what they changed in them: one that stays would call a command
        that is gone at each message. Theirs stay, also in a group of Kinobu's."""
        path, theirs = f"{HOME}/.claude/settings.json", {"type": "command", "command": "~/bin/mine"}
        ours = {"type": "command", "command": "/usr/local/bin/kinobu-notify claude start", "timeout": 5}
        self.files.edit_json(path, lambda d: {"hooks": {"Stop": [{"hooks": [ours]}], "Start": [{"matcher": "x", "hooks": [ours]}]}})
        for now, left in (({"Stop": [{"hooks": [{**ours, "timeout": 60}]}]}, {}),
                          ({"Stop": [{"hooks": [ours, theirs]}], "End": [{"hooks": [ours]}]}, {"hooks": {"Stop": [{"hooks": [theirs]}]}}),
                          ({"Stop": [{"hooks": []}, "odd"], "End": "odd"}, {"hooks": {"Stop": [{"hooks": []}, "odd"]}}), (["odd"], {})):
            self.m.write(path, json.dumps({"hooks": now, "model": "x"}))
            undo.undo(self.m.ctx, self.ledger.items("json")[0])
            self.assertEqual(json.loads(self.files.read_text(path)), {**left, "model": "x"})

    def test_json_made_by_kinobu(self):
        """A file that was not there goes; one with comments now is left, with what to do."""
        path = f"{HOME}/.config/x/settings.json"
        self.files.edit_json(path, lambda d: {"a": {"b": 1}})
        self.back()
        self.assertFalse(self.files.exists(f"{HOME}/.config"))
        self.files.edit_json(path, lambda d: {"a": 1})
        self.m.write(path, '{"a": 1} // mine')
        self.assertEqual(self.back(), ["it has comments: take out a by hand"])

    def test_paths_refused(self):
        """A damaged list deletes nothing that is not Kinobu's."""
        self.m.write(f"{HOME}/.config/mine", "x")
        for name in ("/", "/usr", "/etc/passwd/..", "/etc/passwd", "/usr/local/bin", "/usr/lib/x/y", "/home/other/x"):
            self.ledger.lists["system"] = {("tree", name): Item("tree", name, "", "")}
            self.assertEqual(undo.stays(self.m.ctx, self.ledger.items()[0]), undo.ELSEWHERE, name)
            with self.assertRaises(KinobuError, msg=name):
                undo.undo(self.m.ctx, self.ledger.items()[0])
        self.ledger.lists["system"] = {}
        for kind, name in (("tree", HOME), ("tree", "/home/other/x"), ("tree", f"{HOME}/../other/x"), ("file", "/etc/apt/x"),
                           ("tree", f"{HOME}/a/../.."), ("file", f"{HOME}/.config"), ("block", "/etc/apt/x")):
            self.ledger.lists["user"] = {(kind, name): Item(kind, name, "", "", data={"begin": BEGIN, "end": END})}
            self.assertEqual(undo.stays(self.m.ctx, self.ledger.items()[0]), undo.ELSEWHERE, name)
            with self.assertRaises(KinobuError, msg=name):
                undo.undo(self.m.ctx, self.ledger.items()[0])
        self.assertTrue(self.files.exists(f"{HOME}/.config/mine"))


class TestSettings(UndoTest):
    """GNOME's settings, rule by rule."""

    def test_back_or_unset(self):
        """The value from before, or none; what the person changed afterwards stays."""
        self.dconf.db = {"/a/b": "1"}
        for key in ("/a/b", "/a/c", "/a/d"):
            self.dconf.write(key, "2")
        self.dconf.db["/a/d"] = "3"
        self.assertEqual(self.back(), [undo.CHANGED])
        self.assertEqual(self.dconf.db, {"/a/b": "1", "/a/d": "3"})

    def test_shared_lists(self):
        """Kinobu's leave the list, the person's stay in their order; an empty one that was unset goes."""
        self.m.ctx.chosen = {"extensions"}
        keys = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings"
        self.dconf.db = {ENABLED: "['mine', 'ubuntu']"}
        self.dconf.write(ENABLED, "['mine', 'caffeine']")
        self.dconf.db[ENABLED] = "['later', 'mine', 'caffeine']"
        self.dconf.write(keys, f"['{keys}/kinobu-0/']")
        self.dconf.write(f"{keys}/kinobu-0/name", "'x'")
        self.dconf.db[f"{keys}/kinobu-0/binding"] = "'changed'"
        self.assertEqual(self.back(), [])
        self.assertEqual(self.dconf.db, {ENABLED: "['later', 'mine', 'ubuntu']"})

    def test_extensions_stay(self):
        """Only Kinobu's own extension leaves the list, and extensions stay allowed."""
        switch = desktop.EXTENSION_KEYS[2]
        self.dconf.db = {switch: "true"}
        self.dconf.write(switch, "false")
        self.dconf.write(ENABLED, "['caffeine', 'shell@kinobu.os']")
        self.back()
        self.assertEqual(self.dconf.db, {switch: "false", ENABLED: "['caffeine']"})

    def test_ubuntus_extensions_come_back(self):
        """The ones Kinobu turned off are on again, also when the extensions stay."""
        off, themes = desktop.OFF_EXTENSIONS, own.USER_THEMES
        self.dconf.db = {ENABLED: f"['mine', '{themes}']"}
        self.dconf.write(ENABLED, "['mine', 'caffeine', 'shell@kinobu.os']")
        self.dconf.write(own.DISABLED, f"['{off[0]}', '{off[1]}']")
        self.back()
        self.assertEqual(self.dconf.db, {ENABLED: f"['mine', 'caffeine', '{themes}']"})

    def test_folder_of_the_app_grid(self):
        """The Settings folder goes when Kinobu added it, not when it was the person's."""
        key = f"{desktop.FOLDERS}/Settings/name"
        self.dconf.db = {desktop.CHILDREN: "['System']"}
        self.dconf.write(key, "'x'")
        self.dconf.write(desktop.CHILDREN, "['System', 'Settings']")
        self.back()
        self.assertEqual(self.dconf.db, {desktop.CHILDREN: "['System']"})
        self.dconf.db = {desktop.CHILDREN: "['Settings']", key: "'mine'"}
        self.dconf.write(key, "'x'")
        self.back()
        self.assertEqual(self.dconf.db[key], "'mine'")

    def test_look(self):
        """The look goes back whole, also when it was changed in Grove; a picture of the person's own stays."""
        ours = f"file://{self.m.paths.user_data}/wallpapers/a%20b.jpg"
        kept = (str(self.m.paths.user_data / "wallpapers/a b.jpg"),)
        for now, keep, stays in ((ours, (), False), (ours, kept, True), (f"file://{HOME}/Pictures/a.jpg", (), True)):
            self.dconf.db = {PICTURE: f"'{now}'"}
            self.m.ctx.kept = keep
            self.ledger.record("setting", PICTURE, user=True, look=True, was="'file:///u.png'")
            self.assertEqual(self.back(), [])
            self.assertEqual(self.dconf.db[PICTURE], f"'{now}'" if stays else "'file:///u.png'")


class TestTheRest(UndoTest):
    """Services, groups, choices, tools and extensions."""

    def units(self, state: str) -> list[list[str]]:
        """What is run for a service with this state now."""
        self.m.sys.proc.calls.clear()
        self.m.sys.proc.rules.clear()
        self.m.sys.proc.on("systemctl", "is-enabled", out=state)
        self.m.sys.proc.on("systemctl", "--user", "is-enabled", out=state)
        self.reasons = self.back()
        return [argv[1:] for argv in self.m.sys.proc.ran("systemctl") if "is-enabled" not in argv]

    def test_units(self):
        """Turned on → off; masked → unmasked and started when it was on; changed since → left."""
        self.ledger.record("unit", "user:ydotool.service", user=True, was="disabled", now="enabled")
        self.assertEqual(self.units("enabled"), [["--user", "disable", "--now", "ydotool.service"]])
        self.ledger.record("unit", "system:x.service", user=False, was="enabled", now="masked")
        self.assertEqual(self.units("masked"), [["unmask", "x.service"], ["start", "x.service"]])
        self.ledger.record("unit", "system:x.service", user=False, was="enabled", now="disabled")
        self.assertEqual(self.units("disabled"), [["enable", "x.service"]])
        self.ledger.record("unit", "system:x.service", user=False, was="enabled", now="disabled")
        self.assertEqual(self.units("masked"), [])
        self.assertEqual(self.reasons, [undo.CHANGED])

    def test_group(self):
        """The user leaves the group."""
        self.ledger.record("group", "tester:adm", user=False)
        self.back()
        self.assertEqual(self.m.sys.proc.ran("gpasswd"), [["gpasswd", "-d", "tester", "adm"]])

    def test_programs_of_32_bits(self):
        """They stop being allowed, but not with one there, nor when it may have been so before Kinobu; already so, nothing is done."""
        apt, proc = self.m.sys.apt, self.m.sys.proc
        for sure, there, allowed, reasons, done in ((True, "", True, [], 1), (True, "wine32:i386", True, [undo.IN_USE], 0), (True, "libgl1:i386", True, [], 1),
                                                    (False, "", True, [undo.MAY_BE_OLDER], 0), (True, "", False, [], 0)):
            with self.subTest(sure=sure, there=there, allowed=allowed):
                proc.calls.clear()
                apt.foreign, apt.pkgs = {"i386"} if allowed else set(), {"libgl1": "1", **({there: "1"} if there else {})}
                apt.automatic = {there}
                self.ledger.record("arch", "i386", user=False, program="steam").sure = sure
                self.assertEqual((self.back(), len(proc.ran("dpkg", "--remove-architecture"))), (reasons, done))
                self.assertEqual((apt.foreign, there in apt.pkgs), ({"i386"} if allowed and not done else set(), bool(there) and not done))

    def test_choices(self):
        """The browser and npm's folder go back, unless the person chose another."""
        self.m.sys.proc.on("xdg-settings", "get", out="chrome.desktop\n")
        self.m.write(f"{HOME}/.npmrc", "prefix=/k\n")
        self.ledger.record("choice", "browser", user=True, was="firefox.desktop", now="chrome.desktop")
        self.ledger.record("choice", "npm-prefix", user=True, was="", now="/k")
        self.assertEqual(self.back(), [])
        self.assertEqual(self.m.sys.proc.ran("xdg-settings", "set"), [["xdg-settings", "set", "default-web-browser",
                                                                       "firefox.desktop"]])
        self.assertEqual(self.m.sys.proc.ran("npm"), [["npm", "config", "delete", "prefix"]])
        self.ledger.record("choice", "browser", user=True, was="firefox.desktop", now="helium.desktop")
        self.assertEqual(self.back(), [undo.CHANGED])

    def test_tools(self):
        """Claude Code goes without the person's conversations; Ollama with its service and user."""
        for path in (".local/bin/claude", ".local/share/claude/x", ".claude/projects/x"):
            self.m.write(f"{HOME}/{path}", "")
        self.m.write("/usr/share/ollama/x", "")
        self.ledger.record("tool", "claude", user=True)
        self.ledger.record("tool", "ollama", user=False)
        self.back()
        self.assertFalse(self.files.exists(f"{HOME}/.local/bin/claude") or self.files.exists(f"{HOME}/.local/share/claude"))
        self.assertTrue(self.files.exists(f"{HOME}/.claude/projects/x"))
        self.assertFalse(self.files.exists("/usr/share/ollama"))
        self.assertEqual(self.m.sys.proc.ran("userdel"), [["userdel", "ollama"]])

    def test_extension(self):
        """Its folder goes, what it kept and an update of it that waits for the next login; a name with a path in it does nothing."""
        self.m.write(f"{HOME}/.local/share/gnome-shell/extensions/a@b/x", "")
        for name in ("a@b", "theirs@c"):
            self.m.write(f"{HOME}/.local/share/gnome-shell/extension-updates/{name}/x", "")
            self.m.write(f"{HOME}/.cache/{name}/registry.txt", "")
        self.ledger.record("extension", "a@b", user=True)
        self.ledger.record("extension", "../../../.config", user=True)
        self.ledger.record("extension", "..", user=True)
        self.back()
        self.assertEqual(self.files.listdir(f"{HOME}/.local/share/gnome-shell/extensions"), [])
        for folder in (".local/share/gnome-shell/extension-updates", ".cache"):
            self.assertEqual(self.files.listdir(f"{HOME}/{folder}"), ["theirs@c"])

    def test_only_dropped(self):
        """What Ubuntu lost and the drivers leave the list, and nothing is done."""
        self.ledger.record("gone", "sssd", user=False)
        self.ledger.record("driver", "nvidia", user=False)
        self.assertEqual(self.back(), [])
        self.assertEqual(self.m.sys.proc.calls, [])


if __name__ == "__main__":
    unittest.main()
