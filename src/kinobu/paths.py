"""Every place Kinobu reads or writes, for the system and for each user (no path lives elsewhere)."""

import os
from dataclasses import dataclass
from pathlib import Path

from kinobu import APP_ID

# The version folder this code runs from: the repository, or SYSTEM_DIR/versions/<X.Y.Z>
ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PREFIX = Path("/usr/local")
# Ubuntu's own, which has GNOME's parts (gi): the first one of the PATH may be a virtualenv's, conda's or pyenv's
PYTHON = "/usr/bin/python3"


def files_dir() -> Path:
    """The files/ folder of the running version (static files Kinobu installs or reads)."""
    return ROOT / "files"


def is_checkout() -> bool:
    """True when this code runs from a git checkout (developer mode), not an installed version."""
    return (ROOT / ".git").exists()


def installed_prefix() -> Path | None:
    """The prefix of the installed version this code runs from, None when it runs elsewhere."""
    if ROOT.parent.name == "versions" and ROOT.parent.parent.name == APP_ID:
        return ROOT.parent.parent.parent.parent
    return None


def runtime(name: str) -> Path:
    """A folder while the session lasts, that nobody but the person can enter. Without a session's (`su`, cron) it is in their own
    cache: in /tmp, another user of the computer could have made it first."""
    path = Path(os.environ.get("XDG_RUNTIME_DIR") or Path.home() / ".cache") / name
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.chmod(0o700)
    return path


@dataclass(frozen=True)
class Paths:
    """Kinobu's locations under a prefix (/usr/local) and a home folder."""

    prefix: Path
    home: Path

    @classmethod
    def from_env(cls) -> "Paths":
        """The prefix from KINOBU_PREFIX (tests) or /usr/local, and the user's HOME."""
        prefix = os.environ.get("KINOBU_PREFIX")
        return cls(Path(prefix) if prefix else DEFAULT_PREFIX, Path(os.path.expanduser("~")))

    @classmethod
    def installed(cls) -> "Paths":
        """For the apps and tools: the prefix of the version they run from, else from_env()."""
        prefix = installed_prefix()
        if prefix is None:
            return cls.from_env()
        return cls(prefix, Path(os.path.expanduser("~")))

    # --- the system part (shared by every user) ---
    @property
    def custom_prefix(self) -> bool:
        """True for a prefix other than /usr/local (tests): /etc files then live inside it."""
        return self.prefix != DEFAULT_PREFIX

    @property
    def system_dir(self) -> Path:
        """$PREFIX/share/kinobu: versions, generated data, skills, the login theme, the version."""
        return self.prefix / "share" / APP_ID

    @property
    def versions(self) -> Path:
        """One folder per installed version (current and the previous one)."""
        return self.system_dir / "versions"

    @property
    def current(self) -> Path:
        """The link to the active version."""
        return self.system_dir / "current"

    @property
    def data(self) -> Path:
        """Generated data every user reads: shortcuts.tsv, logos, sounds, boot splash frames."""
        return self.system_dir / "data"

    @property
    def skills(self) -> Path:
        """The agents' skills, rendered for this computer."""
        return self.system_dir / "skills"

    @property
    def login_dir(self) -> Path:
        """The built login-screen theme and its stamp."""
        return self.system_dir / "login"

    @property
    def system_version(self) -> Path:
        """The Kinobu version the system part is at."""
        return self.system_dir / "version"

    @property
    def bin(self) -> Path:
        """Where Kinobu's commands go."""
        return self.prefix / "bin"

    def command(self, name: str) -> Path:
        """One of Kinobu's commands: kinobu, kinobu-launch, kinobu-notify, kinobu-theme..."""
        return self.bin / name

    @property
    def applications(self) -> Path:
        """Kinobu's .desktop launchers."""
        return self.prefix / "share" / "applications"

    @property
    def icons(self) -> Path:
        """Icon themes and Kinobu's app icons."""
        return self.prefix / "share" / "icons"

    def etc(self, path: str) -> Path:
        """A file under /etc, or under the prefix for a test prefix."""
        relative = path.lstrip("/")
        return self.prefix / relative if self.custom_prefix else Path("/") / relative

    @property
    def autostart(self) -> Path:
        """System-wide autostart entries (every user's login)."""
        return self.etc("/etc/xdg/autostart")

    @property
    def user_units(self) -> Path:
        """systemd user units shipped for every user."""
        return self.prefix / "lib" / "systemd" / "user"

    @property
    def system_units(self) -> Path:
        """systemd system units Kinobu adds."""
        return self.etc("/etc/systemd/system")

    @property
    def system_list(self) -> Path:
        """What Kinobu installed for the whole computer (system/ledger.py)."""
        return self.data / "installed.json"

    @property
    def skipped(self) -> Path:
        """The version the person went back from, and "unfinished" in a second line until the way back ends."""
        return self.data / "skipped"

    @property
    def removing(self) -> Path:
        """The automatic packages a removal is taking out, until it ends (Apt.settle)."""
        return self.data / "removing"

    def own(self, path: str | Path) -> bool:
        """True for anything inside a folder that is only Kinobu's (it goes whole) and for its backups."""
        path = Path(path)
        folders = (self.system_dir, self.prefix / "lib" / APP_ID, self.config, self.user_data, self.state,
                   self.home / ".cache" / APP_ID)
        return any(path.is_relative_to(f) for f in folders) or path.name.endswith(f".{APP_ID}.bak")

    # --- the user's part ---
    @property
    def config(self) -> Path:
        """~/.config/kinobu: version, default agent, look.toml, voice.json, own themes."""
        return self.home / ".config" / APP_ID

    @property
    def user_data(self) -> Path:
        """~/.local/share/kinobu: voice models, wallpapers, own sounds."""
        return self.home / ".local" / "share" / APP_ID

    @property
    def state(self) -> Path:
        """~/.local/state/kinobu: run logs, dconf backups, terminal accents, the user lock."""
        return self.home / ".local" / "state" / APP_ID

    @property
    def software(self) -> Path:
        """What the person chose in the menus the last time, an id in each line: what could not be put comes ticked in the next."""
        return self.config / "software"

    @property
    def wallpapers(self) -> Path:
        """The wallpaper of each workspace (look/wallpapers.py)."""
        return self.state / "wallpapers.json"

    @property
    def user_version(self) -> Path:
        """The Kinobu version this user's part is at (compared at login)."""
        return self.config / "version"

    @property
    def removed(self) -> Path:
        """Left by `kinobu remove user`: their login is left alone until they bring Kinobu back."""
        return self.config / "removed"

    @property
    def user_list(self) -> Path:
        """What Kinobu installed and changed for this user (system/ledger.py)."""
        return self.state / "installed.json"

    @property
    def lock(self) -> Path:
        """The lock of runs that write the system (one at a time on the computer)."""
        return Path("/run/lock") / f"{APP_ID}.lock" if not self.custom_prefix else self.system_dir / "run.lock"

    @property
    def user_lock(self) -> Path:
        """The lock of user runs."""
        return self.state / "run.lock"
