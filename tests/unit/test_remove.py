"""`kinobu remove` on the simulated Ubuntu: the computer from before the install (specs/remove/)."""

import contextlib
import itertools
import os
import socket
import time
import unittest
from unittest import mock

from kinobu import blocks, check, cli, removal
from kinobu.blocks import desktop, remove, services
from kinobu.engine.runner import Runner
from kinobu.engine.step import INSTALL, REMOVE, REMOVE_USER, USER, USER_UPDATE, Block
from kinobu.errors import KinobuError
from kinobu.look.wallpapers import EACH, ORIGINAL
from kinobu.system.dconf import from_gvariant, to_gvariant
from kinobu.willow import memory
from tests.unit.fake import HOME
from tests.unit.world import World

EVERYTHING = {"cli", "terminal", "devbase", "gnomeapps", "geary", "helpers", "handy", "java", "uv", "extensions", "looks", "support",
              "screentext"}
BY_DEFAULT = {"extensions", "looks", "support", "screentext"}
UBUNTU = {"/usr/local", "/usr/local/bin", "/usr/local/lib", "/usr/local/share", "/etc/systemd", "/etc/systemd/user",
          "/etc/systemd/user/graphical-session.target.wants",
          *(f"{HOME}/{f}" for f in (".config", ".local/bin", ".local/state", ".local/state/kinobu"))}    # a real one has them
STATE = f"{HOME}/.local/state/kinobu/"
RUNS = itertools.count(1)


def state_of(world: World) -> dict:
    """The whole computer: its files, packages, snaps, units, groups and settings."""
    root = world.m.root
    return {
        "files": {"/" + str(p.relative_to(root)): str(p.readlink()).encode() if p.is_symlink() else p.read_bytes()
                  for p in root.rglob("*") if p.is_file() or p.is_symlink()},
        "folders": {"/" + str(p.relative_to(root)) for p in root.rglob("*") if p.is_dir() and not p.is_symlink()},
        "packages": set(world.m.sys.apt.pkgs), "architectures": set(world.m.sys.apt.foreign), "snaps": set(world.snaps), "settings": dict(world.m.sys.dconf.db),
        "units": {u: s for u, s in world.units.items() if s != "disabled"}, "browser": world.browser, "npm": world.npm_prefix,
        "user units": {u for u, s in world.user_units.items() if s == "enabled"},
        "global units": {u for u, s in world.global_units.items() if s == "enabled"},
    }


def run(world: World, mode: str, chosen: set[str] | None = None) -> Runner:
    """A whole run of a mode, with its list open, the way cli.apply does it."""
    ctx = world.ctx
    ctx.mode = mode
    if chosen is not None:
        ctx.chosen = set(chosen)
    ctx.sys.files.system_writes = mode not in (REMOVE_USER, USER, USER_UPDATE)
    chain = blocks.for_mode(mode)
    ctx.blocks = tuple(b.name for b in chain)
    runner = Runner(ctx, chain)
    cli.work(ctx, runner, f"20260101-{next(RUNS):06d}")
    return runner


class RemoveTest(unittest.TestCase):
    """A computer with Kinobu and, from before it, things of the person's own."""

    def setUp(self):
        """The computer before, and an install with the whole menu."""
        self.w = World()
        self.addCleanup(self.w.close)
        self.sys, self.files = self.w.ctx.sys, self.w.ctx.sys.files
        self.menu = set(self.w.ctx.chosen)
        self.before = state_of(self.w)
        run(self.w, INSTALL)
        self.report = self.sys.ui.report
        self.assertEqual(self.report.warnings, [])
        self.sys.net.got.clear()

    def same_as_before(self) -> None:
        """The computer is the one from before the install, with these exceptions."""
        after, before = state_of(self.w), self.before
        left = {p for p in after["files"] if p not in before["files"] and not p.startswith(STATE)}
        self.assertEqual(left, {
            "/var/lib/AccountsService/icons/tester",                       # the account picture is the person's now
            f"{HOME}/.local/share/com.pais.handy/settings_store.json",     # each program's own data stays
        } & left)
        self.assertEqual({p: after["files"].get(p) for p in before["files"]}, before["files"])
        empty = {f for f in after["folders"] - before["folders"] - UBUNTU if f.startswith((HOME, "/usr/local", "/etc"))}
        self.assertEqual({f for f in empty if not any(p.startswith(f + "/") for p in after["files"])}, set())
        self.assertEqual(before["packages"] - after["packages"], {"cloud-init"})     # Kinobu's cleaning: the end says how
        self.assertEqual(after["packages"] - before["packages"], set())
        for what in ("architectures", "snaps", "settings", "units", "browser", "npm", "user units", "global units"):
            self.assertEqual(after[what], before[what], what)


class TestEverything(RemoveTest):
    """With every program ticked."""

    def test_the_computer_from_before(self):
        """Nothing is left, nothing is downloaded, nothing is said to stay (AC11, AC12)."""
        run(self.w, REMOVE, self.menu | EVERYTHING)
        self.same_as_before()
        self.assertEqual(self.sys.net.got, [])
        self.assertEqual((self.report.stays, self.report.settings_kept, self.report.warnings), ([], 0, []))
        self.assertIn("the start-up screen", self.report.reboots)
        self.assertTrue(any("install --no-install-recommends cloud-init" in s for s in self.report.next_steps))
        self.assertEqual([i for i in self.sys.ledger.items()], [])

    def test_the_settings_go_back_as_one_change(self):
        """One change for the extensions and one for all the rest: many, one after the other, can stop GNOME for ever."""
        real, changes = self.sys.dconf._change, []
        with mock.patch.object(self.sys.dconf, "_change", lambda change: changes.append(dict(change)) or real(change)), \
                mock.patch.object(self.sys.dconf, "_set", wraps=self.sys.dconf._set) as one, \
                mock.patch.object(self.sys.dconf, "_unset", wraps=self.sys.dconf._unset) as other:
            run(self.w, REMOVE, self.menu | EVERYTHING)
        self.assertLessEqual(len(changes), 3)
        self.assertLessEqual(set(changes[0]), set(desktop.EXTENSION_KEYS))
        self.assertGreater(len(changes[1]), 50)
        self.assertEqual(one.call_count + other.call_count, sum(map(len, changes)))           # none of them alone
        self.same_as_before()

    def test_the_look_is_not_put_on_again(self):
        """GNOME's mode and its wallpaper go back while Kinobu's extension may be there: with no note of the mode that is dressed it asks
        for nothing, and with no list of the wallpapers it writes none."""
        notes, real, there = [f"{STATE}look.mode", f"{STATE}wallpapers.json"], self.sys.dconf._change, []
        self.files.put_user(notes[0], "dark\n")
        self.files.put_user(notes[1], '{"each": ["file:///one.jpg"]}')
        with mock.patch.object(self.sys.dconf, "_change", lambda change: there.append(any(map(self.files.exists, notes))) or real(change)):
            run(self.w, REMOVE, self.menu | EVERYTHING)
        self.assertEqual(set(there), {False})
        self.same_as_before()

    def test_the_wallpaper_of_each_workspace(self):
        """The list goes with Kinobu, and so does the other extension that did it before 0.7.1, with its setting (AC8 of specs/wallpapers)."""
        ledger = self.sys.ledger
        self.files.put_user(f"{STATE}wallpapers.json", '{"each": []}')
        self.w.m.write(str(desktop.extension_folder(self.w.ctx, ORIGINAL) / "metadata.json"), "{}")
        self.sys.dconf.db[EACH] = "['file:///one.jpg']"
        ledger.record("extension", ORIGINAL, user=True, program="extensions")
        ledger.record("setting", EACH, user=True, look=True, was=None)
        ledger.save()
        run(self.w, REMOVE, self.menu | EVERYTHING)
        self.assertFalse(self.files.exists(f"{STATE}wallpapers.json"))
        self.same_as_before()

    def test_an_extension_that_was_the_only_one(self):
        """In GNOME's list there is nothing but what Kinobu put: it is left empty. One that it brought goes from it with its folder, though a way
        back (`kinobu rollback`) had made it look like the person's; one of before Kinobu stays."""
        enabled, uuid = desktop.EXTENSION_KEYS[0], desktop.EGO_EXTENSIONS[0]
        for theirs in ([], ["old@theirs"]):
            self.setUp()
            ledger = self.sys.ledger
            item = ledger.find("setting", enabled)
            item.data["added"] = [one for one in item.data["added"] if one != uuid]
            item.data["taken"] = [uuid, *theirs]
            ledger.save()
            self.sys.dconf.db[enabled] = to_gvariant([*item.data["added"], uuid])
            run(self.w, REMOVE, self.menu | EVERYTHING)
            self.assertEqual((from_gvariant(self.sys.dconf.db[enabled]), self.report.warnings), (theirs, []))

    def test_the_terminal_colours(self):
        """Kinobu's palette leaves the terminal's profiles, also when Kinobu made them; the person's stays."""
        profiles = "/org/gnome/Ptyxis/Profiles"
        self.sys.dconf.db.update({f"{profiles}/a1/palette": "'kinobu-kinobu'", f"{profiles}/b2/palette": "'gnome'"})
        run(self.w, REMOVE, self.menu | EVERYTHING)
        self.assertEqual({k: v for k, v in self.sys.dconf.db.items() if k.startswith(profiles)},
                         {f"{profiles}/b2/palette": "'gnome'"})

    def test_cut_at_every_block(self):
        """Cut at each block in turn and run again: the same end (AC13)."""
        for index in range(len(remove.BLOCKS)):
            with self.subTest(block=index):
                self.setUp()

                def fail(ctx, whole=remove.BLOCKS[index]):
                    """The first step of the block's, then the power goes out."""
                    yield next(iter(whole.steps(ctx)))
                    raise KinobuError("E-TEST", "cut")

                cut = [*remove.BLOCKS]
                cut[index] = Block("cut", "", "", fail)
                with mock.patch.object(remove, "BLOCKS", tuple(cut)), self.assertRaises(KinobuError):
                    run(self.w, REMOVE, self.menu | EVERYTHING)
                run(self.w, REMOVE, self.menu | EVERYTHING)
                self.same_as_before()

    def test_cut_in_the_middle_of_a_thing(self):
        """Its file is out and its folder is not, a tool is halfway, the packages are out and what they leave is not: the next run
        ends it. (Each of the 704 changes of a removal was cut so, by hand, on 2026-12-23.)"""
        real = {"unlink": os.unlink, "rmdir": os.rmdir}

        def cut_after(last: str) -> None:
            """A removal where the person presses Ctrl+C just after this goes."""
            def patched(name: str):
                def goes(path, *args, **kwargs) -> None:
                    real[name](path, *args, **kwargs)
                    if str(path).endswith(last):
                        raise KeyboardInterrupt
                return goes
            get = self.sys.apt.get

            def packages(*args: str) -> None:
                get(*args)
                if last in args:
                    raise KeyboardInterrupt
            with mock.patch.object(os, "unlink", patched("unlink")), mock.patch.object(os, "rmdir", patched("rmdir")), \
                    mock.patch.object(self.sys.apt, "get", packages), self.assertRaises(KeyboardInterrupt):
                run(self.w, REMOVE, self.menu | EVERYTHING)

        for last in ("/etc/udev/rules.d", "/ydotool.service.d", "/uv-receipt.json", "/lib/ollama", "/.bashrc.kinobu.bak", "purge"):
            with self.subTest(last=last):
                self.setUp()
                cut_after(last)
                run(self.w, REMOVE, self.menu | EVERYTHING)
                self.same_as_before()

    def test_install_again(self):
        """An install afterwards is like the first one, and the old copies of the settings keep apart (AC17)."""
        self.w.m.write(f"{STATE}dconf-1.ini", "old")
        run(self.w, REMOVE, self.menu | EVERYTHING)
        self.assertTrue(self.files.exists(f"{STATE}old-dconf-1.ini"))
        clock = "/org/gnome/desktop/interface/clock-format"
        self.sys.dconf.db[clock] = "'mine'"
        run(self.w, INSTALL, self.menu)
        self.assertEqual(self.report.warnings, [])
        run(self.w, REMOVE, self.menu | EVERYTHING)
        self.assertEqual(self.sys.dconf.db[clock], "'mine'")


class TestByDefault(RemoveTest):
    """With the answers that come by default: the programs stay."""

    def test_what_the_user_changed_stays(self):
        """Another install leaves the dock and the settings moved after the first one as they are."""
        run(self.w, INSTALL)
        dconf = self.w.ctx.sys.dconf
        mine = {"/org/gnome/shell/favorite-apps": "['my-app.desktop', 'org.gnome.Nautilus.desktop']",
                "/org/gnome/desktop/interface/clock-format": "'12h'"}
        for key, value in mine.items():
            self.assertNotIn(dconf.read(key), ("", value))
            dconf.db[key] = value                                   # GNOME does it: not in Kinobu's list
        run(self.w, INSTALL)
        self.assertEqual({key: dconf.read(key) for key in mine}, mine)
        self.assertEqual(dconf.read("/org/gnome/mutter/dynamic-workspaces"), "false")

    def test_a_full_disk(self):
        """What weighs goes before anything is written; it does not touch what is not Kinobu's."""
        voice, cache, real = f"{HOME}/.local/share/kinobu/voice/piper", f"{HOME}/.cache/kinobu/java.part", self.files.put_lasting
        for path in (voice, cache, f"{HOME}/.cache/theirs/x", f"{HOME}/.cache/kinobu-notify/x", f"{HOME}/.cache/kinobu-willow/x"):
            self.w.m.write(path, "x")
        there = []
        with mock.patch.object(self.files, "put_lasting", lambda path, *args, **kw: there.append(self.files.exists(voice) or self.files.exists(cache))
                               or real(path, *args, **kw)):
            run(self.w, REMOVE, BY_DEFAULT)
        self.assertEqual((set(there), [name for name in self.files.listdir(f"{HOME}/.cache") if name.startswith(("kinobu", "theirs"))]),
                         ({False}, ["theirs"]))

    def test_a_command_with_its_name(self):
        """Only Kinobu's own commands go, and the ones of an older version, which are in the list."""
        for name in ("kinobu-backup", "kinobuki", "kinobu-older"):
            self.w.m.write(f"/usr/local/bin/{name}", "x")
        self.sys.ledger.record("file", "/usr/local/bin/kinobu-older", user=False)
        self.sys.ledger.save()
        run(self.w, REMOVE, self.menu | EVERYTHING)
        self.assertEqual(self.files.listdir("/usr/local/bin"), ["kinobu-backup", "kinobuki"])
        self.assertFalse(self.files.exists("/usr/local/share/kinobu"))

    def test_programs_stay(self):
        """The programs stay whole, with their sources, and what makes them work (AC9)."""
        run(self.w, REMOVE, BY_DEFAULT)
        for package in ("google-chrome-stable", "code", "handy"):
            self.assertIn(package, self.sys.apt.pkgs)
        self.assertNotIn("papirus-icon-theme", self.sys.apt.pkgs)
        for path in ("/etc/apt/sources.list.d/vscode.sources", "/etc/udev/rules.d/60-uinput-uaccess.rules"):
            self.assertTrue(self.files.exists(path), path)
        self.assertEqual(self.w.user_units["ydotool.service"], "enabled")
        self.assertIn("export JAVA_HOME=/opt/java/", self.files.read_text(f"{HOME}/.bashrc"))
        self.assertFalse(self.files.exists("/usr/local/share/kinobu") or self.files.exists("/usr/local/bin/kinobu"))
        self.assertEqual(self.report.stays, [])

    def test_what_the_person_changed(self):
        """A file and a setting changed after Kinobu stay, and the end says so (AC5, AC14)."""
        clock = "/org/gnome/desktop/interface/clock-format"
        self.sys.dconf.db[clock] = "'mine'"
        changed = next(i.name for i in self.sys.ledger.items("file") if not i.program and i.name.startswith(HOME))
        self.w.m.write(changed, "mine")
        run(self.w, REMOVE, BY_DEFAULT)
        self.assertEqual(self.sys.dconf.db[clock], "'mine'")
        self.assertEqual(self.files.read_text(changed), "mine")
        self.assertEqual(self.report.stays, [f"~{changed.removeprefix(HOME)}: you changed it"])
        self.sys.ui.summary(None, None, self.w.ctx.paths.home)
        self.assertIn("1 GNOME setting(s) that you changed yourself", self.sys.output())

    def test_own_pictures_stay(self):
        """The person's own themes and pictures stay when they are not ticked, and only them."""
        folder = f"{HOME}/.local/share/kinobu/wallpapers"
        for name in ("mine.jpg", "factory.jpg"):
            self.w.m.write(f"{folder}/{name}", "x")
        self.w.ctx.kept = (f"{folder}/mine.jpg",)
        run(self.w, REMOVE, BY_DEFAULT)
        self.assertEqual(self.files.listdir(f"{HOME}/.local/share/kinobu"), ["wallpapers"])
        self.assertEqual(self.files.listdir(folder), ["mine.jpg"])

    def test_a_needed_package_stays(self):
        """One that would take the desktop stays, and the end says which and why (AC10)."""
        self.sys.apt.pkgs["gdm3"] = "50"
        self.sys.apt.needs = {"papirus-icon-theme": {"gdm3"}}
        run(self.w, REMOVE, BY_DEFAULT)
        self.assertIn("papirus-icon-theme", self.sys.apt.pkgs)
        self.assertEqual(self.report.stays, ["papirus-icon-theme: gdm3 needs it"])

    def test_plan(self):
        """`plan` changes nothing and says what would stay."""
        self.sys.dconf.db["/org/gnome/desktop/interface/clock-format"] = "'mine'"
        ctx, before = self.w.ctx, state_of(self.w)
        ctx.mode, ctx.plan, ctx.chosen = REMOVE, True, set(BY_DEFAULT)
        runner = Runner(ctx, blocks.for_mode(REMOVE))
        runner.run()
        self.assertGreater(runner.planned, 10)
        self.assertEqual(state_of(self.w), before)
        self.assertEqual(self.report.settings_kept, 1)


class TestOneUser(RemoveTest):
    """`kinobu remove user`."""

    def test_only_the_home(self):
        """Nothing outside the home changes, no password is asked, and the mark is there (AC1, AC16)."""
        self.w.m.write(f"{HOME}/.config/kinobu/willow-memory.md", "- what Willow was asked to remember\n")
        before = state_of(self.w)
        self.sys.proc.calls.clear()
        run(self.w, REMOVE_USER, BY_DEFAULT)
        after = state_of(self.w)
        self.assertEqual([argv for argv, root in self.sys.proc.calls if root], [])
        for what in ("packages", "snaps", "units", "global units"):
            self.assertEqual(after[what], before[what])
        self.assertEqual({p: t for p, t in after["files"].items() if not p.startswith(HOME)},
                         {p: t for p, t in before["files"].items() if not p.startswith(HOME)})
        self.assertEqual(self.files.listdir(f"{HOME}/.config/kinobu"), ["removed"])
        self.assertIn("export JAVA_HOME=", self.files.read_text(f"{HOME}/.bashrc"))
        self.assertEqual(self.report.stays, [])
        again = run(self.w, REMOVE_USER, BY_DEFAULT)
        self.assertEqual([i for i, always in again.applied if not always], [])
        self.assertEqual(self.files.listdir(f"{HOME}/.config/kinobu"), ["removed"])

    def test_install_brings_it_back(self):
        """A later run of Kinobu's deletes the mark."""
        run(self.w, REMOVE_USER, BY_DEFAULT)
        run(self.w, INSTALL, self.menu)
        self.assertFalse(self.files.exists(f"{HOME}/.config/kinobu/removed"))


class TestTheCommand(RemoveTest):
    """The question, the screen and the modes (AC1 to AC4, AC15, AC18)."""

    def setUp(self):
        """The computer is in order, there is a terminal and every Enter is pressed."""
        super().setUp()
        self.asked = []
        self.enter = [True, True]
        self.ticked = None
        self.w.proc.on("getent", out=f"root:x:0:0::/root:/bin/sh\ntester:x:1000:1000::{HOME}:/bin/bash\n"
                       "ana:x:1001:1001::/home/ana:/bin/bash\nluis:x:1002:1002::/home/luis:/bin/bash\n")
        self.w.proc.on("test", "-f", "/home/luis/.config/kinobu/version", code=1)
        self.w.proc.commands.add("dconf")
        for patch in (mock.patch.object(cli, "requirements", lambda *a, **k: []),
                      mock.patch.object(cli, "has_tty", lambda: True),
                      mock.patch.object(cli, "wait_enter", lambda ui, text: self.enter.pop(0)),
                      mock.patch.object(removal.cl, "checklist", self.checklist),
                      mock.patch.object(cli, "only_one", lambda *a, **k: contextlib.nullcontext()),
                      mock.patch.object(Runner, "start_log")):
            patch.start()
            self.addCleanup(patch.stop)
        self.choose = removal.choose
        patch = mock.patch.object(removal, "choose", lambda ui, ctx: self.choose(ui, ctx, self.checklist))
        patch.start()
        self.addCleanup(patch.stop)

    def checklist(self, ui, title, text, step, items):
        """The person leaves the ticks as they come, or sets their own; None quits."""
        self.asked = items
        if self.ticked == "quit":
            return removal.cl.QUIT, []
        return 0, [i.id for i in items if i.on and not i.heading] if self.ticked is None else self.ticked

    def command(self, *words: str) -> int:
        """Run it the way main() does."""
        command, extra = cli.parse(list(words))
        with mock.patch.object(cli, "copy_settings", return_value=None):
            return cli.run_command(command, extra, self.sys.ui, self.sys, self.w.ctx.paths)

    def lines(self) -> dict[str, list[str]]:
        """The question's headings with the ids under each."""
        out: dict[str, list[str]] = {}
        for item in self.asked:
            if item.heading:
                out[item.label] = []
            else:
                out[list(out)[-1]].append(item.id)
        return out

    def test_the_question(self):
        """Only what nobody else uses is ticked."""
        self.w.own = [f"{HOME}/.config/kinobu/themes/a", f"{HOME}/.local/share/kinobu/wallpapers/b.jpg",
                      f"{HOME}/.local/share/kinobu/wallpapers/c.jpg"]
        self.enter = [True, False]
        self.assertEqual(self.command("remove"), cli.EXIT_CANCELLED)
        lines = self.lines()
        self.assertEqual(set(lines["Only Kinobu uses these"]), BY_DEFAULT | {"face"})
        self.assertTrue({"chrome", "claude", "java", "handy", "ollama"} <= set(lines["Programs"]))
        self.assertNotIn("They may be older than Kinobu", lines)
        self.assertEqual({i.id for i in self.asked if i.on}, BY_DEFAULT | {"face"})
        self.assertEqual(self.asked[-1].desc, "1 theme, 2 pictures")
        self.assertIn("ana also uses Kinobu here", self.sys.output())
        self.assertNotIn("luis", self.sys.output())
        self.assertNotIn("Willow to remember", self.sys.output())

    def test_the_memory_is_named(self):
        """What Willow remembers goes with Kinobu: the screen says so before anything changes."""
        self.w.m.real(f"{HOME}/.config/kinobu/{memory.PLACE.name}").write_text("- x\n")
        self.enter = [True, False]
        self.assertEqual(self.command("remove"), cli.EXIT_CANCELLED)
        self.assertIn("What you asked Willow to remember", self.sys.output())

    def test_the_face_is_named(self):
        """It needs root to go, and this command has none: it stays, and goes on opening their screen."""
        version, self.enter = self.sys.apt.pkgs.pop("kinobu-face"), [True, False]
        self.assertEqual(self.command("remove", "user"), cli.EXIT_CANCELLED)
        self.assertNotIn("Your face", self.sys.output())
        self.sys.apt.pkgs["kinobu-face"], self.enter = version, [True, False]
        self.assertEqual(self.command("remove", "user"), cli.EXIT_CANCELLED)
        self.assertIn("Your face", self.sys.output())

    def test_their_own_themes_cannot_be_asked(self):
        """They would go without a word: all that there are stay, as when they are theirs. A name with an odd character is one name."""
        answer, folder = self.w.proc.handler, f"{HOME}/.local/share/kinobu/wallpapers"
        self.w.own, self.enter = [f"{folder}/a\u2028/b.jpg"], [True, False]
        self.command("remove")
        self.assertEqual(self.asked[-1].desc, "1 picture")
        for name in ("mine.jpg", "factory.jpg"):
            self.w.m.write(f"{folder}/{name}", "x")
        self.w.proc.handler = lambda argv: (1, "") if argv[-2:] == ["theme", removal.OWN] else answer(argv)
        self.enter = [True, True]
        self.assertEqual(self.command("remove"), 0)
        self.assertEqual(self.asked[-1].desc, "2 pictures")
        self.assertEqual(self.files.listdir(folder), ["factory.jpg", "mine.jpg"])

    def test_leaving_it(self):
        """Q at any point: nothing has changed; no terminal: it says so."""
        before = state_of(self.w)
        for enter, ticked in (([False], None), ([True], "quit"), ([True, False], None)):
            self.enter, self.ticked = enter, ticked
            self.assertEqual(self.command("remove"), cli.EXIT_CANCELLED)
        with mock.patch.object(cli, "has_tty", lambda: False), self.assertRaises(KinobuError) as error:
            self.command("remove")
        self.assertEqual(error.exception.code, "E-TTY")
        self.assertEqual(self.command("plan", "remove"), 0)
        self.assertEqual(self.command("plan", "remove", "user"), 0)
        self.assertEqual(state_of(self.w), before)

    def test_whole(self):
        """Everything ticked: the computer from before; a second time there is nothing to take out."""
        self.ticked = sorted(self.menu | EVERYTHING)
        self.assertEqual(self.command("remove"), 0)
        self.same_as_before()
        for words in (("remove",), ("remove", "user")):
            with self.assertRaises(KinobuError) as error:
                self.command(*words)
            self.assertIn("there is nothing to take out", error.exception.message)

    def test_what_they_had_taken_out(self):
        """What the person took out by hand before is not looked for, and the folders that were made for it go, empty as they are."""
        paths = [f"{HOME}/{path}" for path in (".claude/agents/kinobu-inspector.md", services.RETRY_FILE)] + [services.UINPUT_RULE]
        for path in paths:
            self.w.m.real(path).unlink()
        del self.sys.apt.pkgs["fzf"]
        self.ticked = sorted(self.menu | EVERYTHING)
        self.assertEqual(self.command("remove"), 0)
        self.assertEqual([path for path in paths if self.w.m.real(path).parent.exists()], [])
        self.same_as_before()

    def test_without_the_list(self):
        """A computer set up by 0.4.0: the list is made from what is there, and its programs are not ticked (AC15)."""
        for path in (self.w.ctx.paths.system_list, self.w.ctx.paths.user_list):
            self.w.m.real(path).unlink()
        self.ticked = sorted(self.menu | EVERYTHING)
        self.assertEqual(self.command("remove"), 0)
        self.assertIn("chrome", self.lines()["They may be older than Kinobu"])
        self.assertEqual([i.id for i in self.asked if i.on], [])
        self.assertFalse(self.files.exists("/usr/local/share/kinobu"))
        self.assertNotIn("kinobu", self.files.read_text(f"{HOME}/.bashrc"))
        self.assertNotIn("handy", self.sys.apt.pkgs)

    def test_the_computer_lost_it(self):
        """Another person took Kinobu out: one's own part can still go (AC18)."""
        self.files.remove("/usr/local/share/kinobu")
        self.assertEqual(self.command("remove", "user"), 0)
        self.assertEqual(self.files.listdir(f"{HOME}/.config/kinobu"), ["removed"])
        self.assertNotIn("# >>> kinobu", self.files.read_text(f"{HOME}/.bashrc"))
        self.assertTrue(all(i.heading or i.id in ("claude", "uv", "extensions") for i in self.asked))


class TestRequirements(unittest.TestCase):
    """What a removal asks of the computer."""

    def test_full_disk_and_no_internet(self):
        """Neither matters (AC12), nor a Kinobu that is not there."""
        world = World()
        self.addCleanup(world.close)
        world.proc.on("dpkg", out="amd64\n")
        sys = world.ctx.sys
        env = {"XDG_CURRENT_DESKTOP": "ubuntu:GNOME", "WAYLAND_DISPLAY": "wayland-0"}
        with mock.patch.dict("os.environ", env), mock.patch.object(check, "free_gb", lambda sys: 0):
            world.m.write("/etc/os-release", "ID=ubuntu\nVERSION_ID=26.04\n")
            fails = check.requirements(sys.ui, sys, world.ctx.paths, True, lambda: False, light=True)
            self.assertEqual(fails, [])
            self.assertTrue(check.requirements(sys.ui, sys, world.ctx.paths, True, lambda: False))

    def test_behind_a_proxy(self):
        """An office whose only way out is its proxy: curl goes through it, so it is where to knock."""
        none = dict.fromkeys(("https_proxy", "HTTPS_PROXY", "all_proxy", "ALL_PROXY"), "")
        with socket.create_server(("127.0.0.1", 0)) as proxy, mock.patch.object(check, "SERVERS", ()):
            port = proxy.getsockname()[1]
            for value, there in ((f"http://127.0.0.1:{port}", True), (f"127.0.0.1:{port}/", True), ("http://127.0.0.1:9", False), ("", False),
                                 ("http://127.0.0.1:x", False)):
                with mock.patch.dict(os.environ, {**none, "https_proxy": value}):
                    self.assertEqual(check.online(0.5), there, value)
        with mock.patch.dict(os.environ, none):
            self.assertEqual(check.way_out(), check.SERVERS)

    def test_a_network_that_says_nothing(self):
        """All are asked at once: one that answers is enough, and with none it is known in the time of one."""
        begun, real = [], socket.create_connection

        def connect(address, timeout):
            """The first server swallows what it is sent, as some networks do."""
            begun.append(address)
            if address[0] == "lost.invalid":
                time.sleep(timeout)
                raise TimeoutError
            return real(address, timeout)

        none = dict.fromkeys(("https_proxy", "HTTPS_PROXY", "all_proxy", "ALL_PROXY"), "")
        with socket.create_server(("127.0.0.1", 0)) as server, mock.patch.object(socket, "create_connection", connect), \
                mock.patch.dict(os.environ, none):
            for ways, there in (([("lost.invalid", 443)] * 3 + [server.getsockname()], True), ([("lost.invalid", 443)] * 4, False)):
                began = time.monotonic()
                with mock.patch.object(check, "SERVERS", ways):
                    self.assertEqual(check.online(0.4), there)
                self.assertLess(time.monotonic() - began, 0.3 if there else 1)
            with mock.patch.object(check, "SERVERS", [("lost.invalid", 443)]):
                self.assertFalse(check.online(5, limit=0.1))

    def test_an_update_without_internet(self):
        """It goes on: what is installed is applied again, which may be what mends the network. An install does not."""
        world = World()
        self.addCleanup(world.close)
        world.proc.on("dpkg", out="amd64\n")
        world.proc.on("id", out="tester sudo\n")
        sys, env = world.ctx.sys, {"XDG_CURRENT_DESKTOP": "ubuntu:GNOME", "WAYLAND_DISPLAY": "wayland-0"}
        world.m.write("/etc/os-release", "ID=ubuntu\nVERSION_ID=26.04\n")
        with mock.patch.dict("os.environ", env), mock.patch.object(check, "free_gb", lambda sys: 99):
            for offline in (True, False):
                fails = check.requirements(sys.ui, sys, world.ctx.paths, False, lambda: False, offline=offline)
                self.assertEqual(len(fails), 0 if offline else 1)


if __name__ == "__main__":
    unittest.main()
