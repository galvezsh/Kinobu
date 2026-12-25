"""What the scene wallpapers.sh does and looks at, inside its own GNOME: the parts of KINOBU_PARTS, or all of them."""

import json
import os
import re
import signal
import struct
import subprocess
import time
import zlib
from pathlib import Path

from gi.repository import Gio, GLib

LIST = Path(GLib.get_user_state_dir(), "kinobu", "wallpapers.json")
EXTENSION, ORIGINAL = "shell@kinobu.os", "workspace-wallpapers@jonathan.aljl.eu"
EACH = "Main.extensionManager.lookup('shell@kinobu.os').stateObj._parts.find(p => p.constructor.name === 'EachWallpaper')"
COLOURS = {"red": (200, 40, 40), "green": (40, 170, 60), "blue": (40, 70, 200), "yellow": (210, 190, 40), "day": (90, 220, 230), "night": (90, 20, 110),
           "olive": (110, 110, 30), "gnome": (250, 250, 250)}
FOUR = ["red", "green", "blue", "yellow"]
# The helpers inside GNOME Shell: what each one who draws a wallpaper has, by the name of its file; and what is seen, by GNOME's own picker
HELPERS = """
const {GLib, Gio, Meta, Shell, St} = imports.gi;
const W = globalThis.W = {writes: 0};
W.run = f => { W.out = null; f().then(r => { W.out = JSON.stringify(r ?? null); }, e => { W.out = JSON.stringify('FAILED ' + e + ' ' + e.stack); }); return 1; };
W.wait = ms => new Promise(r => GLib.timeout_add(0, ms, () => { r(); return false; }));
W.ctl = Main.wm._workspaceAnimation;
W.ws = i => global.workspace_manager.get_workspace_by_index(i);
W.go = async (i, ms = 400) => { W.ws(i).activate(global.get_current_time()); await W.wait(ms); };
W.name = b => b._settings instanceof Gio.Settings ? 'GNOME' : (b._animation?.keyFrameFiles[0] ?? b._file)?.get_basename().split('.')[0] ?? 'none';
W.there = b => { const f = b._animation?.keyFrameFiles[0] ?? b._file; return !f || Meta.BackgroundImageCache.get_default().load(f).is_loaded(); };
W.desk = () => Main.layoutManager._bgManagers.map(m => W.name(m.backgroundActor.content.background)).join(' ');
W.panels = (all = m => m.index === Main.layoutManager.primaryIndex) => W.ctl._switchData.monitors.filter(all).map(m => m._workspaceGroups
    .map(g => g._background._bgManager.backgroundActor.content.background).map(b => W.name(b) + (W.there(b) ? '' : '!')).join(' ')).join(' / ');
W.colour = monitor => { const {x, y} = Main.layoutManager.monitors[monitor ?? Main.layoutManager.primaryIndex]; return new Promise(r => new Shell.Screenshot()
    .pick_color(x + 60, y + 420, (s, res) => { const c = s.pick_color_finish(res).at(-1); r([c.red, c.green, c.blue]); })); };
W.slide = async (at, all) => { W.ctl._prepareWorkspaceSwitch(); W.ctl._switchData.monitors.forEach(m => { m.progress = at; }); await W.wait(250);
    const seen = [W.panels(all), await W.colour()]; W.ctl._finishWorkspaceSwitch(W.ctl._switchData); await W.wait(80); return seen; };
W.keys = async i => { St.Settings.get().uninhibit_animations(); const seen = []; const id = global.stage.connect('after-paint', () => { if (W.ctl._switchData) seen.push(W.panels()); });
    Main.wm.actionMoveWorkspace(W.ws(i)); await W.wait(900); global.stage.disconnect(id); St.Settings.get().inhibit_animations(); return [seen.length > 3, ...new Set(seen)]; };
W.overview = async () => { Main.overview.show(); await W.wait(900); const seen = []; const walk = a => a.get_children().forEach(c => {
    c.metaWorkspace && c._background?._bgManager ? c.monitorIndex === Main.layoutManager.primaryIndex && seen.push(c.metaWorkspace.index() + ' ' + W.name(c._background._bgManager.backgroundActor.content.background)) : walk(c); });
    walk(Main.layoutManager.overviewGroup); return seen.sort().join(', '); };
W.close = async () => { Main.overview.hide(); await W.wait(700); };
W.lock = async during => { Main.screenShield.lock(false); await W.wait(1200); const seen = [Main.sessionMode.isLocked, await during?.()]; Main.screenShield.deactivate(false); await W.wait(1500); return seen; };
W.kept = new Gio.Settings({schema_id: 'org.gnome.desktop.background'}); W.kept.connect('changed::picture-uri', () => W.writes++);
Main.overview.hide(); 1
"""


def picture(name: str, colour: tuple[int, ...]) -> str:
    """A picture of one colour, and its address."""
    def part(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    width, height, file = 1600, 1000, PICTURES / f"{name}.png"
    row = b"\0" + bytes(colour) * width
    data = b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6 if len(colour) == 4 else 2, 0, 0, 0))
    new = file.with_suffix(".new")
    new.write_bytes(data + part(b"IDAT", zlib.compress(row * height)) + part(b"IEND", b""))
    new.replace(file)
    return file.as_uri()


class Trial:
    """What is asked of this GNOME, and each thing that is looked at."""

    def __init__(self) -> None:
        """The door of GNOME Shell for the trials."""
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.about = {kind: Gio.Settings(schema_id=f"org.gnome.{schema}") for kind, schema in
                      {"picture": "desktop.background", "look": "desktop.interface", "windows": "desktop.wm.preferences", "mutter": "mutter", "shell": "shell"}.items()}

    def js(self, code: str) -> str:
        """What a piece of JavaScript gives, at once."""
        good, answer = self.bus.call_sync("org.gnome.Shell", "/org/gnome/Shell", "org.gnome.Shell", "Eval", GLib.Variant("(s)", (code,)), None, 0, 60000, None)
        assert good, answer
        return answer

    def wait(self, code: str) -> object:
        """What an asynchronous one gives."""
        self.js(f"W.run(async () => {{ {code} }})")
        while (answer := self.js("W.out")) in ("null", ""):
            time.sleep(0.05)
        return json.loads(json.loads(answer))

    def set(self, kind: str, **values: object) -> None:
        """GNOME's settings, all at once."""
        settings = self.about[kind]
        settings.delay()
        for key, value in values.items():
            settings[key.replace("_", "-")] = value
        settings.apply()
        Gio.Settings.sync()

    def pick(self, day: str, night: str = "") -> None:
        """A picture chosen as GNOME's Settings does it."""
        self.set("picture", picture_uri=day, picture_uri_dark=night or day)
        time.sleep(1.4)

    def setting(self) -> list[str]:
        """The names of the two that GNOME has written."""
        return [names([Gio.Settings(schema_id="org.gnome.desktop.background")[key]])[0] for key in ("picture-uri", "picture-uri-dark")]

    def desk(self, wait: float = 0.5) -> str:
        """The wallpaper of each screen, by its name; and with a BAD in it if what is seen on the first is another."""
        time.sleep(wait)
        drawn, seen = self.wait("return [W.desk(), await W.colour()]")
        name = drawn.split()[int(self.js("Main.layoutManager.primaryIndex"))]
        return drawn if name not in COLOURS or colour(seen) == name else f"{drawn}, but {colour(seen)} is seen"

    def slide(self, at: float, everywhere: str = "undefined") -> str:
        """The panels of a slide, and what is seen where it stands."""
        panels, seen = self.wait(f"return W.slide({at}, {everywhere})")
        return f"{panels}: {colour(seen)}"


def colour(seen: list[int]) -> str:
    """The name of what is seen."""
    return next((name for name, one in COLOURS.items() if all(abs(a - b) < 12 for a, b in zip(seen, one, strict=True))), str(seen))


def names(addresses: list) -> list:
    """The names of the files of a list."""
    return [names(one) if isinstance(one, list) else re.sub(r".*/|\.\w+$", "", one) for one in addresses]


def written() -> list:
    """The list as it is now, by the names of its files."""
    return names(json.loads(LIST.read_text("utf-8"))["each"])


def write(each: object, **more: object) -> None:
    """The list, as the engine writes it: whole."""
    new = LIST.with_suffix(".new")
    new.write_text(each if isinstance(each, str) else json.dumps({"each": each, **more}), "utf-8")
    new.replace(LIST)
    time.sleep(2)


def look(what: str, got: object, expected: object) -> None:
    """One thing that is looked at."""
    print(f"ok   {what}" if got == expected else f"BAD  {what}: {got!r}, and not {expected!r}", flush=True)


def everywhere(t: Trial, what: str, four: list[str]) -> None:
    """Each workspace with its picture: on the desktop, in a slide standing on each, in the frames of two by keys and in the overview."""
    desk, slides = [], []
    for place in range(len(four)):
        t.wait(f"return W.go({place})")
        desk.append(t.desk(0).split()[int(t.js("Main.layoutManager.primaryIndex"))])
        slides.append(t.slide(place))
    look(f"{what}: on the desktop", desk, four)
    look(f"{what}: in a slide", slides, [f"{' '.join(four)}: {one}" for one in four])
    t.wait("return W.go(0)")
    look(f"{what}: in each frame of a slide by keys", t.wait("return [...await W.keys(1), ...await W.keys(3)]"), [True, " ".join(four[:2]), True, f"{four[1]} {four[3]}"])
    look(f"{what}: in the overview", t.wait("return W.overview()"), ", ".join(f"{place} {one}" for place, one in enumerate(four)))
    t.wait("await W.close(); return W.go(0)")


def the_list(t: Trial, there: dict[str, str]) -> None:
    """What the list says."""
    four = [there[one] for one in FOUR]
    look("without a list, GNOME's own", (t.desk(), t.slide(1)), (screens("GNOME"), "GNOME GNOME GNOME GNOME: gnome"))
    write(four)
    everywhere(t, "four", FOUR)
    time.sleep(2.5)
    look("the four are kept ready", t.js(f"[...{EACH}._pictures._there.keys()].length"), "4")

    write([there["broken"], there["empty"], there["gone"], there["yellow"]])
    time.sleep(1.5)
    everywhere(t, "broken ones, an empty timed one, and one that is gone", ["yellow"] * 4)
    write(["https://example.org/a.png", 7, [there["gone"], there["green"]]])
    everywhere(t, "of the net, a number, and a pair with a bad one", ["green"] * 4)


def files(t: Trial, there: dict[str, str]) -> None:
    """Files of other kinds, that change and that go, and what is not a list."""
    four = [there[one] for one in FOUR]
    write([there["red"], there["timed"], there["hole"], there["yellow"]])
    look("a timed one, and one with a hole", (t.wait("await W.go(1, 800); return W.desk()"), t.slide(1), t.slide(2)),
         (screens("olive"), "red olive hole yellow: olive", "red olive hole yellow: day"))
    look("and on the desktop", colour(t.wait("await W.go(2, 800); return W.colour()")), "day")
    write(four)
    t.wait("return W.go(3, 700)")
    picture("yellow", COLOURS["night"])
    time.sleep(2)
    look("a file that changes on the disk", colour(t.wait("return W.colour()")), "night")
    (PICTURES / "yellow.png").unlink()
    look("a file that goes", (t.desk(2), t.slide(3)), (screens("red"), "red green blue red: red"))
    picture("yellow", COLOURS["yellow"])
    write(four, again=1)
    look("and that comes back, with the list", t.desk(), screens("yellow"))
    for rubbish in ("", "{", "7", "[]", '{"each": 7}'):
        write(rubbish)
        look(f"a list that is {rubbish!r}", (t.desk(1), t.slide(1)), (screens("GNOME"), f"GNOME GNOME GNOME GNOME: {t.setting()[0]}"))
    write(four, off=True)
    t.wait("return W.go(1)")
    look("who does not want it has GNOME's own", (t.desk(1), t.slide(2)), (screens("GNOME"), f"GNOME GNOME GNOME GNOME: {t.setting()[0]}"))
    t.pick(there["olive"])
    look("and what they choose is everywhere", (t.desk(1), t.slide(2), written()), (screens("GNOME"), "GNOME GNOME GNOME GNOME: olive", FOUR))
    write(four)
    look("wanted again", (t.desk(1), t.slide(2)), (screens("green"), "red green blue yellow: blue"))


def chosen(t: Trial, there: dict[str, str]) -> None:
    """GNOME's own setting: what is written in it, and what somebody chooses there."""
    four = [there[one] for one in FOUR]
    write(four)
    # The setting of GNOME follows, once
    t.js("W.writes = 0")
    t.wait("for (let i = 0; i < 40; i++) await W.go(i % 4, 20); await W.go(2); return 0")
    time.sleep(2.6)
    look("forty changes of workspace write GNOME's setting once", (int(t.js("W.writes")), t.setting()), (1, ["blue", "blue"]))

    # Chosen by the person
    t.pick(there["olive"])
    look("a picture chosen in GNOME stays where it was chosen", (t.desk(), written()), (screens("olive"), ["red", "green", "olive", "yellow"]))
    time.sleep(2.2)
    t.pick(there["blue"])
    look("the one of before, chosen again", (t.desk(), written()), (screens("blue"), FOUR))
    t.pick(there["red"])
    look("one that another workspace has", (t.desk(), written()), (screens("red"), ["red", "green", "red", "yellow"]))
    time.sleep(2.2)
    t.pick(PICTURES.as_posix() + "/olive.png")
    look("a path, and not an address", (t.desk(), written()), (screens("olive"), ["red", "green", "olive", "yellow"]))
    t.set("picture", picture_uri=there["blue"], picture_uri_dark=there["blue"])
    time.sleep(0.05)
    t.wait("return W.go(1, 1500)")
    look("chosen, and the workspace changed at once", (t.desk(), written()), (screens("green"), FOUR))
    time.sleep(2.2)
    t.wait(f"const s = new Gio.Settings({{schema_id: 'org.gnome.desktop.background'}}); s.set_string('picture-uri', '{there['olive']}'); {EACH}._rest(); return W.wait(1500)")
    look("chosen in the moment when GNOME's setting is written", (t.desk(), written()[1]), (screens("olive"), ["olive", "green"]))
    write(four, later=[1])
    t.pick(there["day"], there["night"])
    look("what is not known in the list is kept", json.loads(LIST.read_text("utf-8")).get("later"), [1])

    # A light and a dark one
    look("a pair, by day", (t.desk(), written()[1]), (screens("day"), ["day", "night"]))
    t.set("look", color_scheme="prefer-dark")
    time.sleep(1.5)
    everywhere(t, "by night", ["red", "night", "blue", "yellow"])
    t.wait("return W.overview()")
    t.set("look", color_scheme="default")
    time.sleep(1.8)
    look("by day again, with the overview open", t.wait("return W.overview()"), "0 red, 1 day, 2 blue, 3 yellow")
    t.wait("return W.close()")
    time.sleep(4.2)
    look("the one of the other mode is let go", t.js(f"[...{EACH}._pictures._there.keys()].some(k => k.includes('night'))"), "false")

    # Without the list, which goes the first when Kinobu is taken out
    LIST.unlink()
    time.sleep(1)
    t.pick(there["olive"])
    time.sleep(2.4)
    look("without the list, no pick is kept and it is GNOME's", (LIST.exists(), t.setting()), (False, ["olive", "olive"]))
    look("the same one everywhere", [t.slide(place) for place in range(4)], ["GNOME GNOME GNOME GNOME: olive"] * 4)
    write(four)


def moves(t: Trial, there: dict[str, str]) -> None:
    """Workspaces that go, only a colour, a lock, two screens, and the extension off and on."""
    four = [there[one] for one in FOUR]
    write(four)
    # Workspaces that go
    t.wait("return W.go(3)")
    t.set("windows", num_workspaces=3)
    look("a workspace that goes", (t.desk(1), t.slide(2)), (screens("blue"), "red green blue: blue"))
    t.set("windows", num_workspaces=4)
    time.sleep(0.3)
    look("and that comes back", t.slide(3), "red green blue yellow: yellow")
    t.wait("return W.go(1)")
    t.set("picture", picture_options="none")
    look("only a colour", (t.desk(1.6), colour(t.wait("return W.colour()")), t.slide(2)), (screens("GNOME"), "day", "GNOME GNOME GNOME GNOME: day"))
    t.set("picture", picture_options="zoom")
    time.sleep(1.6)
    everywhere(t, "with pictures again", FOUR)
    t.wait("return W.go(2)")
    kept = f"[...{EACH}._pictures._there.values()]"
    t.js(f"W.were = {kept}; 1")
    look("a lock", (t.wait("return W.lock(() => W.desk())"), t.desk()), ([True, screens("blue")], screens("blue")))
    look("nothing is read again after it", t.js(f"{kept}.length === 4 && {kept}.every(one => W.were.includes(one))"), "true")
    t.wait("await W.go(3, 100); return W.lock()")
    look("a lock at once after a change of workspace", (t.desk(), t.setting()[0]), (screens("yellow"), "yellow"))
    everywhere(t, "after two locks", FOUR)
    if len(SCREENS) > 1:
        two(t)

    # Off and on
    t.wait("return W.go(1, 100)")
    t.wait("W.overview(); return W.wait(900)")
    was = [one for one in t.about["shell"]["enabled-extensions"] if one != EXTENSION]
    t.set("shell", enabled_extensions=was)
    look("off: GNOME's own everywhere, the picture of the workspace in use", (t.desk(2), t.setting()[0]), (screens("GNOME"), "green"))
    t.wait("return W.close()")
    look("off: in a slide", t.slide(2), "GNOME GNOME GNOME GNOME: green")
    t.wait("Main.overview.show(); return W.wait(900)")
    t.set("shell", enabled_extensions=[*was, EXTENSION])
    time.sleep(1.5)
    look("on, with the overview open: each its own", t.wait("return W.overview()"), "0 red, 1 green, 2 blue, 3 yellow")
    t.wait("return W.close()")
    everywhere(t, "on again", FOUR)


def aside(t: Trial, there: dict[str, str]) -> None:
    """Who turns on the extension that it took after: that one is in charge while it is on."""
    others, was = ["blue", "yellow", "day", "green"], t.about["shell"]["enabled-extensions"]
    write([there[one] for one in FOUR])
    if json.loads(t.js(f"Boolean(Main.extensionManager.lookup('{ORIGINAL}'))")) is False:
        print("BAD  without the other extension: KINOBU_EXTENSIONS")
        return

    def theirs(what: str) -> None:
        """Each workspace with that of the other extension, on the desktop and in a slide."""
        desk, slides = [], []
        for place in range(4):
            t.wait(f"return W.go({place}, 700)")
            desk.append(colour(t.wait("return W.colour()")))
            slides.append(t.slide(place).split(": ")[1])
        look(what, (desk, slides, t.setting()[0], written()), (others, others, others[3], FOUR))
    subprocess.run(["dconf", "write", "/org/gnome/shell/extensions/workspace-wallpapers/workspace-wallpapers", str([there[one] for one in others])], check=True)
    t.wait("return W.go(1)")
    t.set("shell", enabled_extensions=[*was, ORIGINAL])
    time.sleep(1.5)
    theirs("the other extension, turned on, is in charge")
    time.sleep(4)
    look("and no picture is kept here", t.js(f"[...{EACH}._pictures._there.keys(), ...{EACH}._pictures._leaving].length"), "0")
    t.wait("await W.go(2); return W.lock()")
    theirs("after a lock too")
    t.pick(there["olive"])
    t.wait("await W.go(0); return W.go(3)")
    look("what is chosen is for it", (colour(t.wait("return W.colour()")), written()), ("olive", FOUR))
    t.set("shell", enabled_extensions=was)
    time.sleep(1.5)
    everywhere(t, "turned off, Kinobu's again", FOUR)
    t.wait("await W.go(2); return W.lock()")
    look("and after a lock", (t.desk(), t.slide(1), t.setting()[0]), (screens("blue"), "red green blue yellow: green", "blue"))
    t.set("shell", enabled_extensions=[*was, ORIGINAL])
    look("turned on once more", colour(t.wait("await W.wait(1500); return W.colour()")), "day")


def screens(name: str) -> str:
    """That picture on all the screens."""
    return " ".join([name] * len(SCREENS))


def two(t: Trial) -> None:
    """Two screens: the second changes with the first, or it keeps the first workspace's when only the first one has them."""
    t.wait("return W.go(2)")
    look("two screens", (t.desk(), t.slide(3, "() => true")), ("blue blue", "red green blue yellow / red green blue yellow: yellow"))
    t.set("mutter", workspaces_only_on_primary=True)
    look("workspaces only on the first: the second goes to the first's", t.desk(), "blue red")
    t.wait("return W.go(3)")
    look("and it stays there", (t.desk(), t.slide(1, "() => true")), ("yellow red", "red green blue yellow: green"))
    look("in the overview too", t.wait("return W.overview()"), "0 red, 1 green, 2 blue, 3 yellow")
    t.wait("await W.close(); Main.layoutManager._updateBackgrounds(); return W.wait(500)")
    look("a screen that comes or goes", t.desk(), "yellow red")
    t.set("mutter", workspaces_only_on_primary=False)


def ends(t: Trial, there: dict[str, str]) -> None:
    """The session ends on the third workspace. GNOME will begin the next one on the first, with the picture that is written: the first's."""
    write([there[one] for one in FOUR])
    t.wait("return W.go(2)")
    time.sleep(2.6)
    look("before the end, GNOME's setting is that of the workspace in use", t.setting(), ["blue", "blue"])
    def ask(what: str) -> object:
        """About GNOME Shell, to its bus."""
        return t.bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", what,
                                GLib.Variant("(s)", ("org.gnome.Shell",)), None, 0, 3000, None)[0]
    os.kill(ask("GetConnectionUnixProcessID"), signal.SIGTERM)
    while ask("NameHasOwner"):
        time.sleep(0.1)
    look("after it, that of the first", t.setting(), ["red", "red"])


if __name__ == "__main__":
    PICTURES = Path.home() / "Pictures of the trial"
    PICTURES.mkdir()
    ADDRESSES = {name: picture(name, one) for name, one in COLOURS.items()} | {"hole": picture("hole", (0, 0, 0, 0))}
    for name, text in {"broken.jpg": "not a picture", "empty.xml": "<background></background>",
                       "timed.xml": "<background><starttime><year>2020</year><month>1</month><day>1</day><hour>0</hour><minute>0</minute><second>0</second></starttime>"
                                    f"<static><duration>86400.0</duration><file>{PICTURES}/olive.png</file></static></background>"}.items():
        (PICTURES / name).write_text(text, "utf-8")
        ADDRESSES[name.split(".")[0]] = (PICTURES / name).as_uri()
    ADDRESSES["gone"] = (PICTURES / "gone.png").as_uri()
    LIST.parent.mkdir(parents=True)              # as Kinobu leaves it: GNOME looks for a folder that is missing only every few seconds
    trial = Trial()
    SCREENS = json.loads(json.loads(trial.js("JSON.stringify(Main.layoutManager.monitors.map(m => m.index))")))
    trial.js(HELPERS)
    trial.set("picture", picture_uri=ADDRESSES["gnome"], picture_uri_dark=ADDRESSES["gnome"], primary_color="#5adce6", color_shading_type="solid")
    trial.set("mutter", workspaces_only_on_primary=False)
    trial.set("shell", enabled_extensions=[*trial.about["shell"]["enabled-extensions"], EXTENSION])
    time.sleep(2)
    PARTS = {"list": the_list, "files": files, "chosen": chosen, "moves": moves, "aside": aside, "ends": ends}
    for part in os.environ.get("KINOBU_PARTS", "").split() or PARTS:
        PARTS[part](trial, ADDRESSES)
