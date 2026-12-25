"""The person's apps that open at the login (~/.config/autostart), without a window: what there is, what it means, and changing it.

The files are the only thing that counts, for others write them too: the apps themselves, GNOME's Settings (which puts a link to the
app's own launcher, and takes the file away when it is off) and who does it by hand. Nothing is remembered apart. The wait is in the
command (`sh -c "sleep 10 || exit; exec app"`), for GNOME reads none of its own since it left X-GNOME-Autostart-Delay (specs/facts.md):
so it works without Kinobu too. A logout stops the `sleep` and not the shell: with no `|| exit` the app would open just then."""

import contextlib
import os
import re
import shlex
import shutil
import subprocess
import unicodedata
from dataclasses import dataclass, replace
from pathlib import Path

from gi.repository import Gio, GioUnix, GLib

from kinobu import whole

FOLDER = Path(GLib.get_user_config_dir()) / "autostart"
GROUP = GLib.KEY_FILE_DESKTOP_GROUP
ENABLED = "X-GNOME-Autostart-enabled"
LONGEST = 120                       # seconds of wait
WAIT = re.compile(r"sleep\s+(\d+)\s*(?:;|&&|\|\|\s*exit\s*;)\s*")        # by hand it is written `sleep 10; app` or `sleep 10 && app`
CODES = re.compile(r"%(.)", re.DOTALL)
PLAIN = re.compile(r"[\w@%+=:,./~-]+", re.ASCII)              # what needs no quotes in an Exec line
# What makes GNOME leave an entry closed, besides the switch (gsm-app.c)
YES_NO = ("Hidden", "X-GNOME-HiddenUnderSystemd", "X-systemd-skip")
PHASE = "X-GNOME-Autostart-Phase"


def systems() -> set[str]:
    """The names of the entries of every user: one of the person's with the same name is the system's, changed."""
    folders = [*(Path(one, "autostart") for one in GLib.get_system_config_dirs()), *(Path(one, "gnome/autostart") for one in GLib.get_system_data_dirs())]
    return {path.name for folder in folders for path in folder.glob("*.desktop")}


def split(line: str) -> list[str]:
    """The words of an Exec line, without the marks for the files that it could be given. Nothing: it is not well written."""
    try:
        words = GLib.shell_parse_argv(line)[1]
    except GLib.Error:
        return []
    clean = [(word, CODES.sub(lambda code: "%" if code[1] == "%" else "", word)) for word in words]
    return [new for old, new in clean if new or not old]


def quoted(word: str) -> str:
    """A word of an Exec line (Desktop Entry Specification, "The Exec key")."""
    return word if PLAIN.fullmatch(word) else '"' + re.sub(r'(["`$\\])', r"\\\1", word) + '"'


def joined(words: list[str]) -> str:
    """The Exec line of a command."""
    return " ".join(quoted(word.replace("%", "%%")) for word in words)


@dataclass(frozen=True)
class Command:
    """What an entry runs: an app with its words, or a line of the shell; and how long it waits before."""
    words: tuple[str, ...] = ()
    line: str = ""
    wait: int = 0

    @classmethod
    def read(cls, exec_line: str) -> "Command":
        """From an Exec line, whoever wrote it. A line for bash stays bash's: sh does not understand all that it does."""
        words = split(exec_line)
        if len(words) == 3 and os.path.basename(words[0]) in ("sh", "bash") and words[1] == "-c":
            typed = cls.typed(words[2])
            return typed if os.path.basename(words[0]) == "sh" or not typed.line else cls((*words[:2], typed.line), "", typed.wait)
        return cls(tuple(words))

    @classmethod
    def typed(cls, line: str) -> "Command":
        """From a line of the shell. If there is nothing for the shell to do in it, it is an app with its words."""
        line, wait = line.strip(), 0
        if (waits := WAIT.match(line)) and int(waits[1]) <= LONGEST:
            line, wait = line[waits.end():].strip(), int(waits[1])
        app = line.removeprefix("exec ")
        with contextlib.suppress(ValueError):                   # a quote that does not close: it stays a line
            words = shlex.split(app)
            if words and shlex.join(words) == app and "=" not in words[0] and (app != line or shutil.which(words[0])):
                return cls(tuple(words), "", wait)
        return cls((), line, wait)

    def shown(self) -> str:
        """For the person to read and change, without the wait."""
        return self.line or shlex.join(self.words)

    def written(self) -> str:
        """As an Exec line."""
        line = self.line or f"exec {shlex.join(self.words)}"
        if self.wait:
            line = f"sleep {self.wait} || exit; {line}"
        elif self.words:
            return joined([*self.words])
        return joined(["sh", "-c", line])

    def app(self) -> tuple[str, tuple[str, ...]]:
        """The name of the program and its words, without the `env VAR=value` that may be before it."""
        words = list(self.words)
        if words and os.path.basename(words[0]) == "env":
            words = words[1:]
            while words and re.match(r"[A-Za-z_]\w*=", words[0]):
                words = words[1:]
        return (os.path.basename(words[0]), tuple(words[1:])) if words else ("", ())

    def there(self) -> bool:
        """Whether its program is installed. Of a line of the shell nothing is said."""
        if not self.words:
            return bool(self.line)
        words = [word for word in self.words if os.path.basename(word) == self.app()[0]]
        return bool(words) and shutil.which(words[0]) is not None

    def same(self, other: "Command") -> bool:
        """Whether the two open the same thing: one program, and all the words of one are in the other (`slack` and `slack -u`, but not
        two scripts of the same Python)."""
        (one, first), (two, second) = self.app(), other.app()
        return bool(one) and one == two and (set(first) <= set(second) or set(second) <= set(first))


class Entry:
    """One file of the folder."""

    def __init__(self, path: Path) -> None:
        """As it is now. One that cannot be read, or not whole, is there too: it does not open, and nothing is written over it."""
        self.path, self.file, self.well = path, GLib.KeyFile(), False
        with contextlib.suppress(GLib.Error):
            self.well = self.file.load_from_file(str(path), GLib.KeyFileFlags.KEEP_COMMENTS | GLib.KeyFileFlags.KEEP_TRANSLATIONS)
        self.command = Command.read(self.text("Exec"))
        self.name = self.text("Name", here=True) or path.stem
        self.icon = self.text("Icon")
        self.on = self.well and self.opens()

    def text(self, key: str, *, here: bool = False) -> str:
        """The value of a key ("" without it); `here`: in the person's language."""
        try:
            return self.file.get_locale_string(GROUP, key, None) if here else self.file.get_string(GROUP, key)
        except GLib.Error:
            return ""

    def says(self, key: str) -> bool:
        """Whether a key is there and says yes."""
        return self.text(key).strip().lower() in ("true", "1")

    def elsewhere(self) -> list[str]:
        """The keys by which it is for another desktop, or for a part of the session that GNOME no longer has."""
        now = {one for one in os.environ.get("XDG_CURRENT_DESKTOP", "").split(":") if one} or {"GNOME"}
        only, no = ({one for one in self.text(key).split(";") if one} for key in ("OnlyShowIn", "NotShowIn"))
        return [key for key, so in (("OnlyShowIn", only and not only & now), ("NotShowIn", no & now),
                                    (PHASE, self.text(PHASE) not in ("", "Application"))) if so]

    def opens(self) -> bool:
        """Whether GNOME opens it at the login, if it is installed (gsm-app.c)."""
        off = self.text(ENABLED).strip().lower() in ("false", "0") or any(map(self.says, YES_NO))
        return not off and not self.elsewhere()

    def broken(self) -> bool:
        """It says no command, or it is not written as it should."""
        return not self.gone() and not (self.well and (self.command.words or self.command.line))

    def gone(self) -> bool:
        """Its app is not installed any more."""
        tried, command = self.text("TryExec"), self.command
        return self.path.is_symlink() and not self.path.exists() or bool(tried) and shutil.which(tried) is None or bool(command.words) and not command.there()

    def turn(self, on: bool) -> None:
        """Open it at the login, or not, and nothing else of it changes."""
        for key in (*YES_NO, *self.elsewhere()) if on else ():
            self.without(key)
        self.file.set_boolean(GROUP, ENABLED, on)
        self.save()

    def runs(self, command: Command) -> None:
        """Another command, or another wait."""
        if command.app()[0] != self.command.app()[0]:
            self.without("TryExec")                     # the program of before, without which GNOME would not open this one
        self.file.set_string(GROUP, "Exec", command.written())
        self.without("DBusActivatable")                 # with it GNOME asks the app to open, and does not look at the command
        self.save()

    def called(self, name: str) -> None:
        """Another name, in every language."""
        for key in self.file.get_keys(GROUP)[0]:
            if key.startswith("Name["):
                self.without(key)
        self.file.set_string(GROUP, "Name", name)
        self.save()

    def without(self, key: str) -> None:
        """A key out, if it is there."""
        with contextlib.suppress(GLib.Error):
            self.file.remove_key(GROUP, key)

    def save(self) -> None:
        """Written whole. A link (GNOME's Settings makes them) gives its place to a file: the app's own launcher is not to be changed."""
        if not self.well:
            raise OSError(f"{self.path.name} could not be read: what it says would be lost")
        data = self.file.to_data()[0]
        if self.path.is_symlink():
            beside = self.path.with_suffix(".kinobu")
            whole.write(str(beside), data)
            os.replace(beside, self.path)
        else:
            whole.write(str(self.path), data)

    def kept(self) -> "Taken":
        """What is needed to put it back as it is now."""
        link = os.readlink(self.path) if self.path.is_symlink() else ""
        return Taken(self.path, link, b"" if link else self.path.read_bytes())

    def take_out(self) -> "Taken":
        """To the trash, and what is needed to put it back."""
        taken = self.kept()
        try:
            Gio.File.new_for_path(str(self.path)).trash(None)
        except GLib.Error as error:
            raise OSError(error.message) from error
        return taken


@dataclass(frozen=True)
class Taken:
    """One as it was; with neither link nor data, there was none."""
    path: Path
    link: str
    data: bytes

    def back(self) -> None:
        """Where it was, unless somebody has put another one there."""
        if os.path.lexists(self.path):
            return
        if self.link:
            self.path.symlink_to(self.link)
        else:
            whole.write(str(self.path), self.data)

    def over(self) -> None:
        """As it was, over what is there now."""
        if self.link:
            beside = self.path.with_suffix(".kinobu")
            beside.unlink(missing_ok=True)
            beside.symlink_to(self.link)
            os.replace(beside, self.path)
        elif self.data:
            whole.write(str(self.path), self.data)
        else:
            self.path.unlink(missing_ok=True)


def entries() -> list[Entry]:
    """All of the person's."""
    theirs = systems()
    return [Entry(path) for path in sorted(FOLDER.glob("*.desktop")) if path.name not in theirs]


def twins(every: list[Entry]) -> dict[Path, str]:
    """Of the ones that open, those that open the same as another one, with its name."""
    return {one.path: two.name for one in every for two in every if one is not two and one.on and two.on and one.command.same(two.command)}


def installed() -> list[GioUnix.DesktopAppInfo]:
    """The apps that the overview shows, by name."""
    return sorted((one for one in Gio.AppInfo.get_all() if one.should_show()), key=lambda one: plain(one.get_display_name()))


def plain(name: str) -> str:
    """Without accents nor capitals, to look for it and to put it in order."""
    return "".join(one for one in unicodedata.normalize("NFD", name.casefold()) if not unicodedata.combining(one))


def app_of(entry: Entry, apps: list[GioUnix.DesktopAppInfo]) -> GioUnix.DesktopAppInfo | None:
    """The installed app that an entry opens, for its icon and its name in the person's language: many entries have neither. Of several
    of one program (a browser and its web apps), the one whose words are most alike."""
    if by_name := next((one for one in apps if one.get_id() == entry.path.name), None):
        return by_name
    alike = [(len({*command.app()[1]} ^ {*entry.command.app()[1]}), one) for one in apps
             if entry.command.same(command := Command.read(one.get_commandline() or ""))]
    return min(alike, key=lambda pair: pair[0])[1] if alike else None


def free(name: str) -> Path:
    """The path for a new one, that neither the person nor the system has."""
    taken, stem, at = systems(), name.removesuffix(".desktop"), 1
    while (FOLDER / name).exists() or (FOLDER / name).is_symlink() or name in taken:
        at += 1
        name = f"{stem}-{at}.desktop"
    return FOLDER / name


def new(path: Path, **keys: str) -> Entry:
    """An entry with these keys, written."""
    file = GLib.KeyFile()
    for key, value in {"Type": "Application", **keys, ENABLED: "true"}.items():
        if value:
            file.set_string(GROUP, key.replace("_", "-"), value)
    whole.write(str(path), file.to_data()[0])
    return Entry(path)


def add_app(app: GioUnix.DesktopAppInfo, wait: int = 0) -> Entry:
    """An installed app. Its file has the name of the app's launcher, by which GNOME's Settings finds it."""
    return new(free(app.get_id()), Name=app.get_name(), Icon=app.get_string("Icon") or "", Exec=replace(Command.read(app.get_commandline() or ""), wait=wait).written(),
               TryExec=app.get_string("TryExec") or "", Path=app.get_string("Path") or "", Terminal="true" if app.get_boolean("Terminal") else "")


def add_line(name: str, line: str) -> Entry:
    """A command of the person's."""
    stem = re.sub(r"[^a-z0-9]+", "-", plain(name)).strip("-") or "command"
    return new(free(f"{stem}.desktop"), Name=name, Exec=Command.typed(line).written())


def fault(line: str) -> str:
    """What is wrong with a command that somebody typed, by the name of its text; "" when nothing is. Nothing of it is run."""
    def shell(*args: str) -> bool:
        """Whether the shell says yes."""
        return subprocess.run(["sh", *args], check=False, capture_output=True).returncode == 0
    if not line.strip() or "\0" in line or not shell("-n", "-c", line):
        return "cut"
    first = os.path.expanduser(re.split(r"[\s;&|<>()]", line.strip(), maxsplit=1)[0])
    if re.fullmatch(r"[\w./+-]+", first) and not shell("-c", 'command -v -- "$1"', "sh", first):
        return "unknown"
    return ""
