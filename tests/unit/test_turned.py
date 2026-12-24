"""What no other test would notice if it were turned round (found by changing the code piece by piece, 2026-12-24): what is root's and
what is the person's, what goes last, what is left alone, in the parts that put the computer back as it was."""

import hashlib
import json
import os
import shutil
import stat
import subprocess
from pathlib import Path
from unittest import mock

from kinobu import adopt, ollama, removal, selfupdate, undo
from kinobu.blocks import context, desktop, own, shell
from kinobu.engine.step import REMOVE_USER
from kinobu.errors import E_COMMAND, E_NOT_INSTALLED, E_SIGNATURE
from kinobu.system import apt, files
from kinobu.system.dconf import Dconf
from kinobu.system.ledger import SYSTEM, USER, Item
from kinobu.system.net import Net, Release
from tests.unit.fake import HOME
from tests.unit.test_seldom import Seldom

PICTURE = "/org/gnome/desktop/background/picture-uri"


class TestUndo(Seldom):
    """One thing put back."""

    def item(self, kind: str, name: str, user: bool = True, **data) -> Item:
        """One of the list."""
        return self.m.sys.ledger.record(kind, name, user=user, **data)

    def test_the_order(self):
        """The last one first, and the lists shared with the person at the end, after what they name."""
        shared = desktop.EXTENSION_KEYS[0]
        items = [self.item("file", f"{HOME}/a"), self.item("setting", "/x/y"), self.item("extension", "a@b"), self.item("setting", shared, added=[])]
        self.assertEqual([item.name for item in undo.ordered(items)], ["a@b", "/x/y", f"{HOME}/a", shared])

    def test_whose_it_is(self):
        """What is of the whole computer goes as root, and what is the person's as the person; the folders made for it, the same."""
        for user, name in ((True, f"{HOME}/.config/a/one"), (False, "/etc/a/one")):
            for out in (False, True):
                item = self.item("file", name, user=user, made="/x")
                item = item.taken_out() if out else item
                self.m.sys.ledger.lists[USER if user else SYSTEM][(item.kind, item.name)] = item
                with mock.patch.object(self.files, "remove") as system, mock.patch.object(self.files, "remove_user") as person, \
                        mock.patch.object(self.files, "prune_made") as folders:
                    undo.PUT_BACK[item.kind](self.ctx, item)
                self.assertEqual((system.called, person.called), (not out and not user, not out and user))
                self.assertEqual(folders.call_args.kwargs, {"user": user})

    def test_only_inside_kinobus_places(self):
        """Not a folder of the prefix itself, nor what is outside the places Kinobu writes to."""
        prefix = self.m.paths.prefix
        for name, fine in ((f"{prefix}/share/kinobu", True), (f"{prefix}/share", False), ("/etc/a/one", True), ("/usr/lib/a/one", False), (f"{prefix}/share/../x", False)):
            self.assertEqual(undo.in_place(self.ctx, Item("tree", name)), fine, name)

    def test_the_settings_folder(self):
        """GNOME's folder of apps is Kinobu's to undo only when Kinobu added it."""
        for added, ours in ((["Settings"], True), (["Other"], False)):
            self.m.sys.ledger.lists[USER].clear()
            self.item("setting", desktop.CHILDREN, added=added)
            self.assertEqual(undo.in_settings_folder(self.ctx, f"{undo.SETTINGS_FOLDER}name"), ours)
            self.assertFalse(undo.in_settings_folder(self.ctx, "/org/gnome/other"))

    def test_whose_picture(self):
        """Only a wallpaper can be the person's own picture, and with none there is none."""
        self.m.sys.dconf.db[PICTURE] = "''"
        self.assertFalse(undo.own_picture(self.ctx, PICTURE))
        self.m.sys.dconf.db["/org/gnome/desktop/interface/icon-theme"] = "'/theirs'"
        self.assertFalse(undo.own_picture(self.ctx, "/org/gnome/desktop/interface/icon-theme"))
        self.m.sys.dconf.db[PICTURE] = f"'file://{HOME}/mine.png'"
        self.assertTrue(undo.own_picture(self.ctx, PICTURE))

    def test_a_service_that_was_off(self):
        """One that Kinobu left as it was is not turned on; one of the whole computer is only turned off for the next start."""
        for was, now, asked in (("disabled", "disabled", []), ("static", "masked", [["unmask", "x.service"]]), ("disabled", "enabled", [["disable", "x.service"]])):
            self.proc.calls.clear()
            self.proc.on("systemctl", "is-enabled", out=f"{now}\n")
            undo.undo_unit(self.ctx, self.item("unit", "system:x.service", user=False, was=was, now=now))
            self.assertEqual([argv[1:] for argv in self.proc.ran("systemctl") if "is-enabled" not in argv], asked)
            self.m.sys.ledger.lists[SYSTEM].clear()

    def test_a_choice(self):
        """There is always a browser: with none before, that one stays."""
        for name, now, was, chosen in (("browser", "a", "", []), ("browser", "a", "b", [("browser", "b")]), ("npm-prefix", "a", "", [("npm-prefix", "")]), ("browser", "other", "b", [])):
            with mock.patch.object(self.m.sys, "choice", return_value="a"), mock.patch.object(self.m.sys, "choose") as choose:
                undo.undo_choice(self.ctx, Item("choice", name, data={"now": now, "was": was}))
            self.assertEqual([call.args for call in choose.call_args_list], chosen)

    def test_a_tool(self):
        """Ollama's service, its user and its group go as root; and the folder that was made for uv's note, when it is empty."""
        undo.undo_tool(self.ctx, self.item("tool", "ollama", user=False))
        self.assertEqual([root for _argv, root in self.proc.calls], [True] * 3)
        receipt = f"{HOME}/{undo.ai.UV_RECEIPT}"
        self.m.write(receipt, "{}")
        undo.undo_tool(self.ctx, self.item("tool", "uv"))
        self.assertFalse(self.files.exists(os.path.dirname(receipt)))
        self.assertTrue(self.files.exists(f"{HOME}/.config"))


class TestTheList(Seldom):
    """What is written down, and what is not."""

    def test_quiet(self):
        """What is put back is no new change; after it, they are written down again."""
        ledger = self.m.sys.ledger
        with ledger.quiet():
            self.files.put_user(f"{HOME}/a/one", "1")
        self.assertEqual(ledger.items(), [])
        self.files.put_user(f"{HOME}/a/two", "2")
        self.assertEqual([item.name for item in ledger.items()], [f"{HOME}/a/two"])

    def test_forgotten(self):
        """A list goes from the disk by whose it is, and only in a run that writes."""
        ledger = self.m.sys.ledger
        for writing in (True, False):
            for part, root in ((SYSTEM, True), (USER, False)):
                ledger.writing = writing
                with mock.patch.object(self.files, "remove") as system, mock.patch.object(self.files, "remove_user") as person:
                    ledger.forget(part)
                self.assertEqual((system.called, person.called), (writing and root, writing and not root))

    def test_a_list_that_cannot_be_read(self):
        """It is kept beside the new one, once; and opened again, nothing is remembered of the time before."""
        ledger, path = self.m.sys.ledger, self.m.paths.user_list
        self.m.write(str(path), "half of i")
        ledger.open(self.m.paths, "1.0", writing=True)
        self.assertEqual(ledger.broken, {USER})
        ledger.record("file", f"{HOME}/ñ", user=True)
        with mock.patch.object(self.files, "set_aside", wraps=self.files.set_aside) as aside:
            ledger.save()
            ledger.record("file", f"{HOME}/b", user=True)
            ledger.save()
        kept = [call for call in aside.call_args_list if str(call.args[1]).endswith(".broken")]
        self.assertEqual([call.kwargs for call in kept], [{"user": True}])
        self.assertEqual(self.files.read_text(f"{path}.broken"), "half of i")
        self.assertIn(f"{HOME}/ñ", self.files.read_text(path))           # a person can read it
        ledger.forgotten, ledger.broken, ledger.cut = {USER}, {USER}, {USER: "x"}
        ledger.open(self.m.paths, "1.0", writing=True)
        self.assertEqual((ledger.forgotten, ledger.broken, ledger.cut), (set(), set(), {}))

    def test_nothing_to_write(self):
        """A computer with nothing of Kinobu's gets no list; one with a run under way does, so that a cut is known."""
        ledger, path = self.m.sys.ledger, self.m.paths.user_list
        ledger.save()
        self.assertFalse(self.files.exists(path))
        ledger.begin("now")
        self.assertIn('"running": "now"', self.files.read_text(path))


class TestRebuilt(Seldom):
    """The list made again from what there is."""

    def found(self, look, *args) -> dict[tuple[str, str], dict]:
        """What a part of adopt.py adds."""
        added = {}
        look(self.ctx, lambda kind, name, **data: added.update({(kind, str(name)): data}), *args)
        return added

    def test_opened(self):
        """What was found is on the disk at once, with the version that set it up."""
        self.proc.on("systemctl", out="disabled\n", code=1)
        self.m.write(str(self.m.paths.user_version), "0.4.0\n")
        self.m.write(f"{HOME}/.bashrc", f"{shell.BEGIN}\nx\n{shell.END}\n")
        self.assertEqual(adopt.open_list(self.ctx, True), {USER})
        written = json.loads(self.files.read_text(self.m.paths.user_list))["items"]
        self.assertEqual([(one["kind"], one["version"], one["created"]) for one in written if one["kind"] == "block"], [("block", "0.4.0", True)])

    def test_what_is_truer(self):
        """Of an item that was known, only what is shared with the person is completed, when both say it."""
        for old, new, after in (({"added": ["a"]}, {"added": ["b"]}, {"added": ["a", "b"]}), ({"was": "1"}, {"added": ["b"]}, {"was": "1"}), ({"taken": ["a"]}, {}, {"taken": ["a"]})):
            there = {("setting", "x"): Item("setting", "x", data=dict(old))}
            adopt.complete(there, {("setting", "x"): Item("setting", "x", data=new)})
            self.assertEqual(there[("setting", "x")].data, after)

    def test_there_again(self):
        """What somebody took out and put back is not out any more; what is still out stays so."""
        gone = adopt.gone(self.ctx)
        out = Item("file", f"{HOME}/one").taken_out()
        self.assertFalse(gone(out))
        self.m.write(f"{HOME}/one", "")
        self.assertTrue(gone(out))

    def test_the_browser(self):
        """One that nobody can name now is not known to be another; npm's folder is."""
        for name, now, out in (("browser", "", False), ("browser", "b", True), ("browser", "a", False), ("npm-prefix", "", True)):
            with mock.patch.object(self.m.sys, "choice", return_value=now):
                self.assertEqual(adopt.gone(self.ctx)(Item("choice", name, data={"now": "a"})), out, (name, now))

    def test_the_agents_settings(self):
        """The two that come with the hooks are Kinobu's only when the hooks are there; the person's own hooks never are."""
        settings, ours, theirs = context.AGENTS["claude"][3], {"hooks": [{"command": "/usr/local/bin/kinobu-notify claude done"}]}, {"hooks": [{"command": "mine"}]}
        self.m.write(f"{HOME}/{settings}", json.dumps({"verbose": False, "outputStyle": "Concise", "hooks": {"Stop": [theirs]}}))
        self.assertEqual(self.found(adopt.user_json), {})
        self.m.write(f"{HOME}/{settings}", json.dumps({"verbose": True, "outputStyle": "Concise", "hooks": {"Stop": [theirs, ours, "odd"]}}))
        self.assertEqual(self.found(adopt.user_json)[("json", f"{HOME}/{settings}")],
                         {"created": True, "keys": {"hooks.Stop": {"added": [ours], "taken": []}, "outputStyle": {"was": None, "now": "Concise"}}})

    def test_what_may_have_been_there(self):
        """A tool may be from before Kinobu: it is not sure. The browser is the one that is in use."""
        self.proc.on("systemctl", out="disabled\n", code=1)
        with mock.patch.object(adopt.ai, "has", lambda _ctx, tool: tool == "uv"):
            self.assertEqual(self.found(adopt.user_programs), {("tool", "uv"): {"sure": False, "program": "uv"}})
        software, launcher = adopt.catalogue.BROWSERS[0]
        with mock.patch.object(self.m.sys, "choice", lambda what: launcher if what == "browser" else ""):
            self.assertEqual(self.found(adopt.user_choices)[("choice", "browser")], {"program": software, "was": "firefox_firefox.desktop", "now": launcher})
        with mock.patch.object(self.m.sys, "choice", return_value="mine.desktop"):
            self.assertEqual(self.found(adopt.user_choices), {})

    def test_settings(self):
        """What went from a list is Kinobu's doing only in the one of the extensions that are off; Geary's belongs to Geary."""
        ding = desktop.OFF_EXTENSIONS[0]
        before = {own.DISABLED: f"['{ding}', 'mine@x']", desktop.EXTENSION_KEYS[0]: f"['{ding}']"}
        self.m.sys.dconf.db.update({own.DISABLED: "['theirs@x']", desktop.EXTENSION_KEYS[0]: "@as []", desktop.GEARY_KEY: "true"})
        with mock.patch.object(adopt, "settings_before", return_value=before):
            found = self.found(adopt.user_settings, "")
        self.assertEqual(found[("setting", own.DISABLED)]["taken"], [ding])
        self.assertNotIn(("setting", desktop.EXTENSION_KEYS[0]), found)
        self.assertEqual({data["program"] for (_, name), data in found.items() if name == desktop.GEARY_KEY}, {"geary"})


class TestApt(Seldom):
    """APT as it is, with the commands' answers made up."""

    def setUp(self):
        """The real one."""
        super().setUp()
        self.apt = apt.Apt(self.proc, self.files, self.m.sys.net, sleep=lambda _s: None)

    def test_who_is_waited_for(self):
        """Before each thing that is asked of APT, whoever is using it ends, and what was cut is finished."""
        note = self.m.paths.removing
        for act in (lambda: self.apt.get("update"), lambda: self.apt.that_fit(["a"]), self.apt.settle):
            with mock.patch.object(self.apt, "wait_idle") as waited, mock.patch.object(self.apt, "repair") as mended:
                act()
            self.assertTrue(waited.called and mended.called)
        self.files.put(note, "a\n")
        self.proc.on("dpkg-query", out="a installed\n")
        self.apt.settle()
        self.assertIn((["apt-mark", "auto", "a"], True), self.proc.calls)
        self.assertFalse(self.files.exists(note))

    def test_one_by_one(self):
        """When all do not fit, each one that does; a single one, or those that go together, are not tried again."""
        self.proc.handler = lambda argv: (100 if "bad" in argv else 0, "") if "-s" in argv else (0, "")
        self.assertEqual(self.apt.that_fit(["a", "bad", "b"])[0], ["a", "b"])
        for names, more in ((["bad"], {}), (["a", "bad"], {"whole": True})):
            self.proc.calls.clear()
            self.assertEqual(self.apt.that_fit(names, **more)[0], [])
            self.assertEqual(len([argv for argv in self.proc.ran("apt-get") if "-s" in argv]), 1)

    def test_a_file(self):
        """Root installs its own copy, the one with that checksum."""
        deb = self.m.sys.files.temp_file("x_1.deb")
        deb.write_bytes(b"x")
        with mock.patch.object(self.files, "hand_over") as handed, mock.patch.object(self.apt, "_put"):
            self.apt.install_file("x", deb, "sum")
        handed.assert_called_once_with(deb, f"{apt.ARCHIVES}/x_1.deb", "sum")

    def test_what_nothing_needs(self):
        """What was left halfway is finished before choosing it, and the downloads go after."""
        done = []
        with mock.patch.object(self.apt, "settle", lambda: done.append("settle")), mock.patch.object(self.apt, "simulate", return_value=set()), \
                mock.patch.object(self.apt, "take_out", lambda *args: done.append(args[0])), mock.patch.object(self.apt, "get", lambda *args: done.append(args[0])):
            self.apt.autoremove()
        self.assertEqual(done, ["settle", "autoremove", "clean"])

    def test_keys(self):
        """Only the primary ones, each with whether it still counts: not a key without a date, nor one that was taken back or has ended."""
        def key(kind: str, valid: str, ends: str, name: str) -> str:
            """As gpg says it."""
            return f"{kind}:{valid}:4096:1:AAAA:1700000000:{ends}::-:\nfpr:::::::::{name}:\n"
        said = key("pub", "-", "", "a1") + key("sub", "e", "1", "b1") + key("pub", "e", "1", "a2") + key("pub", "r", "", "a3") + key("pub", "-", "1700000001", "a4") + key("pub", "-", "99999999999", "a5")
        self.proc.on("gpg", out=said)
        self.assertEqual(self.apt.keys(self.m.sys.files.temp_file("k")), {"A1": True, "A2": False, "A3": False, "A4": False, "A5": True})
        self.assertEqual(stat.S_IMODE(os.stat(self.apt.gpg()[2]).st_mode), 0o700)


class TestNet(Seldom):
    """What GitHub says of a release, and what is asked of it."""

    def test_a_release(self):
        """Only a SHA-256 is a checksum; one that is being tried, or is not out yet, is not for everybody."""
        file = {"name": "a", "browser_download_url": "https://x/a", "digest": "sha256:ab", "size": 7}
        release = Release({"tag_name": "v1", "assets": [file, {"name": "b", "digest": "md5:cd"}]})
        self.assertEqual((release.url("a"), release.digest("a"), release.size("a"), release.preliminary), ("https://x/a", "ab", 7, False))
        self.assertEqual((release.url("b"), release.digest("b"), release.size("b"), release.url("c")), ("", "", 0, ""))
        for one in ("prerelease", "draft"):
            self.assertTrue(Release({"tag_name": "v1", one: True}).preliminary)

    def test_what_is_not_there(self):
        """A site that says that it does not have it is not one that does not answer."""
        for status, gone in ((404, True), (410, True), (403, False), (500, False)):
            net = Net(self.proc, self.files, sleep=lambda _s: None)
            self.proc.on("curl", code=22, out=f"\n{status}")
            self.assertIsNone(net.get_text("https://x/a"))
            self.assertEqual(net.gone, {"https://x/a"} if gone else set(), status)

    def test_a_folder_that_is_not_there(self):
        """It is made, and what a run before left halfway does not count unless it is asked to go on."""
        net, real = Net(self.proc, self.files, sleep=lambda _s: None), self.m.real("/tmp/new/it")
        halves = []

        def curl(argv) -> None:
            """What there was, and the whole of it."""
            part = argv[argv.index("-o") + 1]
            halves.append(os.path.exists(part))
            with open(part, "wb") as file:
                file.write(b"x")
        self.proc.on("curl", out="\n200", effect=curl)
        net.download("https://x/it", "/tmp/new/it")
        real.with_name("it.part").write_bytes(b"half")
        net.download("https://x/it", "/tmp/new/it")
        real.with_name("it.part").write_bytes(b"half")
        net.download("https://x/it", "/tmp/new/it", resume=True)
        self.assertEqual(halves, [False, False, True])


class TestSettings(Seldom):
    """GNOME's settings, one by one and together."""

    def test_the_commands(self):
        """A folder is reset whole, a key alone; what was reset leaves the list, and what begins the same does not."""
        dconf = self.m.sys.dconf
        for key in ("/a/b/c", "/a/b/d", "/a/bc"):
            dconf.write(key, "1")
        dconf.reset("/a/b/")
        self.assertEqual([item.name for item in self.m.sys.ledger.items("setting")], ["/a/bc"])
        dconf.reset("/a/b")
        self.assertEqual([item.name for item in self.m.sys.ledger.items("setting")], ["/a/bc"])
        dconf.reset("/a/bc")
        self.assertEqual(self.m.sys.ledger.items("setting"), [])

    def test_asked_once(self):
        """Two hundred keys in a run are one question, and another one when somebody has written; without the file, or with the database of
        a test, each one is asked. A value may have in it what ends a line for Python."""
        dconf, home = Dconf(self.proc, self.m.sys.ledger), {"XDG_CONFIG_HOME": f"{HOME}/.config", "DCONF_PROFILE": ""}
        self.proc.on("dconf", "dump", out="[a/b]\nc=1\nd='x\u2028y'\n\n[/]\nno=1\n")
        self.proc.on("dconf", "read", out="5\n")
        with mock.patch.dict(os.environ, home):
            del os.environ["DCONF_PROFILE"]
            self.assertEqual(dconf.read("/a/b/c"), "5")
            self.m.write(f"{HOME}/.config/dconf/user", "x")
            self.proc.calls.clear()
            self.assertEqual([dconf.read(f"/a/b/{key}") for key in "cde"], ["1", "'x\u2028y'", ""])
            self.assertEqual(self.proc.calls, [(["dconf", "dump", "/"], False)])
            self.m.write(f"{HOME}/.config/dconf/user", "another")
            self.proc.on("dconf", "dump", code=1)
            self.fails(E_COMMAND, dconf.read, "/a/b/c")
            os.environ["DCONF_PROFILE"] = "/x"
            self.assertEqual(dconf.read("/a/b/c"), "5")
            del os.environ["DCONF_PROFILE"]
            self.fails(E_COMMAND, dconf.read, "/a/b/c")
            self.m.write("/etc/dconf/profile/user", "service-db:keyfile/user")          # the settings are in another place
            self.assertEqual(dconf.read("/a/b/c"), "5")

    def test_no_dconf(self):
        """Another Ubuntu has the settings and not the program: nothing is said of them, and the check goes on to say what is wrong."""
        self.m.write(f"{HOME}/.config/dconf/user", "x")
        dconf = Dconf(self.proc, self.m.sys.ledger)
        self.proc.on("dconf", code=127)
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": f"{HOME}/.config"}):
            os.environ.pop("DCONF_PROFILE", None)
            self.assertEqual(dconf.read("/a/b/c"), "")

    def test_theirs(self):
        """A key that they emptied is theirs only for who asks for that."""
        dconf = self.m.sys.dconf
        dconf.write("/a/b", "1")
        self.assertFalse(dconf.theirs("/a/b"))
        dconf.db["/a/b"] = "2"
        self.assertTrue(dconf.theirs("/a/b"))
        del dconf.db["/a/b"]
        self.assertEqual((dconf.theirs("/a/b"), dconf.theirs("/a/b", emptied=True)), (False, True))


class TestRemoval(Seldom):
    """What the question of `kinobu remove` and its last screen say."""

    def thing(self, kind: str, name: str, program: str = "", user: bool = True, sure: bool = True, **data) -> None:
        """One of the list."""
        item = self.m.sys.ledger.record(kind, name, user=user, program=program, **data)
        item.sure = sure

    def test_nothing_there(self):
        """Each mode says it of what it takes out; the whole computer's has something while Kinobu's own folder is there."""
        self.assertIn("is not on this computer", self.fails(E_NOT_INSTALLED, removal.check_there, self.ctx))
        self.m.write(f"{self.m.paths.system_dir}/x", "")
        removal.check_there(self.ctx)
        self.ctx.mode = REMOVE_USER
        self.assertIn("Your user does not have", self.fails(E_NOT_INSTALLED, removal.check_there, self.ctx))

    def test_which_programs(self):
        """In the order of the menus, those that a menu does not have at the end; of the folders, only Java's is a program of its own."""
        self.thing("tree", "/opt/java", "java")
        self.thing("tree", f"{HOME}/.x", "claude")
        self.thing("extension", "a@b", "extensions")
        self.thing("apt", "zz", "zz", user=False)
        self.thing("apt", "google-chrome-stable", "chrome", user=False)
        self.thing("file", f"{HOME}/.y", "handy")
        self.assertEqual(set(removal.programs(self.ctx)), {"java", "extensions", "zz", "chrome"})
        order = [one.id for one in removal.catalogue.software()] + [one.id for one in removal.catalogue.PROGRAMS]
        found = list(removal.programs(self.ctx))
        self.assertEqual(found, [*sorted(found[:-1], key=order.index), "zz"])
        self.ctx.mode = REMOVE_USER                      # what is of the whole computer is not theirs to take out
        self.assertEqual(set(removal.programs(self.ctx)), {"java", "extensions"})

    def test_ticked(self):
        """What only Kinobu uses, and nothing else; the headings are not things."""
        only = next(one.id for one in removal.catalogue.PROGRAMS if removal.catalogue.only_kinobu(one.id))
        self.thing("apt", "google-chrome-stable", "chrome", user=False)
        self.thing("apt", "x", only, user=False)
        self.assertEqual(removal.by_default(self.ctx), {only})
        self.thing("apt", "x2", only, user=False, sure=False)
        self.assertEqual(removal.by_default(self.ctx), set())

    def test_the_others(self):
        """The people of this computer, asked for as root, and neither its services nor who is asking."""
        def line(name: str, number: str, home: str) -> str:
            """As getent says it."""
            return f"{name}:x:{number}:{number}::{home}:/bin/bash\n"
        self.proc.on("getent", out=line("me", "1000", HOME) + line("first", "1000", "/home/ana") + line("last", "59999", "/home/luis") + line("service", "999", "/a")
                     + line("nobody", "60000", "/b") + line("odd", "x", "/c") + "short:x:1001:1:/d\n")
        self.assertEqual(removal.others(self.ctx), ["first", "last"])
        self.assertEqual([root for argv, root in self.proc.calls if argv[0] == "test"], [True, True])

    def shown(self, others=(), **more) -> str:
        """The last screen, in one line."""
        for name, value in more.items():
            setattr(self.ctx, name, value)
        before = len(self.m.sys.output())
        removal.show(self.m.sys.ui, self.ctx, list(others))
        return " ".join(self.m.sys.output()[before:].split())

    def test_the_last_screen(self):
        """What goes and what stays, each in its place."""
        self.thing("apt", "google-chrome-stable", "chrome", user=False)
        self.thing("extension", "a@b", "extensions")
        self.thing("driver", "nvidia-driver-x", user=False)
        name = {one: removal.catalogue.program_name(one) for one in ("chrome", "extensions")}
        said = self.shown(chosen={"chrome"}, kept=["/x/themes/a"])
        goes, stays = said.split("This stays")
        self.assertIn("This goes", goes)
        self.assertIn(f"Programs: {name['chrome']} ", goes + " ")
        self.assertIn(f"Programs: {name['extensions']}, with their updates", stays)
        for one in ("The drivers: nvidia-driver-x", "Your own themes, wallpapers and sounds", "Your documents and projects", "Save your work", "Log out and in"):
            self.assertIn(one, stays)
        self.assertNotIn("use Kinobu here", said)
        self.assertNotIn("Your own themes", self.shown(chosen={removal.OWN}))
        self.assertNotIn("Your own themes", self.shown(chosen=set(), kept=[]))
        self.assertNotIn("The drivers", self.shown(mode=REMOVE_USER))
        self.assertIn("ana also uses Kinobu", self.shown(["ana"]))
        said = self.shown(["ana", "luis"])
        self.assertIn("ana and luis also use Kinobu", said)
        self.assertIn("./kinobu remove user in the downloaded folder", said)


class TestUpdate(Seldom):
    """The checksums of a release and who signed them."""

    def test_the_sum(self):
        """Of that file, whole and with nothing else in its line."""
        good = "a" * 64
        for line, found in ((f"{good}  it", good), (f"{good} *it", good), (f"{good}  other", ""), ("abc  it", ""), (f"{good}  it more", ""), (good, ""), (f"{good}0  it", "")):
            self.assertEqual(selfupdate.expected_sum(f"\n{line}\n", "it"), found, line)

    def test_what_is_verified(self):
        """That signature, over those checksums, with the key that this version has."""
        release, read = Release({"tag_name": "v9", "assets": [{"name": "SHA256SUMS.asc", "browser_download_url": "https://x/s"}]}), {}
        self.m.sys.net.text["https://x/s"] = "signed"
        self.proc.on("gpgv", effect=lambda argv: read.update({Path(name).name: Path(name).read_text() for name in argv[-2:]}))
        with mock.patch.object(selfupdate, "files_dir", return_value=self.m.root):
            selfupdate.check_signature(self.m.sys, release, "sums")         # a version without a key asks for nothing
            self.assertEqual(self.proc.calls, [])
            (self.m.root / selfupdate.RELEASE_KEY).write_text("key")
            selfupdate.check_signature(self.m.sys, release, "sums")
            self.assertEqual(read, {"SHA256SUMS.asc": "signed", "SHA256SUMS": "sums"})
            made, asked = (next(argv for argv, _ in self.proc.calls if word in argv) for word in ("--dearmor", "gpgv"))
            self.assertEqual((made[-1], made[-2], asked[1]), (str(self.m.root / selfupdate.RELEASE_KEY), asked[2], "--keyring"))
            self.proc.on("gpgv", code=1)
            self.fails(E_SIGNATURE, selfupdate.check_signature, self.m.sys, release, "sums")


class TestOllama(Seldom):
    """Who does each thing in its installation."""

    def test_its_service(self):
        """A user of its own, once; the person in its group; and it is on now and at the next start."""
        for there, made in (("root:x:0:0::/:/x\n", 1), ("root:x:0:0::/:/x\nollama:x:9:9::/:/x\n", 0)):
            self.m.write("/etc/passwd", there)
            self.files.remove(ollama.UNIT)
            self.proc.calls.clear()
            self.proc.on("systemctl", "is-enabled", out="disabled\n", code=1)
            ollama.serve(self.ctx)
            self.assertEqual((len(self.proc.ran("useradd")), len(self.proc.ran("usermod"))), (made, 1))
            self.assertTrue(all(root for argv, root in self.proc.calls if argv[0] in ("useradd", "usermod")))
            self.assertEqual(self.files.read_text(ollama.UNIT), ollama.UNIT_TEXT)
            self.assertIn(["systemctl", "enable", "--now", ollama.SERVICE], self.proc.ran("systemctl"))

    def test_asked_for_its_version(self):
        """Without reaching the one that is on."""
        with mock.patch.object(self.proc, "out", return_value="") as asked:
            ollama.version(self.ctx)
        self.assertEqual(asked.call_args.kwargs["env"], {"OLLAMA_HOST": "127.0.0.1:1"})

    def test_the_change(self):
        """As root, and on the disk before the old one goes; what one that was cut left is not mixed with it."""
        release, done = Release({"tag_name": "v1", "assets": [{"name": "a", "browser_download_url": "https://x/a", "digest": "sha256:ab"}]}), []
        self.m.write(f"{ollama.NEW}/lib/ollama/old", "")
        self.m.write(f"{ollama.OLD}/x", "")
        self.m.write(f"{ollama.LIBRARY}/x", "")

        def unpack(_archive, _sum, folder) -> None:
            """The two that there have to be."""
            self.assertFalse(self.files.exists(folder))
            for name in ("bin/ollama", "lib/ollama/new"):
                self.m.write(f"{folder}/{name}", "")
        with mock.patch.object(ollama, "archives", return_value=["a"]), mock.patch.object(self.files, "unpack", unpack), \
                mock.patch.object(self.m.sys.net, "download") as asked, mock.patch.object(self.files, "on_disk", lambda path: done.append(("on disk", path))), \
                mock.patch.object(self.files, "set_aside", wraps=self.files.set_aside, side_effect=lambda *args, **more: done.append((args[1], more["user"])) or mock.DEFAULT):
            ollama.put(self.ctx, release)
        self.assertEqual((asked.call_args.args[0], asked.call_args.kwargs), ("https://x/a", {"sha256": "ab", "resume": True}))
        self.assertEqual(done, [("on disk", ollama.NEW), (ollama.OLD, False), (ollama.LIBRARY, False), (ollama.PROGRAM, False)])
        self.assertEqual((self.files.listdir(ollama.LIBRARY), self.files.exists(ollama.OLD), self.files.exists(ollama.NEW)), (["new"], False, False))


class TestFiles(Seldom):
    """What is written, in both ways: where the person may write (a PREFIX of theirs) and where only root may."""

    def ways(self):
        """One after the other: False, and True with root's own commands really run in the pretend computer."""
        yield False
        fake = self.proc.run

        def really(argv, *, root=False, input=None, stdin=None, **more):
            """What root is told, done: all of it is inside the computer of the test."""
            done = fake(argv, root=root, input=input, **more)
            if root:
                self.assertTrue(all(one.startswith((str(self.m.root), "/dev/stdin")) for one in argv[3 if argv[0] == "ln" else 1:] if one.startswith("/")), argv)
                subprocess.run(["bash", "-c", 'exec "$@"', "_", *argv], input=None if input is None else input.encode("utf-8", "surrogateescape"), check=True, timeout=10)
            return done
        with mock.patch.object(self.proc, "run", really), mock.patch.object(self.files, "writable", return_value=False):
            yield True

    def mode(self, path: str) -> int:
        """Who may do what with it."""
        return stat.S_IMODE(self.m.real(path).stat().st_mode)

    def test_a_file_of_the_computers(self):
        """It says whether it changed anything; its folders are made, for everybody to read; and it is written down with what there was."""
        self.addCleanup(os.umask, os.umask(0o022))
        for root in self.ways():
            os.umask(0o077 if root else 0o022)                   # a computer may have a strict one also for root
            for data, mode, changed in (("a", 0o644, True), ("a", 0o644, False), ("a", 0o755, True), ("b", 0o755, True)):
                self.assertEqual(self.files.put(f"/etc/{root}/new/one", data, mode), changed)
                self.assertEqual((self.files.read_text(f"/etc/{root}/new/one"), self.mode(f"/etc/{root}/new/one"), self.mode(f"/etc/{root}/new")), (data, mode, 0o755))
            self.assertEqual(self.files.listdir(f"/etc/{root}/new"), ["one"])
            self.assertEqual(self.m.sys.ledger.find("file", f"/etc/{root}/new/one").data["made"], "/etc" if not root else f"/etc/{root}")
            self.files.mkdir(f"/opt/{root}/a/b")
            self.assertEqual((self.files.is_dir(f"/opt/{root}/a/b"), self.mode(f"/opt/{root}/a")), (True, 0o755))
            self.files.mkdir(f"/opt/{root}/a/b")                 # there already
            self.assertEqual((self.files.remove(f"/etc/{root}/new"), self.files.remove(f"/etc/{root}/new")), (True, False))
        self.files.system_writes = False
        self.assertEqual((self.files.put("/etc/other", "x"), self.files.remove("/opt/True"), self.files.link("/a", "/etc/l")), (False, False, False))
        self.files.mkdir("/opt/other")
        self.assertEqual((self.files.exists("/etc/other"), self.files.is_dir("/opt/True"), self.files.exists("/opt/other")), (False, True, False))

    def test_what_goes_leaves_the_list(self):
        """The person's and the computer's; and what is put back stays in it until all is done."""
        ledger = self.m.sys.ledger
        for put, remove, path in ((self.files.put, self.files.remove, "/etc/one"), (self.files.put_user, self.files.remove_user, f"{HOME}/one")):
            put(path, "x")
            with ledger.quiet():
                remove(path)
            self.assertIsNotNone(ledger.find("file", path))
            put(path, "x")
            remove(path)
            self.assertIsNone(ledger.find("file", path))

    def test_one_that_was_changed(self):
        """What is not what was checked is not left there for anybody to use."""
        source = self.files.temp_file("x.deb")
        source.write_text("x")
        for root in self.ways():
            if not root:
                self.fails("E-CHECKSUM", self.files.hand_over, source, "/var/new/x.deb", "0" * 64)
                self.assertEqual(self.files.listdir("/var/new"), [])
                self.files.hand_over(source, "/var/new/x.deb", hashlib.sha256(b"x").hexdigest().upper())
                self.assertEqual(self.files.read_text("/var/new/x.deb"), "x")

    def test_on_the_disk_before_its_name(self):
        """What a power cut cannot leave empty: the new one, then its name, then the folder."""
        done, aside = [], self.files.set_aside
        for root in self.ways():
            done.clear()
            path = f"/etc/{root}.list"
            with mock.patch.object(self.files, "_flush", lambda real: done.append(real.name)), \
                    mock.patch.object(self.files, "set_aside", lambda *args, **more: done.append("named") or aside(*args, **more)):
                self.files.put_lasting(path, "x", 0o600, user=False)
            self.assertEqual((done, self.files.read_text(path), self.mode(path), self.files.exists(f"{path}.new")), ([f"{root}.list.new", "named", "etc"], "x", 0o600, False))
        with mock.patch.object(files.os, "fsync") as flushed, mock.patch.object(files.os, "close", wraps=os.close) as closed:
            self.files._flush(self.m.root)
            self.files._flush(self.m.root / "not there")
        self.assertEqual((flushed.call_count, closed.call_count), (1, 1))

    def test_a_link_of_the_computers(self):
        """Whole or not at all, over one that was left halfway; the same one is not written again."""
        for root in self.ways():
            folder = f"/etc/{root}"
            if root:
                self.files.mkdir(folder)
            else:
                self.m.write(f"{folder}/l.new", "half")
            self.assertEqual([self.files.link(target, f"{folder}/l") for target in ("/a", "/a", "/b")], [True, False, True])
            self.assertEqual((self.files.read_link(f"{folder}/l"), self.files.listdir(folder)), ("/b", ["l"]))
            self.assertEqual({key: self.m.sys.ledger.find("link", f"{folder}/l").data[key] for key in ("target", "there")}, {"target": "/b", "there": False})
            self.assertIs(self.m.sys.ledger.part(self.m.sys.ledger.find("link", f"{folder}/l")), SYSTEM)

    def test_a_folder_of_the_computers(self):
        """In its place whole and on the disk; what a cut left beside it goes; its programs can be run and all of it can be read by everybody."""
        source = self.m.root / "source"
        (source / "sub").mkdir(parents=True, mode=0o700)
        for name, mode in (("sub/run", 0o700), ("sub/text", 0o600)):
            (source / name).write_text(name)
            (source / name).chmod(mode)
        (source / "link").symlink_to("/not/there")
        place, there = "/usr/share/thing", []
        for before in ("nothing", "a folder", "a link", "a file"):
            shutil.rmtree(self.m.real("/usr"), ignore_errors=True)
            for left in (".new", ".old") if before == "a folder" else ():
                self.m.write(f"{place}{left}/left", "")
            if before == "a folder":
                self.m.write(f"{place}/older", "")
            elif before == "a link":
                self.m.write("/usr/share/else/theirs", "")
                self.m.real(place).symlink_to(self.m.real("/usr/share/else"))
            elif before == "a file":
                self.m.write(place, "")
            else:
                self.m.real("/usr/share").mkdir(parents=True)
            there.clear()
            with mock.patch.object(self.files, "on_disk", lambda path: there.append((str(path), self.files.exists(f"{place}/sub/run")))):
                self.files.install_tree(source, place)
            self.assertEqual(there, [(str(self.m.real(f"{place}.new")), False)], before)
            self.assertEqual(self.files.listdir("/usr/share"), ["else", "thing"] if before == "a link" else ["thing"])
            self.assertEqual(self.files.exists("/usr/share/else/theirs"), before == "a link")
            self.assertEqual([self.mode(f"{place}{name}") for name in ("", "/sub", "/sub/run", "/sub/text")], [0o755, 0o755, 0o755, 0o644])
            self.assertEqual((self.files.read_link(f"{place}/link"), self.files.exists(f"{place}/older")), ("/not/there", False))
        self.assertIs(self.m.sys.ledger.part(self.m.sys.ledger.find("tree", place)), SYSTEM)
        self.proc.calls.clear()
        with mock.patch.object(self.files, "writable", return_value=False):
            self.files.install_tree(source, place)
        new, old, real = (str(self.m.real(f"{place}{end}")) for end in (".new", ".old", ""))
        self.assertEqual([(argv[0], argv[-1], root) for argv, root in self.proc.calls],
                         [("rm", old, True), ("mkdir", new, True), ("chmod", new, True), ("tar", ".", False), ("tar", "--no-same-permissions", True),
                          ("chmod", new, True), ("sync", new, False), ("mv", old, True), ("mv", real, True), ("rm", old, True)])

    def test_a_file_of_theirs(self):
        """It keeps who may read it, which nobody else can while it is written; a private one is so from its first moment."""
        path, seen = f"{HOME}/.config/new/one", []
        write = Path.write_bytes

        def looked(self_, data):
            """How it is when there is something in it."""
            done = write(self_, data)
            seen.append(stat.S_IMODE(self_.stat().st_mode))
            return done
        with mock.patch.object(Path, "write_bytes", looked):
            self.assertEqual([self.files.put_user(path, "a", 0o600), self.files.put_user(path, "a", 0o600), self.files.put_user(path, "a")], [True, False, False])
            self.m.write(f"{HOME}/.config/new/.one.kinobu-new", "left by a cut")
            self.m.real(f"{HOME}/.config/new/.one.kinobu-new").chmod(0o644)
            self.assertTrue(self.files.put_user(path, "b"))
            self.assertEqual((seen, self.mode(path)), ([0o600, 0o600], 0o600))
            self.assertTrue(self.files.put_user(path, "b", 0o644))
            self.assertEqual((seen[2:], self.mode(path), self.files.listdir(f"{HOME}/.config/new")), ([0o600], 0o644, ["one"]))
        with mock.patch.object(self.files, "_flush") as flushed:
            self.files.put_user(path, "c")                       # it can be written again
            flushed.assert_not_called()
            self.files.change_theirs(path, "d")                  # theirs cannot: on the disk before it takes its place
            flushed.assert_called_once()

    def test_a_json_of_theirs(self):
        """A copy of what it was, only when it had something; the same, and there already, is not written; and the hooks are lists on both sides."""
        path = f"{HOME}/.x/settings.json"
        self.assertEqual([self.files.edit_json(path, lambda _data: {"a": 1, "b": 2}) for _ in range(2)], [True, False])
        self.assertFalse(self.files.exists(f"{path}.kinobu.bak"))
        self.assertFalse(self.files.edit_json(path, lambda _data: {"b": 2, "a": 1}))
        self.assertTrue(self.files.edit_json(path, lambda data: {**data, "hooks": {"Stop": ["mine"], "Odd": "x"}}))
        self.assertEqual(json.loads(self.files.read_text(f"{path}.kinobu.bak")), {"a": 1, "b": 2})
        keys = self.m.sys.ledger.find("json", path).data["keys"]
        self.assertEqual((keys["hooks.Stop"], keys["hooks.Odd"]), ({"added": ["mine"], "taken": []}, {"was": None, "now": "x"}))
        for empty in ("", "  \n"):
            self.m.write(f"{HOME}/.x/empty.json", empty)
            self.assertTrue(self.files.edit_json(f"{HOME}/.x/empty.json", lambda data: data))
            self.assertEqual(self.files.read_text(f"{HOME}/.x/empty.json"), "{}\n")

    def test_for_now(self):
        """The temporary folder goes, and with it what is in it; the next one is another."""
        first = self.files.temp_file("one")
        first.write_text("x")
        self.files.cleanup()
        self.assertFalse(first.parent.exists())
        self.assertNotEqual(self.files.temp_dir(), first.parent)

    def test_what_a_program_makes(self):
        """A folder that a command makes by itself takes its place once it is whole and on the disk, over nothing that a cut left."""
        place, done = f"{HOME}/.tool", []
        self.m.write(f"{place}.new/left", "")
        with mock.patch.object(self.files, "on_disk", lambda path: done.append((path.name, self.files.exists(place)))), self.files.beside(place) as new:
            self.assertFalse(new.exists())
            new.mkdir()
            (new / "x").write_text("")
        self.assertEqual((done, self.files.listdir(place), self.files.exists(f"{place}.new")), ([(".tool.new", False)], ["x"], False))


class TestSources(Seldom):
    """What APT says of the sources that do not work."""

    def test_named(self):
        """Three at most; when it can go on without them it is a warning, and when it cannot, a failure."""
        real = apt.Apt(self.proc, self.files, self.m.sys.net, sleep=lambda _s: None)
        said = "".join(f"E: The repository 'https://site{n}.example/x y Release' does not have a Release file.\n" for n in range(5))
        with mock.patch.object(real, "get", return_value=False), mock.patch.object(self.proc.ui, "logged", return_value=said):
            real.update()
            self.proc.on("apt-cache", "policy", code=100)
            for told in (self.m.sys.output(), self.fails("E-APT", real.update)):
                self.assertEqual([f"site{n}.example" in told for n in range(5)], [True, True, True, False, False])
