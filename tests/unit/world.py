"""A fresh Ubuntu 26.04 desktop simulated on the FakeSystem: commands change and report state the way the
real ones do, so whole runs (install, update, user) can be checked end to end, twice."""

import bz2
import hashlib
import io
import json
import shutil
import tarfile
import zipfile
from pathlib import Path

from kinobu import catalogue, face, ollama
from kinobu.blocks import apps, desktop, look, remove, shell, voice
from kinobu.check import Hardware
from kinobu.engine.step import INSTALL
from tests.unit.fake import HOME, Machine

voice.SIZES.update(dict.fromkeys(voice.SIZES, len(b"fixture")))      # what a pretend download holds
# A device as `ubuntu-drivers devices` shows it: several versions would do, one is recommended and one comes with Ubuntu
DEVICE = """== /sys/devices/pci0000:00/0000:01:00.0 ==
modalias : pci:v000010DEd00002560sv00001043sd0000118Cbc03sc00i00
vendor   : NVIDIA Corporation
driver   : nvidia-driver-470 - distro non-free
driver   : {} - distro non-free recommended
driver   : xserver-xorg-video-nouveau - distro free builtin

"""
WEATHER = "<(uint32 2, <('Madrid', 'LEMD', true, [(0.71, -0.06)], [(0.70, -0.06)])>)>"
HANDY_API = f"https://api.github.com/repos/{apps.HANDY}/releases/latest"
OLLAMA_API = f"https://api.github.com/repos/{ollama.REPOSITORY}/releases/latest"
HANDY_DEB = "https://github.com/cjpais/Handy/releases/download/v0.10.3/Handy_0.10.3_amd64.deb"
HOWDY = {   # a little of what Howdy's .deb holds
    "DEBIAN/control": "Package: howdy\n", "DEBIAN/conffiles": "/etc/howdy/config.ini\n", "DEBIAN/md5sums": "",
    "DEBIAN/preinst": "", "DEBIAN/postinst": "pip install", "DEBIAN/prerm": "",
    "etc/howdy/config.ini": "suppress_unknown = false\ntimeout = 4\nworkaround = off\ndark_threshold = 60\ndevice_path = none\n",
    "etc/howdy/dlib-data/install.sh": "wget", "etc/howdy/dlib-data/Readme.md": "", "usr/bin/howdy": "#!/bin/sh\n",
    "usr/share/pam-configs/howdy": "Default: yes\n", "lib/security/howdy/compare.py": "", "lib/security/howdy/pam_howdy.so": "",
}
INSTALLERS = {"claude.ai": "claude", "astral.sh": "uv"}


def tar_bytes(files: dict[str, bytes], mode: str = "w:gz") -> bytes:
    """An archive holding these files."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode=mode) as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o755
            tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def zip_bytes(files: dict[str, bytes]) -> bytes:
    """A zip archive holding these files."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def ollama_release(version: str, *more: str) -> dict:
    """What GitHub says of Ollama's latest one."""
    return {"tag_name": f"v{version}", "assets": [
        {"name": name, "browser_download_url": f"https://github.com/ollama/ollama/releases/download/v{version}/{name}", "size": 1_756_992_961,
         "digest": "sha256:" + hashlib.sha256(b"fixture").hexdigest()} for name in ("ollama-linux-amd64.tar.zst", "ollama-linux-amd64-rocm.tar.zst", *more)]}


class World:
    """The machine plus the state its commands keep (units, snaps, fonts, browser, groups…)."""

    def __init__(self, mode: str = INSTALL, system_writes: bool = True, chosen: set[str] | None = None) -> None:
        """A fresh desktop, everything in the menus chosen unless told otherwise."""
        self.m = Machine(system_writes, mode)
        self.ctx = self.m.ctx
        self.ctx.chosen = set(chosen if chosen is not None else (s.id for s in catalogue.software()))
        self.ctx.hw = Hardware(v3=True, kvm=True, touchpad=True)
        self.units: dict[str, str] = {"ModemManager.service": "enabled", "openvpn.service": "enabled"}
        self.user_units: dict[str, str] = {}
        self.global_units: dict[str, str] = {}
        self.drivers: list[str] = []
        self.snaps: set[str] = set()
        self.fonts = False
        self.omb_time = 0                                # when the Oh My Bash that is there was made
        self.ollama: str | None = "0.40.25"              # the version inside the package that comes
        self.browser = "firefox_firefox.desktop"
        self.net_autostart = False
        self.npm_prefix = "/usr"
        self.own: list[str] = []             # what `kinobu-theme own` prints
        self.masked: dict[str, str] = {}     # what a unit was before it was masked
        self.proc = self.m.sys.proc
        self.proc.handler = self.handle
        self.proc.commands.update({"npm", "git", "dconf", "snap"})
        self.proc.in_path = lambda name: self.m.sys.files.is_file(f"/usr/local/bin/{name}")
        self.m.sys.apt.deb_names.update({"chrome": "google-chrome-stable", "lmstudio": "lm-studio"})
        self.fixtures()

    # --- files and downloads ---
    def fixtures(self) -> None:
        """What a fresh Ubuntu desktop has, and what the internet serves."""
        w = self.m.write
        w("/etc/os-release", 'NAME="Ubuntu"\nVERSION_ID="26.04"\nUBUNTU_CODENAME=resolute\n')
        w("/etc/group", "root:x:0:\nadm:x:4:syslog\nvideo:x:44:\nlibvirt:x:130:\nrender:x:992:\n")
        w("/etc/passwd", "root:x:0:0:root:/root:/bin/bash\n")
        w("/etc/systemd/system/multi-user.target.wants/cron.service", "")
        w(shell.PTYXIS_SCHEMA, "<schemalist/>")
        w("/usr/share/applications/geary-autostart.desktop", "[Desktop Entry]\nName=Geary\n")
        w("/usr/share/pixmaps/faces/leaf.jpg", "jpg")
        w("/var/lib/AccountsService/icons/none", "")
        for name in ("google-chrome.desktop", "org.gnome.Nautilus.desktop", "org.gnome.Ptyxis.desktop",
                     "spotify.desktop"):
            w(f"/usr/share/applications/{name}", "[Desktop Entry]\n")
        # What this person has had since before Kinobu
        w(f"{HOME}/.bashrc", "export MINE=1\n")
        w("/etc/apt/trusted.gpg.d/ubuntu-keyring-2018-archive.gpg", "ubuntu's")
        w(f"{HOME}/.cache/gnome-software/theirs", "")
        w(f"{HOME}/.local/share/gnome-shell/extensions/mine@tester/metadata.json", "{}")
        self.m.sys.dconf.db.update({"/org/gnome/shell/enabled-extensions": "['mine@tester', 'ding@rastersoft.com']",
                                    "/org/gnome/desktop/interface/clock-format": "'12h'"})
        self.m.sys.apt.pkgs.update({"gimp": "3.0", "cloud-init": "25.4", "yelp": "49.0", "libc6": "2.43"})
        self.m.sys.apt.along["steam-libs-i386:i386"] = {"libc6:i386"}         # APT does not take it out again
        self.m.sys.apt.brings["spotify-client"] = "/etc/apt/trusted.gpg.d/spotify-2027-01-01-A.gpg"
        net = self.m.sys.net
        for repo in catalogue.REPOS:
            net.data[repo.key_url] = repo.fingerprints[0].encode()
        net.json[HANDY_API] = {"tag_name": "v0.10.3", "assets": [
            {"name": "Handy_0.10.3_amd64.deb", "browser_download_url": HANDY_DEB,
             "digest": "sha256:" + hashlib.sha256(b"fixture").hexdigest()}]}
        net.json[OLLAMA_API] = ollama_release("0.40.25")
        net.data[apps.GRAAL_URL] = tar_bytes({"graalvm-jdk-25.0.5+9.1/bin/java": b"#!/bin/sh\n"})
        net.data[f"https://github.com/ryanoasis/nerd-fonts/releases/download/{shell.NERD_FONT_VERSION}/"
                 f"{shell.NERD_FONT_ARCHIVE}.tar.xz"] = tar_bytes(
            {"UbuntuSansMonoNerdFontMono-Regular.ttf": b"ttf", "README.md": b"readme"}, "w:xz")
        net.data[face.DLIB_URL[0]] = tar_bytes({f"{face.DLIB}/setup.py": b""})
        for name in face.MODEL_FILES:
            net.data[f"{face.MODELS}{name}.bz2"] = bz2.compress(b"model")
        for uuid in desktop.EGO_EXTENSIONS:
            net.json[f"https://extensions.gnome.org/extension-info/?uuid={uuid}&shell_version=50"] = {
                "download_url": f"/download-extension/{uuid}.shell-extension.zip"}
        for _name, url, _sha, folders in look.PACKS:
            members = {}
            for item in folders.split():
                members[item.partition(":")[0] + "/index.theme"] = b"[Icon Theme]\n"
            net.data[url] = zip_bytes(members) if url.endswith(".zip") else tar_bytes(members, "w:gz")

    # --- commands ---
    def home(self, *parts: str) -> Path:
        """A real path in the fake home."""
        return self.m.real(str(Path(HOME, *parts)))

    def handle(self, argv: list[str]):
        """Answer a command like Ubuntu would; None for the FakeProc's own rules."""
        if argv[0] == "env":
            argv = argv[1 + next(i for i, arg in enumerate(argv[1:]) if "=" not in arg):]
        cmd, rest = Path(argv[0]).name, argv[1:]
        if cmd == "systemctl":
            return self.systemctl(rest)
        if cmd == "snap":
            if rest == ["list"]:
                return (0, "Name Version Rev\n" + "".join(f"{s} 1.0 1\n" for s in sorted(self.snaps)))
            if rest[0] == "list":
                return (0 if rest[1] in self.snaps else 1, "")
            if rest[0] == "install":
                self.snaps.add(rest[1])
            if rest[0] == "remove":
                self.snaps.discard(rest[1])
            return (0, "")
        if cmd == "gnome-shell":
            return (0, "GNOME Shell 50.1\n")
        if cmd == "timedatectl":
            return (0, "Europe/Madrid\n")
        if cmd == "kinobu-login-screen":
            self.m.write("/usr/local/share/kinobu/login/gdm-theme.gresource", "")
            self.m.write(remove.GDM_SETTINGS, "")
            return (0, "")
        if cmd == "kinobu-boot-splash":
            self.m.write(f"{remove.SPLASH}/kinobu.plymouth", "")
            return (0, "")
        if cmd == "python3" and "login-screen" in rest:
            shutil.rmtree(self.m.real("/usr/local/share/kinobu/login"), ignore_errors=True)
            self.m.real(remove.GDM_SETTINGS).unlink(missing_ok=True)
            return (0, "")
        if cmd == "python3" and "boot-splash" in rest:
            shutil.rmtree(self.m.real(remove.SPLASH), ignore_errors=True)
            return (0, "")
        if cmd == "python3" and "theme" in rest:
            return (0, "".join(f"{path}\n" for path in self.own) if rest[-1] == "own" else "")
        if cmd == "python3" and "-" in rest:
            return (0, WEATHER + "\n")
        if cmd == "gnome-extensions":
            uuid = Path(rest[-1]).name.removesuffix(".zip")
            self.m.write(f"{HOME}/.local/share/gnome-shell/extensions/{uuid}/metadata.json", "{}")
            return (0, "")
        if cmd == "fc-list":
            return (0, "".join(f"{style}\n" for style in sorted(shell.NERD_FONT_STYLES)) if self.fonts else "")
        if cmd == "fc-cache":
            self.fonts = True
            return (0, "")
        if cmd == "xdg-settings":
            if rest[0] == "set":
                self.browser = rest[-1]
            return (0, self.browser + "\n")
        if cmd == "virsh":
            if "net-autostart" in rest:
                self.net_autostart = True
            return (0, f"Name: default\nAutostart:      {'yes' if self.net_autostart else 'no'}\n")
        if cmd == "npm":
            if rest[:2] == ["config", "set"]:
                self.npm_prefix = rest[-1]
                self.m.write(f"{HOME}/.npmrc", f"prefix={rest[-1]}\n")
            if rest[:2] == ["config", "delete"]:
                self.npm_prefix = "/usr"
                self.home(".npmrc").unlink()
            return (0, self.npm_prefix + "\n")
        if cmd == "git" and rest[:1] == ["init"]:
            Path(rest[-1]).mkdir(parents=True)
            return (0, "")
        if cmd == "git" and rest[2:3] == ["reset"]:
            Path(rest[1], "oh-my-bash.sh").write_text("# omb\n")
        if cmd == "git" and rest[2:3] in (["reset"], ["merge"]):
            self.omb_time = shell.OMB_TIME
        if cmd == "git" and rest[2:3] == ["log"]:
            return (0, f"{self.omb_time}\n")
        if cmd in ("bash", "sh") and rest and rest[0].endswith("installer.sh"):
            url = next(u for u in reversed(self.m.sys.net.got) if any(h in u for h in INSTALLERS))
            name = next(n for h, n in INSTALLERS.items() if h in url)
            self.home(".local/bin").mkdir(parents=True, exist_ok=True)
            self.home(".local/bin", name).write_text("#!/bin/sh\n")
            if name == "uv":
                self.home(".config/uv").mkdir(parents=True, exist_ok=True)
                self.home(".config/uv/uv-receipt.json").write_text("{}")
            return (0, "")
        if cmd == "dpkg-deb":
            return self.dpkg_deb(rest)
        if cmd == "python3" and "pip" in rest:
            site = Path(rest[rest.index("--target") + 1])
            (site / "dlib").mkdir(parents=True)
            (site / "dlib/__init__.py").write_text("")
            (site / "_dlib_pybind11.cpython-314-x86_64-linux-gnu.so").write_bytes(b"built")
            return (0, "")
        if cmd == "howdy" and rest[0] == "set":
            config = self.m.real("/etc/howdy/config.ini")
            lines = config.read_text().splitlines() if config.exists() else []
            kept = [line for line in lines if not line.startswith(f"{rest[1]} ")]
            self.m.write("/etc/howdy/config.ini", "\n".join([*kept, f"{rest[1]} = {rest[2]}"]) + "\n")
            return (0, "")
        if cmd == "gcc":
            Path(rest[rest.index("-o") + 1]).write_bytes(b"built")
            return (0, "")
        if cmd == "gpg":
            out, src = Path(rest[rest.index("-o") + 1]), Path(rest[-1])
            out.write_bytes(b"dearmored:" + src.read_bytes())
            return (0, "")
        if cmd == "tar" and "--zstd" in rest:
            if self.ollama is None:                      # a full disk
                return (2, "")
            new = Path(rest[rest.index("-C") + 1])
            for name in ("bin/ollama", "lib/ollama/libggml.so"):
                (new / name).parent.mkdir(parents=True, exist_ok=True)
                (new / name).write_text(self.ollama)
            return (0, "")
        if cmd == "ollama":
            said = self.m.sys.files.read_text("/usr/local/bin/ollama")
            return (0, f"Warning: could not connect to a running Ollama instance\nWarning: client version is {said}\n" if said else "")
        if cmd == "useradd":
            for path, line in (("/etc/passwd", "ollama:x:990:990::/usr/share/ollama:/bin/false\n"), ("/etc/group", "ollama:x:990:\n")):
                self.m.write(path, self.m.sys.files.read_text(path) + line)
            self.m.write("/usr/share/ollama/.ollama/id", "")
            for group in rest[rest.index("-G") + 1].split(","):
                self.edit_group(group, "ollama", add=True)
            return (0, "")
        if cmd == "usermod":
            self.edit_group(rest[-2], rest[-1], add=True)
            return (0, "")
        if cmd == "gpasswd":
            self.edit_group(rest[-1], rest[-2], add=False)
            return (0, "")
        if cmd == "userdel":
            for path in ("/etc/passwd", "/etc/group"):
                kept = [line for line in self.m.sys.files.read_text(path).splitlines(keepends=True) if not line.startswith(f"{rest[-1]}:")]
                self.m.write(path, "".join(kept))
            self.edit_group("video", rest[-1], add=False)
            self.edit_group("render", rest[-1], add=False)
            return (0, "")
        if cmd == "gdbus":
            return self.gdbus(rest)
        if cmd == "ubuntu-drivers":
            if rest[0] == "install":
                self.m.sys.apt.pkgs.update({d: "1.0" for d in self.drivers})
                brought = {d.replace("nvidia-driver", "libnvidia-gl").removesuffix("-open") for d in self.drivers if d.startswith("nvidia-")}
                self.m.sys.apt.pkgs.update(dict.fromkeys(brought, "1.0"))
                self.m.sys.apt.automatic |= brought
                return (0, "")
            return (0, "".join(DEVICE.format(d) for d in self.drivers))
        if cmd == "pgrep":
            return (1, "")
        if cmd == "kinobu-theme":
            return (0, "· Wallpapers download in the background\n")
        return None

    def dpkg_deb(self, rest: list[str]):
        """Howdy's package taken apart (some of its files), Kinobu's put together, and the name of a downloaded one."""
        if rest[0] == "-f":
            stem = Path(rest[1]).stem
            return (0, self.m.sys.apt.deb_names.get(stem, stem) + "\n")
        if rest[0] == "-R":
            pkg = Path(rest[2])
            for name, text in HOWDY.items():
                (pkg / name).parent.mkdir(parents=True, exist_ok=True)
                (pkg / name).write_text(text)
            return (0, "")
        pkg, out = Path(rest[-2]), Path(rest[-1])
        self.built = {str(p.relative_to(pkg)): p.read_bytes() for p in pkg.rglob("*") if p.is_file()}
        self.modes = {str(p.relative_to(pkg)): p.stat().st_mode & 0o777 for p in pkg.rglob("*")}
        control = self.built["DEBIAN/control"].decode()
        self.m.sys.apt.deb_versions[out.stem] = next(line[9:] for line in control.splitlines() if line.startswith("Version: "))
        out.write_bytes(b"deb")
        return (0, "")

    def systemctl(self, rest: list[str]):
        """Unit states: enable, mask, disable, is-enabled (system, --user and --global)."""
        user = "--user" in rest
        args = [a for a in rest if not a.startswith("--")]
        units = self.global_units if "--global" in rest else self.user_units if user else self.units
        if "--global" in rest and args[0] == "enable":
            self.m.write(f"/etc/systemd/user/graphical-session.target.wants/{args[1]}", "")
        if args[0] == "is-enabled":
            state = units.get(args[1], "") or "not-found"
            return ({"enabled": 0, "not-found": 4}.get(state, 1), state + "\n")
        if "--global" in rest and args[0] == "disable":
            self.m.real(f"/etc/systemd/user/graphical-session.target.wants/{args[1]}").unlink()
        for unit in args[1:] if args[0] in ("enable", "disable", "mask", "unmask") else ():
            if args[0] == "mask":
                self.masked[unit] = units.get(unit, "")
            if args[0] == "unmask":
                units[unit] = self.masked.pop(unit, "")
            if args[0] != "unmask":
                units[unit] = {"enable": "enabled", "mask": "masked", "disable": "disabled"}[args[0]]
        return (0, "")

    def edit_group(self, group: str, user: str, add: bool) -> None:
        """Add or remove a member in /etc/group."""
        lines = []
        for line in self.m.real("/etc/group").read_text().splitlines():
            field = line.split(":")
            if field[0] == group:
                members = [m for m in field[3].split(",") if m and m != user]
                if add:
                    members.append(user)
                field[3] = ",".join(members)
            lines.append(":".join(field))
        self.m.real("/etc/group").write_text("\n".join(lines) + "\n")

    def gdbus(self, rest: list[str]):
        """AccountsService: the user, their picture."""
        method = rest[rest.index("--method") + 1]
        if method.endswith("FindUserByName"):
            return (0, "(objectpath '/org/freedesktop/Accounts/User1000',)\n")
        if method.endswith("Properties.Get"):
            icon = self.m.real("/var/lib/AccountsService/icons/tester")
            return (0, "(<'/var/lib/AccountsService/icons/tester'>,)\n" if icon.is_file() else "(<''>,)\n")
        if method.endswith("SetIconFile"):
            self.m.write("/var/lib/AccountsService/icons/tester", "picture")
        return (0, "()\n")

    def settings(self) -> dict:
        """The user's Claude Code settings."""
        return json.loads(self.home(".claude/settings.json").read_text())

    def close(self) -> None:
        """Remove the machine."""
        self.m.close()
