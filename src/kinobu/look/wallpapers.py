"""The four wallpapers, one per workspace: a theme's, those of Wallhaven that it names, and hanging them."""

import os

from kinobu.look.base import DATA, extension_settings, files_in, say, settings
from kinobu.look.themes import mode_of

# Four wallpapers, one per workspace; more workspaces repeat them in order (the extension's list is
# filled to EXTENSION_SLOTS, so new or dynamic workspaces always have one). Themes' wallpapers from
# Wallhaven are downloaded here, by the user, when the theme is applied.
WALL_SLOTS = 4
EXTENSION_SLOTS = 12
WALLPAPERS_DIR = os.path.join(DATA, "kinobu", "wallpapers")
WALLPAPERS_EXTENSION = ("workspace-wallpapers@jonathan.aljl.eu", "org.gnome.shell.extensions.workspace-wallpapers")
EACH_WALLPAPER = "workspace-wallpapers"        # its list


class PausedExtension:
    """A running GNOME Shell extension switched off while its settings change, then on again.

    The per-workspace wallpapers extension needs it: while it runs it takes any outside change
    of the desktop's wallpaper as the user's pick for the workspace on screen (applying a theme
    from the second workspace copied the first wallpaper onto it); switched off it captures
    nothing, and when it starts it shows the right wallpaper of the workspace on screen itself.

    GNOME Shell switches extensions off and on asynchronously (extensionSystem.js): an "on" sent
    before the "off" has finished is lost and the extension stays off (seen on 2026-11-19). So
    each step waits for GNOME to report the state, the extension gets a second before starting,
    and its start is checked and tried once more. It is put on again whatever happens in between,
    also when GNOME was slow to say that it was off; and when all of it is cut there, by who finishes
    it (`cut`: the last one was cut, so one that is off is off by that).
    Nothing happens in the tests (their own settings database is not the one GNOME reads) or
    when the extension is not switched on."""
    ACTIVE, INACTIVE = 1, 2           # ExtensionState in GNOME Shell

    def __init__(self, uuid, cut=False):
        """The extension, and whether another run was cut."""
        self.uuid, self.cut, self.bus, self.paused = uuid, cut, None, False

    def __enter__(self):
        """Off, if it is on."""
        if os.environ.get("DCONF_PROFILE"):
            return self
        from gi.repository import Gio, GLib
        try:
            self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            self.paused = self.cut
            how = self.info()
            if how.get("enabled") and how.get("state") == self.ACTIVE:      # one that failed, or is not for this GNOME, never says that it is off
                self.paused = True                     # from here on it may be off, whatever the answer is
                self.call("DisableExtension", "(b)")
                self.wait(self.INACTIVE)
        except GLib.Error:
            pass
        return self

    def __exit__(self, *_error):
        """On again. `paused` stays when it did not start."""
        self.paused = self.paused and not self.resume()

    def call(self, method, reply):
        """Ask GNOME Shell something about it."""
        from gi.repository import Gio, GLib
        return self.bus.call_sync("org.gnome.Shell.Extensions", "/org/gnome/Shell/Extensions",
                                  "org.gnome.Shell.Extensions", method, GLib.Variant("(s)", (self.uuid,)),
                                  GLib.VariantType(reply), Gio.DBusCallFlags.NONE, 3000, None).unpack()[0]

    def info(self):
        """What GNOME Shell knows of it."""
        return self.call("GetExtensionInfo", "(a{sv})")

    def wait(self, state, seconds=3.0):
        """Until it is so, or the time ends."""
        import time
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if self.info().get("state") == state:
                return True
            time.sleep(0.1)
        return False

    def resume(self):
        """Switches it on again and checks that it started (True)."""
        import time

        from gi.repository import Gio, GLib
        Gio.Settings.sync()           # it must read the settings just written
        try:
            for _again in range(2):
                time.sleep(1.0)
                self.call("EnableExtension", "(b)")
                if self.wait(self.ACTIVE):
                    return True
                self.call("DisableExtension", "(b)")   # lost "on": off for real, then on again
                self.wait(self.INACTIVE)
            self.call("EnableExtension", "(b)")
        except GLib.Error:
            try:
                self.call("EnableExtension", "(b)")
            except GLib.Error:
                pass
        return False


def wallpapers_of_each():
    """The settings of the extension with a wallpaper for each workspace, or None: without it, or with one that keeps them in another way
    (GNOME renews it by itself, and to ask GLib for a key that is not there ends the program)."""
    place = extension_settings(*WALLPAPERS_EXTENSION)
    return place if place and place.props.settings_schema.has_key(EACH_WALLPAPER) else None


def current_wallpapers():
    """The wallpaper of each workspace now (paths; "" where there is none)."""
    count = workspaces()
    walls = []
    if per_workspace := wallpapers_of_each():
        walls = per_workspace.get_strv(EACH_WALLPAPER)
    if not any(walls):
        background = settings("org.gnome.desktop.background")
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


def hang_wallpapers(pictures, left, quiet, cut=False):
    """The four wallpapers ("": the one that there is), one per workspace and repeated in order on more; the first is also the desktop of
    both modes and the lock screen. Those that the person put on a workspace stay. Returns what has to be told."""
    from gi.repository import GLib
    background = settings("org.gnome.desktop.background")
    # GNOME reads an address, where some signs of a name (#, %, ?) mean something else
    four = [GLib.filename_to_uri(one, None) if one else "" for one in pictures]
    if not background:
        return []
    notes = [] if quiet or any(four) else [say("no_wallpapers")]
    uris = [four[i % WALL_SLOTS] for i in range(EXTENSION_SLOTS)]
    per_workspace = wallpapers_of_each()
    if not per_workspace:
        first_wallpaper(background, uris[0], left)
        return notes
    old = per_workspace.get_strv(EACH_WALLPAPER)
    uris = left.each(per_workspace.props.path + EACH_WALLPAPER, old, uris)
    if uris == [*old, *[""] * EXTENSION_SLOTS][:EXTENSION_SLOTS] and background.get_string("picture-uri") in uris and not cut:
        lock_screen(uris[0], left)                             # the same: it is not turned off for nothing
        if uris[0]:
            seen_at_all(background, left)
        return notes
    with PausedExtension(WALLPAPERS_EXTENSION[0], cut) as paused:       # off while the wallpapers change
        per_workspace.set_strv(EACH_WALLPAPER, uris)
        first_wallpaper(background, uris[0], left, old)
    if paused.paused:
        notes.append(say("extension_off"))
    return notes


def first_wallpaper(background, uri, left, each=()):
    """The first workspace's is also the lock screen's, and the desktop's without the extension, which puts there that of each one (`each`)."""
    for key in PICTURE_KEYS:
        if uri:
            left.put(background, key, uri, each)
        else:
            left.leave(background, key)
    if uri:
        seen_at_all(background, left)
    lock_screen(uri, left)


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
