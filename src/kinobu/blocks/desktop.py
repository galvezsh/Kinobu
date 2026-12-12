"""Block "desktop": GNOME extensions, clock, weather, workspaces, power, dock, Geary; the app grid
(arranged by the finish block). The look is its own block (look.py)."""

import hashlib

from kinobu.blocks.common import render, system_file
from kinobu.engine.step import Block, Change, Ctx, Heading, Step
from kinobu.paths import files_dir
from kinobu.system.dconf import from_gvariant, to_gvariant

EGO_EXTENSIONS = (                  # downloaded from extensions.gnome.org
    "caffeine@patapon.info",
    "clipboard-indicator@tudmotu.com",
    "desktop-cube@schneegans.github.com",
    "CoverflowAltTab@palatis.blogspot.com",
    "blur-my-shell@aunetx",
    "workspace-wallpapers@jonathan.aljl.eu",
    "weatheroclock@CleoMenezesJr.github.io",
)
SYSTEM_EXTENSIONS = (               # shipped with Ubuntu / gnome-shell-extensions
    "ubuntu-dock@ubuntu.com", "ding@rastersoft.com", "tiling-assistant@ubuntu.com",
    "ubuntu-appindicators@ubuntu.com", "snapd-search-provider@canonical.com", "snapd-prompting@canonical.com",
    "web-search-provider@ubuntu.com", "apps-menu@gnome-shell-extensions.gcampax.github.com",
    "places-menu@gnome-shell-extensions.gcampax.github.com", "drive-menu@gnome-shell-extensions.gcampax.github.com",
    "user-theme@gnome-shell-extensions.gcampax.github.com",
)
OWN_EXTENSION = "shell@kinobu.os"   # Kinobu's own (files/extension): the panels' colours, Ripple's gestures, Echo's notices
SCROLL_LIBRARY = "libkinobu-scroll.so"     # files/scroll; its name is also in apps/ripple.py
IDLE_DELAY = 300                    # seconds before the screen turns off (AC and battery)
SLEEP_ON_AC = 1800                  # seconds before suspending on AC power
SLEEP_ON_BATTERY = 900              # seconds before suspending on battery
WORKSPACES = 4                      # fixed number of workspaces
FAVORITE_APPS = (                   # dock, only the ones that are installed
    "helium.desktop", "google-chrome.desktop", "org.gnome.Nautilus.desktop", "org.gnome.Ptyxis.desktop",
    "org.gnome.Calculator.desktop", "com.microsoft.VSCode.desktop", "code.desktop",
    "intellij-idea_intellij-idea.desktop", "pycharm_pycharm.desktop", "android-studio_android-studio.desktop",
    "spotify.desktop",
)
APP_DIRS = ("/usr/share/applications", "/usr/local/share/applications", "/var/lib/snapd/desktop/applications")
# App grid (full install only): these folders first; anything else where GNOME or the user puts it
APP_FOLDERS = (   # (id, name, translate the name, apps)
    ("System", "X-GNOME-Shell-System.directory", "true", (
        "update-manager.desktop", "firmware-updater_firmware-updater.desktop",
        "desktop-security-center_desktop-security-center.desktop", "nvidia-settings.desktop",
        "org.gnome.DiskUtility.desktop", "org.gnome.baobab.desktop", "nm-connection-editor.desktop",
        "org.gnome.Logs.desktop", "org.gnome.Sysprof.desktop")),
    ("Settings", "Kinobu-Settings.directory", "true", (
        "org.gnome.Settings.desktop", "os.kinobu.Themes.desktop", "os.kinobu.Ripple.desktop",
        "os.kinobu.Echo.desktop", "org.gnome.Extensions.desktop")),
    ("Utilities", "X-GNOME-Shell-Utilities.directory", "true", (
        "org.gnome.Papers.desktop", "org.gnome.Loupe.desktop", "org.gnome.Showtime.desktop",
        "org.gnome.Characters.desktop", "org.gnome.font-viewer.desktop", "gnome-language-selector.desktop",
        "org.gnome.seahorse.Application.desktop", "org.gnome.TextEditor.desktop")),
)
FOLDERS = "/org/gnome/desktop/app-folders/folders"
WEATHER = """
import re, sys
import gi
gi.require_version("GWeather", "4.0")
from gi.repository import GWeather

def degrees(text, width):
    sign = -1 if text[0] == "-" else 1
    value = int(text[1:1 + width]) + int(text[1 + width:3 + width]) / 60
    if len(text) > 3 + width:
        value += int(text[3 + width:5 + width]) / 3600
    return sign * value

for line in open("/usr/share/zoneinfo/zone1970.tab"):
    field = line.rstrip("\\n").split("\\t")
    if line.startswith("#") or len(field) < 3 or field[2] != sys.argv[1]:
        continue
    lat, lon = re.match(r"([+-]\\d+)([+-]\\d+)", field[1]).groups()
    city = GWeather.Location.get_world().find_nearest_city(degrees(lat, 2), degrees(lon, 3))
    print("<" + city.serialize().print_(True) + ">")
    break
"""


def has_app(ctx: Ctx, desktop: str) -> bool:
    """True when an app's launcher is present (APT, snap, Kinobu's or the user's own)."""
    dirs = (*APP_DIRS, str(ctx.paths.applications), str(ctx.paths.home / ".local/share/applications"))
    return any(ctx.sys.files.is_file(f"{d}/{desktop}") for d in dirs)


# --- extensions ---
def shell_major(ctx: Ctx) -> str:
    """GNOME Shell's major version ("50")."""
    return ctx.sys.proc.out(["gnome-shell", "--version"]).strip().rsplit(" ", 1)[-1].split(".")[0]


def extension_step(uuid: str) -> Step:
    """One extension from extensions.gnome.org, for this GNOME Shell (a failure is a warning, F4)."""

    def folder(c: Ctx):
        """Where GNOME keeps the user's extensions."""
        return c.paths.home / ".local/share/gnome-shell/extensions" / uuid

    def apply(c: Ctx) -> None:
        """Ask extensions.gnome.org for this Shell's release, download it, install it."""
        major = shell_major(c)
        info = c.sys.net.get_json(f"https://extensions.gnome.org/extension-info/?uuid={uuid}&shell_version={major}")
        url = (info or {}).get("download_url")
        if not url:
            from kinobu.errors import E_DOWNLOAD, KinobuError
            raise KinobuError(E_DOWNLOAD, f"no release for GNOME {major}")
        archive = c.sys.files.temp_file(f"{uuid}.zip")
        c.sys.net.download(f"https://extensions.gnome.org{url}", archive)
        c.sys.proc.run(["gnome-extensions", "install", "--force", str(c.sys.files.p(archive))], live=False)
        c.ui.report.need_reboot("new GNOME extensions (logging out is enough)")

    return Step(f"desktop.ext.{uuid}", uuid, lambda c: None if c.sys.files.is_dir(folder(c)) else
                Change(f"{uuid} installed"), apply, optional=True, hint="try again later")


def own_extension_step(ctx: Ctx) -> Step:
    """Kinobu's extension for every user of the computer, the same files as this version's."""
    source = files_dir() / "extension" / OWN_EXTENSION
    target = ctx.paths.prefix / "share/gnome-shell/extensions" / OWN_EXTENSION

    def check(c: Ctx) -> Change | None:
        """A file missing, different or no longer ours → a change."""
        wanted = {f.name: f.read_bytes() for f in source.iterdir()}
        now = {name: c.sys.files.read_bytes(target / name) for name in c.sys.files.listdir(target)}
        return None if now == wanted else Change("Kinobu's GNOME extension installed")

    def apply(c: Ctx) -> None:
        """Copy the folder whole; GNOME reads it at the next login."""
        c.sys.files.install_tree(source, target)
        c.ui.report.need_reboot("new GNOME extensions (logging out is enough)")

    return Step("desktop.own-extension", "Kinobu's GNOME extension (the panels' colours, the gestures, the notices)",
                check, apply, root=True)


def scroll_step(ctx: Ctx) -> Step:
    """The small library Ripple's scroll speed needs (files/scroll), built here: GNOME Shell only loads it for
    the users who choose a speed."""
    source = files_dir() / "scroll" / "kinobu-scroll.c"
    folder = ctx.paths.prefix / "lib/kinobu"
    stamp = hashlib.sha256(source.read_bytes()).hexdigest() + "\n"

    def check(c: Ctx) -> Change | None:
        """Not there, or built from another source → a change."""
        built = c.sys.files.is_file(folder / SCROLL_LIBRARY) and c.sys.files.read_text(folder / "scroll.sha256") == stamp
        return None if built else Change("Ripple can change the scroll speed")

    def apply(c: Ctx) -> None:
        """Build it and put it in place whole (GNOME Shell may have the old one open)."""
        out = c.sys.files.temp_file(SCROLL_LIBRARY)
        c.sys.proc.run(["gcc", "-O2", "-Wall", "-fPIC", "-shared", "-fvisibility=hidden", "-Wl,-z,relro,-z,now",
                        "-o", str(out), str(source)], live=False)
        c.sys.files.put(folder / SCROLL_LIBRARY, out.read_bytes())
        c.sys.files.put(folder / "scroll.sha256", stamp)

    return Step("desktop.scroll", "Ripple's scroll speed", check, apply, root=True, optional=True)


def merged_extensions(c: Ctx) -> tuple[list[str], list[str]]:
    """Kinobu's extensions enabled next to the user's own; theirs stay as they are."""
    ours = [*SYSTEM_EXTENSIONS, *EGO_EXTENSIONS, OWN_EXTENSION]
    enabled = from_gvariant(c.sys.dconf.read("/org/gnome/shell/enabled-extensions"))
    enabled += [e for e in ours if e not in enabled]
    disabled = [e for e in from_gvariant(c.sys.dconf.read("/org/gnome/shell/disabled-extensions")) if e not in ours]
    return enabled, disabled


def extensions_step() -> Step:
    """Kinobu's extensions enabled; user extensions allowed."""
    keys = ("/org/gnome/shell/enabled-extensions", "/org/gnome/shell/disabled-extensions",
            "/org/gnome/shell/disable-user-extensions")

    def wanted(c: Ctx) -> list[str]:
        """The three values."""
        enabled, disabled = merged_extensions(c)
        return [to_gvariant(enabled), to_gvariant(disabled), "false"]

    def check(c: Ctx) -> Change | None:
        """Any of them different → a change."""
        now = [c.sys.dconf.read(k) for k in keys]
        want = wanted(c)
        same = all(n == w or (w == "[]" and n in ("", "@as []")) for n, w in zip(now, want, strict=True))
        return None if same else Change(f"{len(SYSTEM_EXTENSIONS) + len(EGO_EXTENSIONS) + 1} extensions enabled")

    def apply(c: Ctx) -> None:
        """Write the three values."""
        for key, value in zip(keys, wanted(c), strict=True):
            c.sys.dconf.write(key, "@as []" if value == "[]" else value)

    return Step("desktop.extensions", "Extensions enabled", check, apply)


# --- settings ---
def weather_location(c: Ctx) -> str:
    """The city of the system time zone in GNOME Weather's format, "" when it cannot be found."""
    zone = c.sys.proc.out(["timedatectl", "show", "-p", "Timezone", "--value"]).strip()
    if not zone:
        return ""
    return c.sys.proc.out(["python3", "-", zone], input=WEATHER).strip()


def settings_text(c: Ctx) -> str:
    """files/desktop/dconf.ini filled in (without the weather lines when no city is found)."""
    location = weather_location(c)
    text = render("desktop/dconf.ini", WORKSPACES=WORKSPACES, IDLE_DELAY=IDLE_DELAY, SLEEP_ON_AC=SLEEP_ON_AC,
                  SLEEP_ON_BATTERY=SLEEP_ON_BATTERY, WEATHER_LOCATION=location)
    if not location:
        text = "\n".join(line for line in text.splitlines()
                         if not line.startswith(("locations=", "automatic-location="))) + "\n"
    return text


def ini_values(text: str) -> dict[str, str]:
    """dconf keys and values of a keyfile."""
    values, group = {}, ""
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            group = line[1:-1].strip("/")
        elif "=" in line and not line.startswith("#") and group:
            key, _, value = line.partition("=")
            values[f"/{group}/{key.strip()}"] = value.strip()
    return values


def settings_step() -> Step:
    """Clock, weather, workspaces, power, files and the dock's place (an action: dconf may print
    values in another form than the file, so it is loaded every time and not compared again)."""
    cache: dict[str, str] = {}

    def text(c: Ctx) -> str:
        """The settings, computed once per run."""
        if "text" not in cache:
            cache["text"] = settings_text(c)
        return cache["text"]

    def check(c: Ctx) -> Change | None:
        """Any key different (as text) → load them."""
        differs = [k for k, v in ini_values(text(c)).items() if c.sys.dconf.read(k).replace(" ", "") != v.replace(" ", "")]
        if not differs:
            return None
        return Change(f"24 h clock, weather, {WORKSPACES} fixed workspaces, dock at the bottom; screen off after "
                      f"{IDLE_DELAY // 60} min, suspend after {SLEEP_ON_AC // 60} min on AC")

    def apply(c: Ctx) -> None:
        """Load the file; say when no city was found."""
        if "locations=" not in text(c):
            c.ui.info("No city found for your time zone: choose one in the Weather app")
        c.sys.dconf.load("/", text(c))

    return Step("desktop.settings", "Clock, weather, workspaces and power already set", check, apply, always=True)


def favorites_step() -> Step:
    """The dock's favourites: the installed ones."""

    def wanted(c: Ctx) -> str:
        """The installed favourites."""
        return to_gvariant([a for a in FAVORITE_APPS if has_app(c, a)])

    return Step("desktop.dock", "Dock favourites already pinned",
                lambda c: None if c.sys.dconf.read("/org/gnome/shell/favorite-apps") == wanted(c)
                or wanted(c) == "[]" else Change(f"{len(from_gvariant(wanted(c)))} apps pinned"),
                lambda c: c.sys.dconf.write("/org/gnome/shell/favorite-apps", wanted(c)))


def geary_steps(ctx: Ctx):
    """Geary's "Watch for new mail when closed": the setting plus the autostart entry it ships."""
    yield Heading("Geary in the background")
    entry = "/usr/share/applications/geary-autostart.desktop"
    if not ctx.sys.files.is_file(entry):
        ctx.ui.warn("Geary is not installed: its background mode was not set")
        return
    target = ctx.paths.home / ".config/autostart/geary-autostart.desktop"

    def check(c: Ctx) -> Change | None:
        """Setting off or entry missing → a change."""
        same = c.sys.dconf.read("/org/gnome/Geary/run-in-background") == "true" and \
            c.sys.files.read_bytes(target) == c.sys.files.read_bytes(entry)
        return None if same else Change("Watches for new mail when closed and starts hidden at login (add your "
                                        "account in Online Accounts)")

    def apply(c: Ctx) -> None:
        """Turn it on as Geary itself does."""
        c.sys.dconf.write("/org/gnome/Geary/run-in-background", "true")
        c.sys.files.put_user(target, c.sys.files.read_bytes(entry) or b"")

    yield Step("desktop.geary", "Geary watches for new mail when closed", check, apply)


# --- the app grid (finish block) ---
def app_grid(ctx: Ctx):
    """Only the APP_FOLDERS first, with their apps; an app lives in one folder only, so Kinobu's apps
    are taken out of other folders (GNOME drops a folder left with a single app)."""
    yield Heading("App grid")
    yield Step("desktop.settings-folder", "The Settings folder has its name",
               lambda c: None if c.sys.files.read_text(c.paths.home / ".local/share/desktop-directories/"
                                                          "Kinobu-Settings.directory") == render("desktop/settings.directory")
               else Change("The Settings folder's name in your language"),
               lambda c: c.sys.files.put_user(c.paths.home / ".local/share/desktop-directories/Kinobu-Settings.directory",
                                              render("desktop/settings.directory")))

    def wanted(c: Ctx) -> dict[str, str]:
        """Every dconf value the grid needs."""
        values: dict[str, str] = {}
        ids = [f[0] for f in APP_FOLDERS]
        mine = [app for f in APP_FOLDERS for app in f[3]]
        children = from_gvariant(c.sys.dconf.read("/org/gnome/desktop/app-folders/folder-children"))
        for other in children:
            if other in ids:
                continue
            current = from_gvariant(c.sys.dconf.read(f"{FOLDERS}/{other}/apps"))
            kept = [a for a in current if a not in mine]
            if len(kept) != len(current):
                values[f"{FOLDERS}/{other}/apps"] = to_gvariant(kept)
        for folder_id, name, translate, apps in APP_FOLDERS:
            values[f"{FOLDERS}/{folder_id}/name"] = f"'{name}'"
            values[f"{FOLDERS}/{folder_id}/translate"] = translate
            values[f"{FOLDERS}/{folder_id}/apps"] = to_gvariant(list(apps))
        values["/org/gnome/desktop/app-folders/folder-children"] = to_gvariant(
            children + [i for i in ids if i not in children])
        layout = ", ".join(f"'{i}': <{{'position': <{n}>}}>" for n, i in enumerate(ids))
        values["/org/gnome/shell/app-picker-layout"] = f"[{{{layout}}}]"
        return values

    yield Step("desktop.app-grid", f"Folders {' '.join(f[0] for f in APP_FOLDERS)} first",
               lambda c: Change(f"Folders {' '.join(f[0] for f in APP_FOLDERS)} first; the apps after them, where "
                                "GNOME puts them") if any(c.sys.dconf.read(k) != v for k, v in wanted(c).items()) else None,
               lambda c: [c.sys.dconf.write(k, v) for k, v in wanted(c).items()], always=True)


def steps(ctx: Ctx):
    """The block's steps."""
    yield Heading("GNOME extensions")
    for uuid in EGO_EXTENSIONS:
        yield extension_step(uuid)
    yield own_extension_step(ctx)
    yield scroll_step(ctx)
    launcher = ctx.paths.command("kinobu-launch")
    for name in ("Ripple", "Echo"):
        app = name.lower()
        yield system_file(f"desktop.{app}", str(ctx.paths.applications / f"os.kinobu.{name}.desktop"),
                          lambda c, app=app: render(f"apps/{app}.desktop", LAUNCHER=launcher), f"{name} is in the app grid")
        yield system_file(f"desktop.{app}-icon", str(ctx.paths.icons / f"hicolor/scalable/apps/os.kinobu.{name}.svg"),
                          lambda c, app=app: render(f"apps/{app}.svg"), f"{name}'s icon is installed")
    yield extensions_step()
    yield Heading("Clock, weather, workspaces, power and files")
    yield settings_step()
    yield Heading("Dock favourites")
    yield favorites_step()
    yield from geary_steps(ctx)


BLOCK = Block("desktop", "Desktop", "Extensions, dock, workspaces, clock and weather", steps)
