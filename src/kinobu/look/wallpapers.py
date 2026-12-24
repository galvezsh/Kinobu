"""The four wallpapers, one per workspace: a theme's, those of Wallhaven that it names, and hanging them."""

import json
import os

from kinobu import whole
from kinobu.look.base import DATA, STATE, files_in, read, say, settings
from kinobu.look.themes import mode_of

# Four wallpapers, one per workspace; more workspaces repeat them in order (the list is filled to EXTENSION_SLOTS, so new or
# dynamic workspaces always have one). Themes' wallpapers from Wallhaven are downloaded here, by the user, when the theme is applied.
WALL_SLOTS = 4
EXTENSION_SLOTS = 12
WALLPAPERS_DIR = os.path.join(DATA, "kinobu", "wallpapers")
# The wallpaper of each workspace, which Kinobu's extension draws (wallpapers.js) and writes too, when one is chosen in GNOME:
# {"each": [an address, or two (light and dark), or ""…], "off": true (the person does not want it)} (specs/wallpapers/plan.md)
LIST = os.path.join(STATE, "kinobu", "wallpapers.json")
EACH = "/org/gnome/shell/extensions/workspace-wallpapers/workspace-wallpapers"      # its name in what was left: that of the list of before 0.7.1
EXTENSION, ORIGINAL = "shell@kinobu.os", "workspace-wallpapers@jonathan.aljl.eu"
ACTIVE = 1                          # ExtensionState in GNOME Shell


def the_list():
    """The file, as it is written: {} when it is missing, broken or something else."""
    try:
        said = json.loads(read(LIST))
    except (OSError, ValueError):
        return {}
    return said if isinstance(said, dict) else {}


def places(said):
    """What a list has for each workspace: an address, two, or "" where there is nothing that can be one."""
    each = said.get("each")
    return [one if isinstance(one, str) or (isinstance(one, list) and [type(uri) for uri in one] == [str, str]) else ""
            for one in (each if isinstance(each, list) else [])]


def each_wallpaper():
    """The places of the list in use; none when it is missing or broken, or when the person does not want it."""
    said = the_list()
    return [] if said.get("off") else places(said)


def both(place):
    """The addresses of a place: by day and by night."""
    return [place, place] if isinstance(place, str) else place


def write_list(said):
    """The list with this in it, unless it is what there is. The extension sees it at once."""
    if said != the_list():
        whole.write(LIST, f"{json.dumps(said)}\n")


def each_is_on():
    """Whether Kinobu's extension puts now a wallpaper on each workspace: the one that is running has that part, and does not wait for the
    next login, nor for whoever has turned on the one that it took after."""
    if os.environ.get("DCONF_PROFILE"):        # a test: its settings are not those that GNOME reads
        return False
    from gi.repository import Gio, GLib

    def info(uuid):
        """What GNOME Shell knows of an extension."""
        return bus.call_sync("org.gnome.Shell.Extensions", "/org/gnome/Shell/Extensions", "org.gnome.Shell.Extensions", "GetExtensionInfo",
                             GLib.Variant("(s)", (uuid,)), GLib.VariantType("(a{sv})"), Gio.DBusCallFlags.NONE, 3000, None).unpack()[0]
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        ours = info(EXTENSION)
        return ours.get("state") == ACTIVE and bool(ours.get("wallpapers")) and info(ORIGINAL).get("state") != ACTIVE
    except GLib.Error:
        return False


def current_wallpapers():
    """The wallpaper of each workspace now (paths; "" where there is none)."""
    count = workspaces()
    interface, background = settings("org.gnome.desktop.interface"), settings("org.gnome.desktop.background")
    night = bool(interface) and interface.get_string("color-scheme") == "prefer-dark"
    walls = [both(one)[night] for one in each_wallpaper()]
    if not any(walls):
        walls = [background.get_string("picture-uri")] if background else []
    from gi.repository import GLib
    paths = []
    for i in range(count):
        uri = walls[i] if i < len(walls) else (walls[0] if len(walls) == 1 else "")
        try:
            paths.append(GLib.filename_from_uri(uri)[0] if uri.startswith("file://") else uri)
        except Exception:
            paths.append("")
    return paths


def theme_wallhaven(theme, mode):
    """The Wallhaven ids of a theme's wallpapers ("wallhaven:<id>"; one list, or one per mode), as many as are used."""
    value = theme.get("wallpapers", [])
    if isinstance(value, dict):
        value = value.get(mode) or next(iter(value.values()), [])
    return [w.split(":", 1)[1] for w in value if isinstance(w, str) and w.startswith("wallhaven:")][:WALL_SLOTS]


def wallhaven_file(wallhaven_id):
    """The downloaded file of a Wallhaven id, or None."""
    for ext in (".jpg", ".png", ".jpeg", ".webp"):
        path = os.path.join(WALLPAPERS_DIR, f"wallhaven-{wallhaven_id}{ext}")
        if os.path.isfile(path) and os.path.getsize(path):         # one that a power cut left empty comes again
            return path
    return None


def wallpapers_to_download(theme, pid):
    """The theme's Wallhaven wallpapers not downloaded yet, when it has none of its own (Seasons warns that they take a while)."""
    mode = mode_of(theme, pid)
    return [] if in_its_folder(theme, mode) else [w for w in theme_wallhaven(theme, mode) if not wallhaven_file(w)]


def fetch_wallpapers(missing):
    """Downloads these, all at once. Returns notes. Set KINOBU_NO_DOWNLOAD=1 to skip it (the tests do)."""
    if not missing or os.environ.get("KINOBU_NO_DOWNLOAD") == "1":
        return []
    from concurrent.futures import ThreadPoolExecutor

    from kinobu.apps import wallhaven

    def one(wallhaven_id):
        """True when it is there."""
        try:
            wallhaven.download(wallhaven.picture(wallhaven_id), WALLPAPERS_DIR)
            return True
        except wallhaven.WallhavenError:
            return False
    with ThreadPoolExecutor(max_workers=4) as pool:
        failed = list(pool.map(one, missing)).count(False)
    return [say("no_pictures", n=failed)] if failed else []


def four_of(pictures):
    """One for each of the first four workspaces, "" where there is none."""
    return [*pictures, *[""] * WALL_SLOTS][:WALL_SLOTS]


def backgrounds(theme, mode):
    """The theme's wallpapers on this computer: its backgrounds/ folder, or those of Wallhaven, each one in its place ("": it has not
    come); [] when there is none."""
    own = in_its_folder(theme, mode)
    found = own or [wallhaven_file(w) or "" for w in theme_wallhaven(theme, mode)]
    return found if any(found) else []


def in_its_folder(theme, mode):
    """The pictures that a theme brings with it."""
    folder = os.path.join(theme["path"], "backgrounds")
    return pictures_in(os.path.join(folder, mode)) or pictures_in(folder)


def pictures_in(folder):
    """The pictures that a folder has, also as links to pictures."""
    paths = [os.path.join(folder, name) for name in files_in(folder)]
    return [one for one in paths if os.path.isfile(one) and all(name.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))
                                                               for name in (one, os.path.realpath(one)))]


def workspaces():
    """How many there are; four when it cannot be known."""
    wm = settings("org.gnome.desktop.wm.preferences")
    return max(1, wm.get_int("num-workspaces")) if wm else 4


# Each pick, in GNOME: over what was chosen there before
PICTURE_KEYS = ("picture-uri", "picture-uri-dark")


def hang_wallpapers(pictures, left, quiet):
    """The four wallpapers ("": the one that there is), one per workspace and repeated in order on more; the first is also the lock screen.
    Those that the person put on a workspace stay. Who does not want one for each has the first everywhere, until they choose one here.
    Returns what has to be told."""
    from gi.repository import GLib
    background = settings("org.gnome.desktop.background")
    # GNOME reads an address, where some signs of a name (#, %, ?) mean something else
    four = [GLib.filename_to_uri(one, None) if one else "" for one in pictures]
    if not background:
        return []
    said = the_list()
    old = places(said)
    uris = left.each(EACH, old, [four[i % WALL_SLOTS] for i in range(EXTENSION_SLOTS)])
    if left.picked & {*range(EXTENSION_SLOTS)}:
        said.pop("off", None)
    if said or any(uris):
        write_list({**said, "each": uris})
    if each_is_on() and not said.get("off"):
        first_wallpaper(background, uris[0], left, lambda key, uri: left.note(background, key, uri))     # it writes that of the workspace in use
    else:
        there = [uri for place in old for uri in both(place)]           # what it wrote there when it was on
        first_wallpaper(background, uris[0], left, lambda key, uri: left.put(background, key, uri, there))
    return [] if quiet or any(four) else [say("no_wallpapers")]


def first_wallpaper(background, place, left, put):
    """The first workspace's is also the lock screen's, and the desktop's without the extension (`put`: what is done with it)."""
    for key, uri in zip(PICTURE_KEYS, both(place), strict=True):
        if uri:
            put(key, uri)
        else:
            left.leave(background, key)
    if any(both(place)):
        seen_at_all(background, left)
    lock_screen(both(place)[0], left)


def seen_at_all(place, left):
    """Who has a plain colour behind (GNOME Tweaks) would not see the picture of the theme, or the one, that they have just put on. If they
    have not, as in an update, the colour is theirs; and how a picture fills the screen, always."""
    way = place.get_string("picture-options")
    left.put(place, "picture-options", "zoom" if way == "none" and (not left.again or left.picked & {*PICTURE_KEYS}) else way)


def lock_screen(uri, left):
    """Its picture."""
    screensaver = settings("org.gnome.desktop.screensaver")
    if screensaver and uri:
        left.put(screensaver, "picture-uri", uri)
        seen_at_all(screensaver, left)
    elif screensaver:
        left.leave(screensaver, "picture-uri")
