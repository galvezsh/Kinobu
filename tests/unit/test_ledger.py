"""The list of what Kinobu installed (specs/installed/)."""

import io
import json
import os
import signal
import threading
import time
import unittest
from datetime import date
from unittest import mock

from kinobu import VERSION, adopt, blocks, catalogue, cli, undo
from kinobu.blocks import apps, desktop, remove, services
from kinobu.engine.runner import Runner
from kinobu.engine.step import Block, Change, Step
from kinobu.errors import E_APT, KinobuError
from kinobu.look.wallpapers import EACH, ORIGINAL
from kinobu.system.dconf import from_gvariant, to_gvariant
from kinobu.system.ledger import Ledger, merge
from tests.unit.fake import Machine
from tests.unit.world import World

KEY = "/org/gnome/mutter/dynamic-workspaces"


class TestLists(unittest.TestCase):
    """Writing things down and reading them again."""

    def setUp(self):
        """A machine and its open list."""
        self.m = Machine()
        self.addCleanup(self.m.close)
        self.ledger = self.opened()

    def opened(self, writing: bool = True) -> Ledger:
        """The lists read again from the disk."""
        ledger = Ledger(self.m.sys.files)
        self.missing = ledger.open(self.m.paths, "0.5.0", writing)
        return ledger

    def test_closed_until_open(self):
        """A closed list writes nothing down."""
        ledger = Ledger(self.m.sys.files)
        self.assertIsNone(ledger.record("apt", "code", user=False))
        ledger.save()
        self.assertEqual(ledger.items(), [])
        self.assertFalse(self.m.sys.files.exists(self.m.paths.system_list))

    def test_first_values_are_kept(self):
        """Recorded twice: what was before, the version and the program stay; the new value is the last one."""
        self.ledger.program = "geary"
        self.ledger.record("setting", KEY, user=True, was="true", now="false")
        self.ledger.save()
        ledger = self.opened()
        ledger.version = "0.6.0"
        item = ledger.record("setting", KEY, user=True, was="false", now="true")
        self.assertEqual((item.data["was"], item.data["now"], item.version, item.program), ("true", "true", "0.5.0", "geary"))
        self.assertEqual(len(ledger.items("setting")), 1)

    def test_one_list_for_the_computer_and_one_for_the_user(self):
        """Each thing in its file: the computer's readable by everyone, the user's only theirs."""
        self.ledger.record("apt", "code", user=False)
        self.ledger.record("setting", KEY, user=True, was=None, now="false")
        self.ledger.save()
        for path, name, mode in ((self.m.paths.system_list, "code", 0o644), (self.m.paths.user_list, KEY, 0o600)):
            real = self.m.real(path)
            self.assertEqual([i["name"] for i in json.loads(real.read_text())["items"]], [name])
            self.assertEqual(real.stat().st_mode & 0o777, mode)

    def test_a_user_run_leaves_the_computers_list(self):
        """Without system writes only the user's list is written."""
        self.m.sys.files.system_writes = False
        self.ledger.record("apt", "code", user=False)
        self.ledger.record("setting", KEY, user=True, was=None, now="false")
        self.ledger.save()
        self.assertFalse(self.m.sys.files.exists(self.m.paths.system_list))
        self.assertTrue(self.m.sys.files.exists(self.m.paths.user_list))

    def test_plan_writes_nothing(self):
        """Opened only to look, nothing is saved."""
        ledger = self.opened(writing=False)
        ledger.record("apt", "code", user=False)
        ledger.save()
        self.assertFalse(self.m.sys.files.exists(self.m.paths.system_list))

    def test_unreadable_lists(self):
        """A list that is not one is missing, and it is kept next to the new one."""
        path = str(self.m.paths.system_list)
        for text in ("[]", "not json", '{"format": 99, "items": []}', '{"format": 1, "items": [{"kind": 3}]}'):
            with self.subTest(text=text):
                self.m.write(path, text)
                ledger = self.opened()
                self.assertIn("system", self.missing)
                ledger.record("apt", "code", user=False)
                ledger.save()
                self.assertEqual(self.m.real(path + ".broken").read_text(), text)
                self.opened()
                self.assertNotIn("system", self.missing)

    def test_unknown_kinds_are_kept(self):
        """What a newer Kinobu wrote is read and written back as it is."""
        raw = {"kind": "moon", "name": "x", "version": "0.9.0", "date": "", "sure": True, "program": "", "phase": [1]}
        self.m.write(str(self.m.paths.system_list), json.dumps({"format": 1, "items": [raw]}))
        ledger = self.opened()
        ledger.record("apt", "code", user=False)
        ledger.save()
        self.assertEqual(json.loads(self.m.real(self.m.paths.system_list).read_text())["items"][0], raw)

    def test_each_list_holds_its_own(self):
        """A line of the whole computer in a person's list, which any program of theirs can write, is not there; nor one of a
        person in the computer's, nor one whose data is not what it should be."""
        def there(part: str, kind: str, name: str, **data) -> bool:
            """Is a line written in that list read?"""
            path = self.m.paths.user_list if part == "user" else self.m.paths.system_list
            self.m.write(str(path), json.dumps({"format": 1, "items": [{"kind": kind, "name": name, "version": "9.0.0", **data}]}))
            found = self.opened(writing=False).find(kind, name) is not None
            self.m.real(path).unlink()
            return found

        for kind, name, data in (("unit", "system:debug-shell.service", {}), ("unit", "global:x.service", {}), ("unit", "root=/tmp:x.service", {}),
                                 ("unit", "--root=/tmp:x.service", {}), ("group", "tester:sudo", {}), ("tool", "ollama", {}), ("apt", "sudo", {}), ("arch", "i386", {}),
                                 ("snap", "x", {}), ("gone", "x", {}), ("driver", "x", {}), ("unit", "user:--x", {}), ("file", "/x", {"version": None}),
                                 ("file", "/x", {"made": 3}), ("block", "/x", {"begin": "a"}), ("setting", "/org/x", {"added": "all"})):
            self.assertFalse(there("user", kind, name, **data), (kind, name, data))
        for kind, name, data in (("unit", "user:x.service", {}), ("setting", "/org/x", {}), ("block", "/x", {"begin": "a", "end": "b"}),
                                 ("json", "/x", {}), ("extension", "x@y", {}), ("choice", "browser", {}), ("tool", "claude", {}), ("group", "tester", {}), ("arch", "--root=/x", {})):
            self.assertFalse(there("system", kind, name, **data), (kind, name))
            self.assertTrue(kind in ("group", "arch") or there("user", kind, name, **data), (kind, name))
        for kind, name in (("unit", "system:x.service"), ("unit", "global:x.service"), ("group", "tester:adm"), ("tool", "ollama"), ("apt", "x"), ("arch", "i386"),
                           ("file", "/x"), ("moon", "x")):
            self.assertTrue(there("system", kind, name), (kind, name))
        self.assertTrue(there("user", "moon", "x"))

    def test_a_run_that_is_on(self):
        """While it works the lists say so on the disk, for the next one to know if it was cut; also the ones with nothing yet."""
        self.ledger.begin("20260101-100000")
        again = self.opened(writing=False)
        self.assertEqual((again.cut, again.items()), ({"system": "20260101-100000", "user": "20260101-100000"}, []))
        self.ledger.record("apt", "code", user=False)
        self.ledger.end()
        again = self.opened(writing=False)
        self.assertEqual((again.cut, [i.name for i in again.items()]), ({}, ["code"]))
        old = json.loads(self.m.real(self.m.paths.system_list).read_text())
        self.assertEqual(set(old), {"format", "items"})                                   # as every version before wrote it
        self.ledger.begin("20260101-110000")
        with mock.patch.object(self.m.sys.files, "put_lasting", side_effect=OSError(28, "full")):
            self.ledger.end()                                                             # it only means that the next one looks
        self.assertEqual(set(self.opened(writing=False).cut), {"system", "user"})

    def test_a_save_is_not_cut(self):
        """Ctrl+C twice, or the end of the session after it: the list is written whole, and then it stops."""
        self.addCleanup(signal.signal, signal.SIGINT, signal.signal(signal.SIGINT, signal.default_int_handler))
        real, written = self.m.sys.files.put_lasting, []

        def slow(path, *args, **kwargs):
            """The hand is there while it is written."""
            os.kill(os.getpid(), signal.SIGINT)
            time.sleep(0.05)
            real(path, *args, **kwargs)
            written.append(str(path))

        self.ledger.record("apt", "code", user=False)
        self.ledger.record("tool", "claude", user=True)
        done = threading.Event()
        self.addCleanup(done.set)
        for another in (False, True):                  # the thread that keeps sudo awake may take it
            if another:
                threading.Thread(target=done.wait, daemon=True).start()
                self.ledger.record("apt", "vlc", user=False)
                self.ledger.record("tool", "uv", user=True)
                written.clear()
            with mock.patch.object(self.m.sys.files, "put_lasting", slow), self.assertRaises(KeyboardInterrupt):
                self.ledger.save()
                time.sleep(1)
            self.assertEqual(written, [str(self.m.paths.system_list), str(self.m.paths.user_list)])
        self.assertEqual({i.name for i in self.opened().items()}, {"code", "claude", "vlc", "uv"})
        self.assertIs(signal.getsignal(signal.SIGINT), signal.default_int_handler)

    def test_prune_and_forget(self):
        """What is gone leaves the list, which keeps that somebody took it out until Kinobu puts it again; a forgotten list is deleted
        and written no more."""
        for name in ("code", "vlc"):
            self.ledger.record("apt", name, user=False)
        self.ledger.prune(lambda item: item.name == "vlc")
        self.ledger.save()
        self.assertEqual([i.name for i in self.opened().items("apt")], ["code"])
        self.assertTrue(self.ledger.undone("apt", "vlc"))
        self.ledger.record("apt", "vlc", user=False)
        self.assertEqual((self.ledger.undone("apt", "vlc"), len(self.ledger.items())), (False, 2))
        self.ledger.prune(lambda item: item.name == "vlc")
        self.ledger.version = "9.0.0"
        self.assertEqual(self.ledger.record("apt", "vlc", user=False).version, "0.5.0")        # the first that put it
        self.ledger.cut["system"] = "a run"
        self.ledger.prune(lambda item: item.name == "vlc")           # it may be that run that did not put it
        self.assertFalse(self.ledger.undone("apt", "vlc"))
        del self.ledger.cut["system"]
        self.ledger.record("file", "/home/ana/tour", user=True)
        self.ledger.prune(lambda item: item.name == "/home/ana/tour", ["/home/ana/tour"])      # it had ended: nobody took it out
        self.assertFalse(self.ledger.undone("file", "/home/ana/tour"))
        self.ledger.forget("system")
        self.ledger.record("apt", "gimp", user=False)
        self.ledger.save()
        self.assertFalse(self.m.sys.files.exists(self.m.paths.system_list))

    def test_own_folders(self):
        """Kinobu's own folders and its backups go whole: nothing inside is written down."""
        for path, own in (("/usr/local/share/kinobu/skills/x", True), ("/usr/local/lib/kinobu", True),
                          ("/home/tester/.config/kinobu/look.toml", True), ("/home/tester/.bashrc.kinobu.bak", True),
                          ("/usr/local/share/kinobu-other", False), ("/home/tester/.bashrc", False)):
            self.assertEqual(self.ledger.keeps(path), not own, path)


class TestMerge(unittest.TestCase):
    """Lists Kinobu shares with the user."""

    def test_only_kinobus_changes(self):
        """The user adds and removes items between two runs: only Kinobu's are noted."""
        entry: dict = {}
        merge(entry, ["theirs", "ding"], ["theirs", "dock", "blur"])
        self.assertEqual(entry, {"added": ["dock", "blur"], "taken": ["ding"]})
        # They took "blur" out, put "ding" back and added "new": Kinobu does its part again
        merge(entry, ["theirs", "dock", "ding", "new"], ["theirs", "dock", "new", "blur"])
        self.assertEqual(entry, {"added": ["dock", "blur"], "taken": ["ding"]})

    def test_kinobu_takes_its_own_out(self):
        """An item Kinobu added and later drops is not noted as taken from the user, and the other way round."""
        entry: dict = {}
        merge(entry, [], ["old"])
        merge(entry, ["old", "x"], ["x", "new"])
        self.assertEqual(entry, {"added": ["new"], "taken": []})
        entry = {}
        merge(entry, ["a"], [])
        merge(entry, [], ["a"])
        self.assertEqual(entry, {"added": [], "taken": []})

    def test_json_items(self):
        """Items may be JSON objects (the agents' hooks)."""
        entry: dict = {}
        merge(entry, [{"a": 1}], [{"a": 1}, {"b": [2]}])
        self.assertEqual(entry, {"added": [{"b": [2]}], "taken": []})


def state(world: World) -> dict[str, dict]:
    """Everything the simulated computer can tell: what there is of each kind, and its value."""
    m = world.m
    files, links = {}, {}
    for path in m.root.rglob("*"):
        name = "/" + str(path.relative_to(m.root))
        if path.is_symlink():
            links[name] = m.sys.files.read_link(name)
        elif path.is_file():
            files[name] = path.read_bytes()
    units = {f"{scope}:{n}": s for scope, units in (("system", world.units), ("user", world.user_units),
                                                    ("global", world.global_units)) for n, s in units.items()}
    groups = {f"{member}:{line.split(':')[0]}": True for line in m.sys.files.read_text("/etc/group").splitlines()
              for member in line.split(":")[3].split(",") if member}
    return {"file": files, "link": links, "apt": dict(m.sys.apt.pkgs), "snap": dict.fromkeys(world.snaps),
            "setting": dict(m.sys.dconf.db), "unit": units, "group": groups, "arch": dict.fromkeys(m.sys.apt.foreign, True)}


class TestEverythingIsWrittenDown(unittest.TestCase):
    """A whole install on the simulated Ubuntu, compared with the list (AC5)."""

    def setUp(self):
        """A computer its owner has used, with a driver to install."""
        self.w = World()
        self.addCleanup(self.w.close)
        self.w.drivers = ["nvidia-driver-595"]
        self.w.ctx.chosen.discard("helium")       # so Chrome becomes the default browser
        self.before = state(self.w)
        self.ledger = self.w.ctx.sys.ledger
        self.ledger.open(self.w.ctx.paths, "0.5.0", writing=True)

    def install(self) -> None:
        """Every block, as `kinobu install` runs them."""
        ctx = self.w.ctx
        ctx.blocks = tuple(blocks.MODES[ctx.mode])
        Runner(ctx, blocks.for_mode(ctx.mode)).run()

    def names(self, *kinds: str) -> set[str]:
        """The names of these kinds in the list."""
        return {i.name for i in self.ledger.items(*kinds)}

    def covered(self, path: str) -> bool:
        """True when a path that changed is in the list, inside something of the list or one of Kinobu's."""
        home = "/home/tester/"
        reasons = (
            home + apps.HANDY_STORE,                        # Handy's own settings
            "/var/lib/AccountsService/icons/tester",        # the account picture
            *(home + path for n in self.names("tool") for path in undo.TOOL_PATHS.get(n, ())),        # what a vendor's installer leaves
            *(f"/usr/local/bin/{n}" for n in self.names("tool")),
            remove.GDM_SETTINGS, f"{remove.SPLASH}/kinobu.plymouth",       # what --remove of its tools takes out
            home + ".npmrc" if "npm-prefix" in self.names("choice") else "",
            "/etc/group" if self.names("group") else "",
            "/etc/passwd" if "ollama" in self.names("tool") else "",       # its user, that goes with it
            *(f"/etc/systemd/user/graphical-session.target.wants/{n[7:]}" for n in self.names("unit")
              if n.startswith("global:")))
        trees = self.names("tree") | set(undo.OLLAMA_PATHS if "ollama" in self.names("tool") else ()) | {f"{home}.local/share/gnome-shell/extensions/{n}" for n in self.names("extension")}
        return (self.w.ctx.paths.own(path) or path in reasons or path in self.names("file", "link", "block", "json")
                or any(path.startswith(tree + "/") for tree in trees)
                or any(repo.strays and path.startswith(repo.strays) for repo in catalogue.REPOS))  # what a maker's package leaves: it goes with it

    def test_everything_is_written_down(self):
        """Every difference is in the list or in Kinobu's own folders, and what was there before is not."""
        self.install()
        after = state(self.w)
        differs = {kind: {n for n in {**self.before[kind], **now} if self.before[kind].get(n, 0) != now.get(n, 0)}
                   for kind, now in after.items()}
        self.assertEqual([p for p in differs["file"] | differs["link"] if not self.covered(p)], [])
        self.assertEqual(differs["apt"] - self.w.m.sys.apt.automatic, self.names("apt", "gone", "driver"))
        self.assertEqual(differs["setting"], {i.name for i in self.ledger.items("setting") if not i.data.get("look")})
        differs["group"] = {name for name in differs["group"] if "ollama" not in name}
        for kind in ("snap", "unit", "group", "arch"):
            self.assertEqual(differs[kind], self.names(kind), kind)
        self.assertEqual(self.names("choice"), {"browser", "npm-prefix"})
        self.assertEqual(self.names("extension"), set(desktop.EGO_EXTENSIONS))
        self.assertEqual((self.names("gone"), self.names("driver")), ({"cloud-init"}, {"nvidia-driver-595"}))
        self.assertNotIn("gimp", self.names("apt"))

    def test_what_was_before(self):
        """Values before Kinobu, shared lists with only Kinobu's part, and the program of each thing."""
        self.install()
        find = self.ledger.find
        clock = find("setting", "/org/gnome/desktop/interface/clock-format")
        self.assertEqual((clock.data["was"], clock.data["now"]), ("'12h'", "'24h'"))
        self.assertIsNone(find("setting", "/org/gnome/mutter/dynamic-workspaces").data["was"])
        enabled = find("setting", "/org/gnome/shell/enabled-extensions").data
        self.assertNotIn("mine@tester", enabled["added"])
        self.assertNotIn("ding@rastersoft.com", enabled["added"])
        self.assertIn("shell@kinobu.os", enabled["added"])
        bashrc = find("block", "/home/tester/.bashrc")
        self.assertEqual((bashrc.data["created"], bashrc.data["made"]), (False, ""))
        claude = find("json", "/home/tester/.claude/settings.json")
        self.assertTrue(claude.data["created"])
        self.assertEqual(len(claude.data["keys"]["hooks.Stop"]["added"]), 1)
        self.assertEqual(claude.data["keys"]["verbose"], {"was": None, "now": False})
        self.assertEqual(find("choice", "browser").data, {"was": "firefox_firefox.desktop",
                                                                     "now": "google-chrome.desktop"})
        for kind, name, program in (("apt", "code", "vscode"), ("snap", "pycharm", "pycharm"), ("apt", "geary", "geary"),
                                    ("file", "/etc/apt/sources.list.d/vscode.sources", "vscode"), ("tool", "uv", "uv"),
                                    ("tree", apps.JAVA_DIR, "java"), ("apt", "handy", "handy"), ("tool", "claude", "claude"),
                                    ("unit", "user:ydotool.service", "handy"), ("apt", "lm-studio", "lmstudio")):
            self.assertEqual(find(kind, name).program, program, name)
        self.assertEqual(find("tree", apps.JAVA_DIR).data, {"there": False, "made": "/opt"})

    def test_a_second_run_changes_nothing(self):
        """The list is the same after doing it all again, and after reading it from the disk."""
        self.install()
        first = [i.to_json() for i in self.ledger.items()]
        self.install()
        self.assertEqual([i.to_json() for i in self.ledger.items()], first)
        again = Ledger(self.w.ctx.sys.files)
        self.assertEqual(again.open(self.w.ctx.paths, "0.5.0", writing=False), set())
        self.assertEqual([i.to_json() for i in again.items()], first)

    def test_a_step_cut_halfway(self):
        """What a step did before it failed is in the list on the disk; a package that did not get installed is not."""
        ctx = self.w.ctx

        def half(c) -> None:
            """Write a file, then fail."""
            c.sys.files.put("/etc/kinobu-half.conf", "x")
            raise KinobuError(E_APT, "cut")

        def apt_fails(*args) -> None:
            """APT stops after one of the two packages."""
            on_disk = Ledger(ctx.sys.files)
            on_disk.open(ctx.paths, "0.5.0", writing=False)
            self.assertEqual({i.name for i in on_disk.items("apt")}, {"vlc", "krita"})       # before it starts
            ctx.sys.apt.pkgs["vlc"] = "3.0"
            raise KinobuError(E_APT, "cut")

        steps = [Step("half", "half", lambda c: Change("half"), half, optional=True),
                 Step("apt", "apt", lambda c: Change("apt"), lambda c: c.sys.apt.install(["vlc", "krita"]), optional=True)]
        with mock.patch.object(ctx.sys.apt, "get", apt_fails):
            Runner(ctx, [Block("x", "X", "x", lambda c: steps)]).run()
        on_disk = Ledger(ctx.sys.files)
        on_disk.open(ctx.paths, "0.5.0", writing=False)
        self.assertEqual({i.name for i in on_disk.items()}, {"/etc/kinobu-half.conf", "vlc"})

    def test_packages_that_go_together(self):
        """The packages that went with the one taken out are written down too."""
        apt = self.w.ctx.sys.apt
        apt.needs["cloud-init"], apt.pkgs["yelp"], apt.automatic = {"yelp"}, "1", {"yelp"}
        real, before = apt.get, []

        def get(*args, **kwargs):
            """What the list on the disk says when APT starts: a power cut there would lose it."""
            on_disk = Ledger(self.w.ctx.sys.files)
            on_disk.open(self.w.ctx.paths, "0.5.0", writing=False)
            before.append({i.name for i in on_disk.items("gone")})
            return real(*args, **kwargs)

        with mock.patch.object(apt, "get", get):
            apt.remove(["cloud-init"], purge=True)
        self.assertEqual((before, self.names("gone")), ([{"cloud-init", "yelp"}], {"cloud-init", "yelp"}))
        apt.pkgs.update({"cloud-init": "1", "yelp": "1"})
        for item in self.ledger.items("gone"):
            self.ledger.drop(item)
        with mock.patch.object(apt, "get", side_effect=KinobuError(E_APT, "cut")), self.assertRaises(KinobuError):
            apt.remove(["cloud-init"], purge=True)
        self.assertEqual(self.names("gone"), set())                                      # it did not go after all

    def test_what_was_there_stays(self):
        """A file or a link Kinobu writes over is marked; a JSON file of the user's only names Kinobu's keys."""
        files = self.w.ctx.sys.files
        self.w.m.write("/etc/mine.conf", "mine")
        files.put("/etc/mine.conf", "new")
        self.assertTrue(self.ledger.find("file", "/etc/mine.conf").data["there"])
        self.w.m.write("/home/tester/a.json", '{"a": {"b": 1}, "x.y": 2, "l": []}')
        files.edit_json("/home/tester/a.json", lambda d: {**d, "a": {"b": 3, "c": {"d": 4}}, "x.y": 5})
        data = self.ledger.find("json", "/home/tester/a.json").data
        self.assertEqual(data["keys"], {"a.b": {"was": 1, "now": 3}, "a.c.d": {"was": None, "now": 4},
                                        "x.y": {"was": 2, "now": 5}})
        self.assertFalse(data["created"])


class TestRebuilt(TestEverythingIsWrittenDown):
    """The list made again from the computer (AC8), and what is gone leaves it (AC7)."""

    test_everything_is_written_down = test_what_was_before = test_a_second_run_changes_nothing = None
    test_a_step_cut_halfway = test_packages_that_go_together = test_what_was_there_stays = None

    def setUp(self):
        """The same computer, with its first copy of the settings."""
        super().setUp()
        self.paths = self.w.ctx.paths
        self.w.m.write(f"{self.paths.state}/dconf-20260101-100000.ini", self.w.ctx.sys.dconf.dump("/"))

    def rebuild(self) -> None:
        """Both lists deleted and made again."""
        for path in (self.paths.system_list, self.paths.user_list):
            self.w.m.real(path).unlink()
        self.assertEqual(adopt.open_list(self.w.ctx, writing=True), {"system", "user"})

    def test_rebuilt_as_recorded(self):
        """What is Kinobu's by its name or its content is found again; the settings with what they were."""
        kinds = ("file", "tree", "link", "block", "json", "extension", "unit", "choice", "setting")
        self.install()
        settings = {i.name: i.data for i in self.ledger.items("setting") if not i.data.get("look")}
        recorded = {(i.kind, i.name) for i in self.ledger.items(*kinds) if not i.data.get("look")}
        json_keys = {i.name: i.data["keys"] for i in self.ledger.items("json")}
        self.w.m.sys.apt.automatic = {"curl", "gnome-calculator"}
        self.rebuild()
        self.assertEqual({(i.kind, i.name) for i in self.ledger.items(*kinds) if not i.data.get("look")}, recorded)
        self.assertEqual({i.name: i.data for i in self.ledger.items("setting") if not i.data.get("look")}, settings)
        self.assertEqual({i.name: i.data["keys"] for i in self.ledger.items("json")}, json_keys)
        self.assertEqual({(i.version, i.date) for i in self.ledger.items()}, {(VERSION, "")})
        self.assertFalse(any(i.sure for i in self.ledger.items("apt", "snap", "tool", "extension")))
        self.assertTrue(all(i.sure for i in self.ledger.items("file", "setting", "tree")))
        packages = self.names("apt")
        self.assertLessEqual({"code", "geary", "handy", "gimp"}, packages)
        self.assertFalse({"curl", "gnome-calculator", "cloud-init", "nvidia-driver-595"} & packages)

    def test_kinobus_files_are_not_from_before(self):
        """What a list made again has is Kinobu's, also when a later update writes it anew and finds it there; in the lists
        that an earlier version spoiled that way too."""
        self.install()
        path = str(self.paths.applications / "os.kinobu.Grove.desktop")
        self.rebuild()
        self.w.ctx.sys.files.put(path, "another version")
        item = self.ledger.find("file", path)
        self.assertEqual((item.data["there"], undo.stays(self.w.ctx, item)), (False, ""))
        item.data["there"] = True
        self.assertEqual(undo.stays(self.w.ctx, item), "")
        item.date = "2026-01-01"
        self.assertEqual(undo.stays(self.w.ctx, item), undo.OLDER)

    def test_after_a_run_that_was_cut(self):
        """The power went out before the last things were written down: they are found, against the copy of the settings that
        the run made; what is not Kinobu's stays out, and a program that was there before too."""
        self.install()
        files, dconf, clock = self.w.ctx.sys.files, self.w.ctx.sys.dconf, "/org/gnome/desktop/interface/clock-format"
        lost = [("file", str(self.paths.applications / "os.kinobu.Grove.desktop")), ("setting", clock), ("block", "/home/tester/.bashrc"),
                ("json", "/home/tester/.claude/settings.json"), ("setting", "/org/gnome/desktop/interface/color-scheme")]
        whole = {key: item for lines in self.ledger.lists.values() for key, item in lines.items()}
        copy = dconf.dump("/").replace("clock-format='24h'", "clock-format='12h'")
        self.w.m.write(f"{self.paths.state}/dconf-20260102-100000.ini", copy)
        self.ledger.begin("20260102-100000")
        for key in lost:
            self.ledger.drop(whole[key])
        shared = whole["setting", "/org/gnome/shell/enabled-extensions"].data["added"]
        shared.remove("blur-my-shell@aunetx")
        self.ledger.save()
        dconf.db["/org/gnome/desktop/interface/color-scheme"] = "'prefer-dark'"
        self.assertEqual(adopt.open_list(self.w.ctx, writing=True), set())
        now = {key: item for lines in self.ledger.lists.values() for key, item in lines.items()}
        self.assertEqual(set(now), set(whole))
        self.assertEqual((now["setting", clock].data["was"], now["setting", clock].data["now"]), ("'12h'", "'24h'"))
        self.assertEqual(now["json", lost[3][1]].data["keys"], whole[lost[3]].data["keys"])
        self.assertNotIn(("apt", "gimp"), now)                                # there before, and asked for
        self.assertIn(("tree", "/home/tester/.oh-my-bash"), now)
        self.assertEqual(self.ledger.cut, {"system": "20260102-100000", "user": "20260102-100000"})
        self.ledger.end()
        self.assertEqual(Ledger(files).open(self.paths, VERSION, writing=False), set())

    def test_programs_of_32_bits(self):
        """That they are allowed: found again when Steam is there, and then nobody knows who did it. Announced by a run that was cut before dpkg,
        it is not there, and nobody took it out; taken back by the person, it was them."""
        self.install()
        apt = self.w.m.sys.apt
        for steam, allowed, found in ((True, True, [("i386", False, "steam")]), (False, True, []), (True, False, [])):
            apt.pkgs.pop("steam-launcher", None)
            apt.pkgs.update({"steam-launcher": "1"} if steam else {})
            apt.foreign = {"i386"} if allowed else set()
            self.rebuild()
            self.assertEqual([(item.name, item.sure, item.program) for item in self.ledger.items("arch")], found, (steam, allowed))
            self.assertEqual(("libgl1:i386" in self.names("apt")), steam)
        for cut in (True, False):
            self.ledger.record("arch", "i386", user=False, program="steam")
            self.ledger.begin("20260102-100000") if cut else self.ledger.end()
            self.ledger.save()
            adopt.open_list(self.w.ctx, writing=True)
            self.assertEqual((self.ledger.items("arch"), self.ledger.undone("arch", "i386")), ([], not cut))

    def test_what_an_older_one_could_not_see(self):
        """Back at 0.8.0, a package of 32 bits passes for taken out: the next update has it again. One that the person took out and put again is
        theirs, and one that is not there stays out."""
        self.install()
        name, paths = "steam-libs-i386:i386", self.paths
        for last, there, ours in (("0.8.0", True, True), ("0.8.0", False, False), (VERSION, True, False)):
            with self.subTest(last=last, there=there):
                self.w.m.write(str(paths.system_version), last)
                self.w.m.sys.apt.pkgs.pop(name, None)
                self.w.m.sys.apt.pkgs.update({name: "1"} if there else {})
                self.ledger.lists["system"].pop(("out", f"apt:{name}"), None)
                item = self.ledger.record("apt", name, user=False, program="steam")
                self.ledger.drop(item)
                item.version = VERSION
                self.ledger.lists["system"][("out", f"apt:{name}")] = item.taken_out()
                self.ledger.end()
                adopt.open_list(self.w.ctx, writing=True)
                found = self.ledger.find("apt", name)
                self.assertEqual((found is not None, self.ledger.undone("apt", name)), (ours, not there))
                self.assertEqual(found.program if found else "steam", "steam")

    def test_what_cannot_be_known_stays(self):
        """snapd that starts again, a session without systemd, dpkg that is broken: it is not that everything is gone."""
        self.install()
        sys, first = self.w.ctx.sys, [i.to_json() for i in self.ledger.items()]
        silent = {"side_effect": KinobuError(E_APT, "it does not answer")}
        with mock.patch.object(sys, "all_snaps", **silent), mock.patch.object(sys, "unit_state", **silent), \
                mock.patch.object(sys.apt, "all_there", **silent), mock.patch.object(sys, "choice", lambda what: "" if what == "browser" else "/home/tester/.local"):
            adopt.open_list(self.w.ctx, writing=True)
        self.assertEqual([i.to_json() for i in self.ledger.items()], first)

    def test_lost_in_a_first_install(self):
        """The power went out in a first install and the list is empty: what was done before is found again, though no
        version was set up yet."""
        self.install()
        for part in ("system", "user"):
            self.w.m.real(adopt.version_file(self.w.ctx, part)).unlink()
        self.w.m.write(str(self.paths.system_list), "")
        self.assertEqual(adopt.open_list(self.w.ctx, writing=True), {"system"})
        self.assertIn("/etc/xdg/autostart/kinobu-user.desktop", self.names("file"))

    def test_gone_by_hand(self):
        """A package, a file and a service changed by hand leave the list at the next run."""
        self.install()
        del self.w.m.sys.apt.pkgs["code"]
        self.w.m.real(apps_retry := "/home/tester/" + services.RETRY_FILE).unlink()
        self.w.m.real(alone := "/etc/udev/rules.d/60-uinput-uaccess.rules").unlink()
        self.w.m.real(apps_retry).parent.rmdir()
        self.w.user_units["ydotool.service"] = "disabled"
        self.w.m.sys.apt.pkgs["cloud-init"] = "25.4"
        adopt.open_list(self.w.ctx, writing=True)
        self.assertNotIn("code", self.names("apt"))
        self.assertNotIn(apps_retry, self.names("file"))
        self.assertNotIn(alone, self.names("file"))
        self.assertLessEqual({"apt:code", f"file:{apps_retry}", f"file:{alone}", "unit:user:ydotool.service", "gone:cloud-init"}, self.names("out"))
        self.assertNotIn("user:ydotool.service", self.names("unit"))
        self.assertEqual(self.names("gone"), set())
        self.assertIn("vlc", self.names("apt"))
        self.assertIn("/home/tester/.bashrc", self.names("block"))

    def test_what_the_person_had(self):
        """On a fresh computer nothing is taken for Kinobu's: not GIMP, nor an agent that was there."""
        self.w.home(".local/bin").mkdir(parents=True)
        self.w.home(".local/bin/claude").write_text("theirs")
        self.assertEqual(adopt.open_list(self.w.ctx, writing=True), set())
        self.assertEqual(self.ledger.items(), [])
        self.install()
        self.assertNotIn("gimp", self.names("apt"))
        self.assertEqual(self.names("tool"), {"uv", "ollama"})


class TestKinobuList(unittest.TestCase):
    """`kinobu list` on the simulated Ubuntu (AC10 to AC12)."""

    def setUp(self):
        """A computer where Kinobu is not yet."""
        self.w = World()
        self.addCleanup(self.w.close)

    def shown(self, *extra: str) -> str:
        """What the command prints; it runs nothing as root and writes nothing."""
        sys = self.w.ctx.sys
        files = {p: p.read_bytes() for p in self.w.m.root.rglob("*") if p.is_file()}
        sys.ui.out, calls = io.StringIO(), len(sys.proc.calls)
        self.assertEqual(cli.run_command("list", list(extra), sys.ui, sys, self.w.ctx.paths), 0)
        self.assertEqual([argv for argv, root in sys.proc.calls[calls:] if root], [])
        self.assertEqual({p: p.read_bytes() for p in self.w.m.root.rglob("*") if p.is_file()}, files)
        return " ".join(sys.output().split())

    def install(self) -> None:
        """Every block, with the list open."""
        ctx = self.w.ctx
        ctx.chosen.discard("helium")
        ctx.sys.ledger.open(ctx.paths, VERSION, writing=True)
        ctx.blocks = tuple(blocks.MODES[ctx.mode])
        Runner(ctx, blocks.for_mode(ctx.mode)).run()

    def test_without_kinobu(self):
        """Nothing there: one line."""
        self.assertIn("Kinobu has not installed anything on this computer.", self.shown())

    def test_after_an_install(self):
        """Each section, in plain words."""
        self.install()
        text = self.shown()
        today = date.today()
        for part in (f"What Kinobu {VERSION} has put on this computer", "● Development base build-essential nodejs",
                     f"● VS Code {today.day} {today:%b %Y}", "● PyCharm snap", "● Java (GraalVM)", "GNOME extensions ● caffeine, clip",
                     "● openvpn turned off", "● ydotool turned on", "● Default browser Google Chrome",
                     "● npm global tools in ~/.local", "● Groups adm (reads the system logs)",
                     "Taken out of Ubuntu ● Programs cloud-init ● To bring them back sudo apt install cloud-init",
                     "settings of yours kinobu list all shows them"):
            self.assertIn(part, text)
        for absent in ("may be older", "kinobu-login-screen", "Your settings", "made from what is", "GIMP"):
            self.assertNotIn(absent, text)

    def test_what_was_taken_out(self):
        """What the person took out is said, with the way to have it again; nothing of it is said before."""
        self.install()
        self.assertNotIn("You took it out", self.shown())
        del self.w.m.sys.apt.pkgs["fzf"]
        self.w.home(".claude/agents/kinobu-inspector.md").unlink()
        self.w.home(".claude/CLAUDE.md").write_text("Mine\n")
        text = self.shown().partition("You took it out, and an update leaves it so")[2]
        for part in ("● fzf", "● Kinobu's part of ~/.claude/CLAUDE.md", "● ~/.claude/agents/kinobu-inspector.md", "● To have it back kinobu install"):
            self.assertIn(part, text)

    def test_everything(self):
        """Each file and each setting, with what it was and what it is."""
        self.install()
        text = self.shown("all")
        for part in ("Files for every user", "/usr/local/bin/kinobu", "Your files", "~/.bashrc", "Your settings",
                     "/org/gnome/desktop/interface/clock-format '12h' → '24h'", "dynamic-workspaces (not set) → false",
                     "enabled-extensions + ubuntu-dock@ubuntu.com"):
            self.assertIn(part, text)

    def test_what_only_an_older_one_put(self):
        """The list made again on a computer that had the other extension of the wallpapers: it is known as Kinobu's, to go with it."""
        self.install()
        ctx = self.w.ctx
        enabled = "/org/gnome/shell/enabled-extensions"
        self.w.m.write(str(desktop.extension_folder(ctx, ORIGINAL) / "metadata.json"), "{}")
        db = self.w.m.sys.dconf.db
        db[EACH], db[enabled] = "['file:///one.jpg']", to_gvariant([*from_gvariant(db[enabled]), ORIGINAL])
        there = adopt.found(ctx, "user")
        self.assertEqual((there["extension", ORIGINAL].program, there["setting", EACH].data), ("extensions", {"look": True, "was": None}))
        self.assertIn(ORIGINAL, there["setting", enabled].data["added"])

    def test_without_the_list(self):
        """A computer that comes from 0.4.0: the list it would make, and a note that says so."""
        self.install()
        for path in (self.w.ctx.paths.system_list, self.w.ctx.paths.user_list):
            self.w.m.real(path).unlink()
        text = self.shown()
        self.assertIn("This list was made from what is on the computer now", text)
        self.assertIn("Programs that may be older than Kinobu", text)


if __name__ == "__main__":
    unittest.main()
