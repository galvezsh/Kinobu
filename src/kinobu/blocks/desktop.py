"""Block "desktop": GNOME extensions, clock, weather, workspaces, power, dock, Geary; the app grid
(arranged by the finish block). The look is its own block (look.py)."""

from kinobu.blocks.common import LATER, render
from kinobu.engine.step import Block, Change, Ctx, Heading, Step
from kinobu.paths import PYTHON
from kinobu.system.dconf import from_gvariant, ini_values, to_gvariant

EGO_EXTENSIONS = (                  # downloaded from extensions.gnome.org
    "caffeine@patapon.info",
    "clipboard-indicator@tudmotu.com",
    "desktop-cube@schneegans.github.com",
    "CoverflowAltTab@palatis.blogspot.com",
    "blur-my-shell@aunetx",
    "weatheroclock@CleoMenezesJr.github.io",
)
SYSTEM_EXTENSIONS = (               # shipped with Ubuntu / gnome-shell-extensions
    "ubuntu-dock@ubuntu.com", "ding@rastersoft.com", "tiling-assistant@ubuntu.com",
    "ubuntu-appindicators@ubuntu.com", "snapd-prompting@canonical.com",
    "apps-menu@gnome-shell-extensions.gcampax.github.com",
    "places-menu@gnome-shell-extensions.gcampax.github.com", "drive-menu@gnome-shell-extensions.gcampax.github.com",
)
OFF_EXTENSIONS = (                  # Ubuntu's, on by themselves: the app grid is for what the computer has
    "web-search-provider@ubuntu.com", "snapd-search-provider@canonical.com",
)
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
GROVE = "os.kinobu.Grove.desktop"
# App grid (full install only): these folders first; anything else where GNOME or the user puts it
APP_FOLDERS = (   # (id, name, translate the name, apps)
    ("System", "X-GNOME-Shell-System.directory", "true", (
        "update-manager.desktop", "firmware-updater_firmware-updater.desktop",
        "desktop-security-center_desktop-security-center.desktop", "nvidia-settings.desktop",
        "org.gnome.DiskUtility.desktop", "org.gnome.baobab.desktop", "nm-connection-editor.desktop",
        "org.gnome.Logs.desktop", "org.gnome.Sysprof.desktop")),
    ("Settings", "Kinobu-Settings.directory", "true", (
        "org.gnome.Settings.desktop", GROVE, "org.gnome.Extensions.desktop")),
    ("Utilities", "X-GNOME-Shell-Utilities.directory", "true", (
        "org.gnome.Papers.desktop", "org.gnome.Loupe.desktop", "org.gnome.Showtime.desktop",
        "org.gnome.Characters.desktop", "org.gnome.font-viewer.desktop", "gnome-language-selector.desktop",
        "org.gnome.seahorse.Application.desktop", "org.gnome.TextEditor.desktop")),
)
CHILDREN = "/org/gnome/desktop/app-folders/folder-children"
FOLDERS = "/org/gnome/desktop/app-folders/folders"
EXTENSION_KEYS = ("/org/gnome/shell/enabled-extensions", "/org/gnome/shell/disabled-extensions",
                  "/org/gnome/shell/disable-user-extensions")
DOCK_KEY = "/org/gnome/shell/favorite-apps"
GEARY_KEY, GEARY_ENTRY = "/org/gnome/Geary/run-in-background", "/usr/share/applications/geary-autostart.desktop"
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

for line in open("/usr/share/zoneinfo/zone.tab"):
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


def theirs(c: Ctx, key: str) -> bool:
    """True when this setting is the person's: changed after Kinobu, or another one than Kinobu's that the list says nothing of, where this user
    was set up before. It was so when the list began, or Kinobu found it as it wanted it and somebody changed it later."""
    return c.sys.dconf.theirs(key) or (not c.first and c.sys.ledger.find("setting", key) is None and bool(c.sys.dconf.read(key)))


# --- extensions ---
def shell_major(ctx: Ctx) -> str:
    """GNOME Shell's major version ("50")."""
    return ctx.sys.proc.out(["gnome-shell", "--version"]).strip().rsplit(" ", 1)[-1].split(".")[0]


def extension_folder(ctx: Ctx, uuid: str):
    """Where GNOME keeps one of the user's extensions."""
    return ctx.paths.home / ".local/share/gnome-shell/extensions" / uuid


def extension_places(ctx: Ctx, uuid: str) -> tuple:
    """All that there is of one: its folder, an update of it that GNOME has waiting (the next login would bring it back) and what it kept."""
    folder = extension_folder(ctx, uuid)
    return folder, folder.parent.with_name("extension-updates") / uuid, ctx.paths.home / ".cache" / uuid


def extension_step(uuid: str) -> Step:
    """One extension from extensions.gnome.org, for this GNOME Shell (a failure is a warning, F4)."""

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
        with c.sys.ledger.announced("extension", [uuid], user=True, arrived=lambda _: c.sys.files.exists(extension_folder(c, uuid))):
            c.sys.proc.run(["gnome-extensions", "install", "--force", str(c.sys.files.p(archive))], live=False)
            c.sys.files.on_disk(extension_folder(c, uuid))
        c.ui.report.need_reboot("new GNOME extensions (logging out is enough)")

    return Step(f"desktop.ext.{uuid}", uuid, lambda c: None if c.sys.files.size(extension_folder(c, uuid) / "metadata.json") else
                Change(f"{uuid} installed"), apply, optional=True, program="extensions",
                failed=f"{uuid} could not be installed",
                hint=LATER)


def merged_extensions(c: Ctx) -> tuple[list[str], list[str]]:
    """Kinobu's extensions enabled next to the user's own and OFF_EXTENSIONS turned off; theirs stay as they are, and so do the ones
    that they turned off, or on, after Kinobu."""
    on, off, _all = EXTENSION_KEYS
    ours = [e for e in (*SYSTEM_EXTENSIONS, *EGO_EXTENSIONS) if not c.sys.dconf.undone(on, e)]
    out = [e for e in OFF_EXTENSIONS if not c.sys.dconf.undone(off, e)]
    enabled, disabled = (from_gvariant(c.sys.dconf.read(key)) for key in (on, off))
    enabled = [e for e in enabled if e not in out] + [e for e in ours if e not in enabled]
    disabled = [e for e in disabled if e not in ours]
    return enabled, disabled + [e for e in out if e not in disabled]


def extensions_step() -> Step:
    """Kinobu's extensions enabled; user extensions allowed."""
    def wanted(c: Ctx) -> list[str]:
        """The three values."""
        enabled, disabled = merged_extensions(c)
        return [to_gvariant(enabled), to_gvariant(disabled), "false"]

    def differs(c: Ctx) -> dict[str, str]:
        """The keys that are not as wanted (an empty list and none at all are the same)."""
        now = {k: c.sys.dconf.read(k) for k in EXTENSION_KEYS}
        return {k: w for k, w in zip(EXTENSION_KEYS, wanted(c), strict=True)
                if now[k] != w and not (w == to_gvariant([]) and not now[k])}

    def check(c: Ctx) -> Change | None:
        """Any of them different → a change."""
        return None if not differs(c) else Change(f"{len(SYSTEM_EXTENSIONS) + len(EGO_EXTENSIONS) + 1} extensions enabled")

    def apply(c: Ctx) -> None:
        """Write the ones that are not as wanted. The list of those that are off goes first and alone, and GNOME is asked something, which
        it answers when it has turned them off: with both lists changed at once it does so twice at the same time, and one of the others
        stays broken until the next login (facts.md)."""
        changes = differs(c)
        if off := {key: changes.pop(key) for key in EXTENSION_KEYS[1:2] if key in changes}:
            c.sys.dconf.write_all(off)
            c.sys.proc.run(["gdbus", "call", "--session", "--timeout", "10", "--dest", "org.gnome.Shell.Extensions", "--object-path",
                            "/org/gnome/Shell/Extensions", "--method", "org.gnome.Shell.Extensions.ListExtensions"], live=False, check=False)
        c.sys.dconf.write_all(changes)

    return Step("desktop.extensions", "Extensions enabled", check, apply)


# --- settings ---
def weather_location(c: Ctx) -> str:
    """The city of the system time zone in GNOME Weather's format, "" when it cannot be found."""
    zone = c.sys.proc.out(["timedatectl", "show", "-p", "Timezone", "--value"]).strip()
    if not zone:
        return ""
    return c.sys.proc.out([PYTHON, "-I", "-", zone], input=WEATHER).strip()


def settings_text(c: Ctx) -> str:
    """files/desktop/dconf.ini filled in (without the weather lines when no city is found)."""
    location = weather_location(c)
    text = render("desktop/dconf.ini", WORKSPACES=WORKSPACES, IDLE_DELAY=IDLE_DELAY, SLEEP_ON_AC=SLEEP_ON_AC,
                  SLEEP_ON_BATTERY=SLEEP_ON_BATTERY, WEATHER_LOCATION=location)
    if not location:
        text = "\n".join(line for line in text.splitlines()
                         if not line.startswith(("locations=", "automatic-location="))) + "\n"
    return text


def settings_step() -> Step:
    """Clock, weather, workspaces, power, files and the dock's place (an action: dconf may print
    values in another form than the file, so they are not compared again)."""
    cache: dict[str, str] = {}

    def text(c: Ctx) -> str:
        """The settings, computed once per run."""
        if "text" not in cache:
            cache["text"] = settings_text(c)
        return cache["text"]

    def differs(c: Ctx) -> dict[str, str]:
        """The keys with another value (as text), without the ones the user changed after Kinobu set them."""
        return {k: v for k, v in ini_values(text(c)).items()
                if c.sys.dconf.read(k).replace(" ", "") != v.replace(" ", "") and not theirs(c, k)}

    def check(c: Ctx) -> Change | None:
        """Any key different → write them."""
        if not differs(c):
            return None
        return Change(f"24 h clock, weather, {WORKSPACES} fixed workspaces, dock at the bottom; screen off after "
                      f"{IDLE_DELAY // 60} min without asking for the password, suspend after {SLEEP_ON_AC // 60} min on AC")

    def apply(c: Ctx) -> None:
        """Write them; say when no city was found."""
        if "locations=" not in text(c):
            c.ui.info("No city found for your time zone: choose one in the Weather app")
        c.sys.dconf.write_all(differs(c))

    return Step("desktop.settings", "Clock, weather, workspaces and power already set", check, apply, always=True)


def favorites_step() -> Step:
    """The dock's favourites: the installed ones, the first time. Once the user moves them the dock is theirs."""

    def wanted(c: Ctx) -> str:
        """The installed favourites."""
        return to_gvariant([a for a in FAVORITE_APPS if has_app(c, a)])

    return Step("desktop.dock", "Dock favourites already pinned",
                lambda c: None if c.sys.dconf.read(DOCK_KEY) == wanted(c)
                or wanted(c) == to_gvariant([]) or theirs(c, DOCK_KEY) else Change(f"{len(from_gvariant(wanted(c)))} apps pinned"),
                lambda c: c.sys.dconf.write(DOCK_KEY, wanted(c)))


def geary_steps(ctx: Ctx):
    """Geary's "Watch for new mail when closed": the setting plus the autostart entry it ships."""
    yield Heading("Geary in the background")
    entry = GEARY_ENTRY
    if not ctx.sys.files.is_file(entry):
        ctx.ui.warn("Geary is not installed: its background mode was not set")
        return
    target = ctx.paths.home / ".config/autostart/geary-autostart.desktop"

    def check(c: Ctx) -> Change | None:
        """Setting off or entry missing → a change, but for who turned it off in Geary, which takes the entry out too. An entry that
        somebody changed (off, or with a wait) is theirs."""
        same = c.sys.dconf.theirs(GEARY_KEY) or c.sys.dconf.read(GEARY_KEY) == "true" and c.sys.files.is_file(target)
        return None if same else Change("Watches for new mail when closed and starts hidden at login (add your "
                                        "account in Online Accounts)")

    def apply(c: Ctx) -> None:
        """Turn it on as Geary itself does."""
        c.sys.dconf.write(GEARY_KEY, "true")
        if not c.sys.files.is_file(target):
            c.sys.files.put_user(target, c.sys.files.read_bytes(entry) or b"")

    yield Step("desktop.geary", "Geary watches for new mail when closed", check, apply, program="geary")


# --- the app grid (finish block) ---
def grid_values(c: Ctx, folders: tuple = APP_FOLDERS) -> dict[str, str]:
    """Every dconf value the grid needs, with these folders of Kinobu's."""
    values: dict[str, str] = {}
    ids = [f[0] for f in folders]
    mine = [app for f in folders for app in f[3]]
    children = from_gvariant(c.sys.dconf.read(CHILDREN))
    for other in children:
        if other in ids:
            continue
        current = from_gvariant(c.sys.dconf.read(f"{FOLDERS}/{other}/apps"))
        kept = [a for a in current if a not in mine]
        if len(kept) != len(current):
            values[f"{FOLDERS}/{other}/apps"] = to_gvariant(kept)
    for folder_id, name, translate, apps in folders:
        values[f"{FOLDERS}/{folder_id}/name"] = f"'{name}'"
        values[f"{FOLDERS}/{folder_id}/translate"] = translate
        values[f"{FOLDERS}/{folder_id}/apps"] = to_gvariant(list(apps))
    values[CHILDREN] = to_gvariant(
        children + [i for i in ids if i not in children])
    layout = ", ".join(f"'{i}': <{{'position': <{n}>}}>" for n, i in enumerate(ids))
    values["/org/gnome/shell/app-picker-layout"] = f"[{{{layout}}}]"
    return values


def grid_differs(c: Ctx) -> dict[str, str]:
    """What of the grid is not as Kinobu has it, but for what the person moved. Where the folders are theirs, one of Kinobu's that is not among
    them is not brought: it would take its apps out of the one where they have them."""
    there = from_gvariant(c.sys.dconf.read(CHILDREN))
    folders = tuple(f for f in APP_FOLDERS if f[0] in there) if theirs(c, CHILDREN) else APP_FOLDERS
    return {key: value for key, value in grid_values(c, folders).items() if c.sys.dconf.read(key) != value and not theirs(c, key)}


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

    yield Step("desktop.app-grid", f"Folders {' '.join(f[0] for f in APP_FOLDERS)} first",
               lambda c: Change(f"Folders {' '.join(f[0] for f in APP_FOLDERS)} first; the apps after them, where "
                                "GNOME puts them") if grid_differs(c)
               else None, lambda c: c.sys.dconf.write_all(grid_differs(c)), always=True)


def keys(ctx: Ctx) -> list[str]:
    """The GNOME settings this block writes (the app folders of the user's own too: Kinobu's apps leave them)."""
    folders = [f"{FOLDERS}/{child}/apps" for child in from_gvariant(ctx.sys.dconf.read(CHILDREN))]
    return list(dict.fromkeys([*EXTENSION_KEYS, *ini_values(settings_text(ctx)), DOCK_KEY, GEARY_KEY, *grid_values(ctx),
                               *folders]))


def steps(ctx: Ctx):
    """The block's steps."""
    yield Heading("GNOME extensions")
    for uuid in EGO_EXTENSIONS:
        yield extension_step(uuid)
    yield extensions_step()
    yield Heading("Clock, weather, workspaces, power and files")
    yield settings_step()
    yield Heading("Dock favourites")
    yield favorites_step()
    yield from geary_steps(ctx)


BLOCK = Block("desktop", "Desktop", "Extensions, dock, workspaces, clock and weather", steps, extra=True)
