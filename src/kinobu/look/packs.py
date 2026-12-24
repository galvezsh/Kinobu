"""The icons, cursors and fonts that there are, their links where the apps look for them, and Papirus' folders in the theme's colour."""

import configparser
import contextlib
import os
import re
import shutil
import subprocess

from kinobu.look.base import (
    DATA,
    HOME,
    STATE,
    can_be_written,
    files_in,
    read,
    say,
    write_if_changed,
)
from kinobu.look.colours import MODES, nearest

FONTS = ("interface_font", "monospace_font")
FONT_SIZES, INTENSITIES = (6, 32), (0, 2)         # a letter of 500 leaves a desktop where nothing can be put right
SEEN_BY_ALL = "/usr/share/icons/"
LINKS_FILE = os.path.join(STATE, "kinobu", "icon-links")
CURSOR_LINKS_FILE = os.path.join(STATE, "kinobu", "cursor-links")


def link_into_home(icons, cursor, before=()):
    """Links the packs in use into the home folder, for the apps that do not look where they are:
    ~/.local/share/icons for sandboxed (Flatpak) and older ones, and ~/.icons for the cursor of X11
    apps (Spotify, VLC…): their library only looks there and in /usr/share/icons, and draws a tiny
    emergency cursor when it finds nothing. What is in /usr/share/icons is seen by all of them, and a link
    to it would go before Kinobu's own icon for Ubuntu's Show Apps button (in /usr/local)."""
    link_packs([icons, cursor], os.path.join(DATA, "icons"), LINKS_FILE, before)
    seen = os.path.isdir(os.path.join("/usr/share/icons", cursor, "cursors"))
    link_packs([] if seen else [cursor], os.path.join(HOME, ".icons"), CURSOR_LINKS_FILE, before)


def link_packs(names, folder, record, before):
    """Links these packs into a folder of the home. Links Kinobu made before (the record) and no
    longer needed are removed; anything else there is the user's and is left alone. The packs in
    use until now (before) keep theirs until the next change: an open GTK 3 app still reads them
    for a moment, and it closes itself when an icon it had found is gone (Geary did)."""
    try:
        with open(record, encoding="utf-8") as f:
            old = [line.strip() for line in f if line.strip()]
    except OSError:
        old = []
    made, ours = [], {}
    for name in dict.fromkeys(n for n in names if n):
        found, link = find_dir(name, "icons"), os.path.join(folder, name)
        target = os.path.realpath(found) if found else ""
        if not target or target.startswith((os.path.realpath(folder) + os.sep, SEEN_BY_ALL)):
            continue   # not installed, a real folder in this one, or seen by every app already
        if os.path.lexists(link) and name not in old:
            continue   # the user's own folder or link: never touched
        ours[name] = target
    write_if_changed(record, "".join(f"{n}\n" for n in dict.fromkeys((*old, *ours))))       # first: a link that is not in it is nobody's
    for name, target in ours.items():
        link = os.path.join(folder, name)
        if os.path.islink(link) and os.readlink(link) != target:
            os.unlink(link)
        if not os.path.lexists(link):
            os.makedirs(folder, exist_ok=True)
            os.symlink(target, link)
        made.append(name)
    for name in old:
        link = os.path.join(folder, name)
        if name not in made and os.path.islink(link):
            if name in before and not os.readlink(link).startswith(SEEN_BY_ALL):
                made.append(name)
            else:
                os.unlink(link)
    write_if_changed(record, "".join(f"{n}\n" for n in made))


CURSOR_MARK = "# Written by Kinobu (Seasons)"


def default_cursor(cursor):
    """~/.icons/default: the cursor for apps that do not read GNOME's setting (X11 ones)."""
    path = os.path.join(HOME, ".icons", "default", "index.theme")
    try:
        if CURSOR_MARK not in read(path):
            return   # the user's own
    except OSError:
        pass
    write_if_changed(path, f"{CURSOR_MARK}\n[Icon Theme]\nName=Default\nInherits={cursor}\n")


def find_dir(name, kind):
    """Path of an installed icon or GTK theme, or None."""
    bases = {"icons": [os.path.join(DATA, "icons"), os.path.join(HOME, ".icons"),
                       "/usr/local/share/icons", "/usr/share/icons"],
             "themes": [os.path.join(DATA, "themes"), os.path.join(HOME, ".themes"),
                        "/usr/local/share/themes", "/usr/share/themes"]}[kind]
    for base in bases:
        path = os.path.join(base, name) if name else ""
        # an icon or cursor theme has an index.theme or a cursors folder: Kinobu's own
        # /usr/local/share/icons/Yaru only adds one icon (the dock's Show Apps button) to Ubuntu's Yaru
        if path and os.path.isdir(path) and (kind != "icons" or any(
                os.path.exists(os.path.join(path, f)) for f in ("index.theme", "cursors"))):
            return path
    return None


def users_pack(name):
    """True when an icon pack or cursor theme is the user's own (its folder is in the home
    folder), False for the system's. The links Kinobu makes in ~/.local/share/icons point to the
    system's packs, so they count as the system's."""
    found = find_dir(name, "icons")
    return bool(found) and os.path.realpath(found).startswith(os.path.realpath(HOME) + os.sep)


def icon_theme(family, mode, yaru):
    """The installed icon theme of a family for a mode (Papirus → Papirus-Dark), or None."""
    dark = mode == "dark"
    if family == "Yaru":
        candidates = ["Yaru" + (f"-{yaru}" if yaru else "") + ("-dark" if dark else ""), "Yaru"]
    else:
        suffixes = ["-Dark", "-dark"] if dark else ["-Light", "-light", ""]
        candidates = [family + s for s in suffixes] + [family]
    return next((c for c in candidates if find_dir(c, "icons")), None)


ICON_BASES = lambda: [os.path.join(DATA, "icons"), os.path.join(HOME, ".icons"),  # noqa: E731
                      "/usr/local/share/icons", "/usr/share/icons"]
NOT_ICON_THEMES = {"hicolor", "locolor", "default", "HighContrast", "ContrastHigh", "gnome",
                   "ubuntu-mono-dark", "ubuntu-mono-light", "Humanity", "Humanity-Dark", "LoginIcons"}


def index_theme(path):
    """What an icon pack or a cursor theme says of itself: its [Icon Theme], without the hundreds of folders that come after it."""
    index, text = os.path.join(path, "index.theme"), ""
    with contextlib.suppress(OSError):
        if os.path.isfile(index):
            with open(index, encoding="utf-8", errors="replace") as f:
                text = f.read(1 << 20)
    own = re.search(r"^\[Icon Theme\][ \t]*\n(.*?)(?=^\[|\Z)", text, re.M | re.S)
    return dict(re.findall(r"^[ \t]*([^#;=\s][^=\n]*?)[ \t]*=[ \t]*(.*?)[ \t]*$", own[1], re.M)) if own else {}


def icon_family(name):
    """The name of a pack without its light or its dark."""
    if name.startswith("Yaru"):
        return "Yaru"
    return re.sub(r"-(dark|Dark|light|Light)$", "", name)


def icon_families():
    """Installed icon packs, one entry per family (Papirus covers Papirus-Dark and -Light)."""
    families = {}
    for base in ICON_BASES():
        for name in files_in(base):
            path = os.path.join(base, name)
            if name in NOT_ICON_THEMES or not os.path.isdir(path) or not can_be_written(name):
                continue
            info = index_theme(path)
            # Hidden ones are not full packs: GNOME 50's Adwaita has no app icons of its own
            if not info.get("Directories") or info.get("Hidden", "").lower() == "true":
                continue
            family = icon_family(name)
            families.setdefault(family, info.get("Name", family) if family == name else family)
    return sorted(families.items(), key=lambda f: (f[0] != "Yaru", f[1].lower()))


OLD_CURSORS = {"default", "handhelds", "redglass", "whiteglass", "DMZ-Black", "DMZ-White"}   # X11's


def cursor_themes():
    """Installed cursor themes: (id, name)."""
    found = {}
    for base in ICON_BASES():
        for name in files_in(base):
            path = os.path.join(base, name)
            if name not in OLD_CURSORS and os.path.isdir(os.path.join(path, "cursors")) and can_be_written(name):
                found.setdefault(name, index_theme(path).get("Name", name))
    return sorted(found.items(), key=lambda c: (c[0] != "Yaru", c[1].lower()))


def cursor_file(theme_id, names):
    """The file of the first of the cursor names that a cursor theme has."""
    for base in ICON_BASES():
        for name in names:
            path = os.path.join(base, theme_id, "cursors", name)
            if os.path.isfile(path):               # neither a pipe nor a device: nobody waits for them
                return path
    return None


ANY_FONT = ("Sans", "Serif", "Monospace", "System-ui")         # fontconfig's own names: which one each is, the computer says


def font_families():
    """The fonts that there are, by the names that GNOME gives them."""
    try:
        out = subprocess.run(["fc-list", "--format", "%{family}\n"], capture_output=True, text=True, errors="replace", timeout=20, check=False).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    return {*ANY_FONT, *(f.strip() for line in out.splitlines() for f in line.split(",") if f.strip())}


def font_family(font):
    """'Inter 11' → 'Inter'."""
    parts = font.rsplit(" ", 1)
    return parts[0] if len(parts) == 2 and re.fullmatch(r"[\d.]+", parts[1]) else font


def font_can_be_read(font):
    """False when it says a size that nobody could read, or that does not fit in the screen."""
    try:
        size = font[len(font_family(font)):].strip()
        return not size or FONT_SIZES[0] <= float(size) <= FONT_SIZES[1]
    except ValueError:
        return False


def not_there(what, value):
    """Why a pick cannot be put on, or "": a pack or a font that is not installed, with those that are."""
    if what == "icons" and not any(icon_theme(value, mode, "") for mode in MODES):
        return say("no_icons", name=value, there=", ".join(pack for pack, _name in icon_families()))
    if what == "cursor" and not find_dir(value, "icons"):
        return say("no_cursor", name=value, there=", ".join(pack for pack, _name in cursor_themes()))
    if what in FONTS and not font_can_be_read(value):
        return say("font_sizes", least=FONT_SIZES[0], most=FONT_SIZES[1])
    if what in FONTS and font_family(value).casefold() not in map(str.casefold, font_families()):
        return say("no_font", name=font_family(value))
    return ""


# Papirus draws its folders in many colours. Its own tool (papirus-folders) changes them in
# /usr/share with sudo, for every user at once; Kinobu makes a small hidden icon theme of the
# user's own instead, in ~/.local/share/icons: links to the folders of one colour, everything else
# inherited from Papirus. A theme may name its colour (folders = "violet"); otherwise the one
# nearest to the palette's accent is used.
PAPIRUS_DEFAULT = "blue"
# The front of each colour's folder, as Papirus 20250501 draws it (folder-<colour>.svg)
PAPIRUS_FOLDERS = {
    "blue": "#5294E2", "bluegrey": "#607D8B", "brown": "#AE8E6C", "carmine": "#A30002",
    "cyan": "#00BCD4", "darkcyan": "#45ABB7", "deeporange": "#EB6637", "green": "#87B158",
    "grey": "#8E8E8E", "indigo": "#5C6BC0", "magenta": "#CA71DF", "nordic": "#81A1C1",
    "orange": "#EE923A", "pink": "#F06292", "red": "#E25252", "teal": "#16A085",
    "violet": "#7E57C2", "yellow": "#F9BD30",
    # named by a theme only, never chosen from the accent
    "adwaita": "#93C0EA", "black": "#4F4F4F", "breeze": "#57B8EC", "palebrown": "#D1BFAE",
    "paleorange": "#EECA8F", "white": "#CCCCCC", "yaru": "#676767",
}
PAPIRUS_BY_ACCENT = ("blue", "bluegrey", "brown", "carmine", "cyan", "darkcyan", "deeporange", "green",
                     "grey", "indigo", "magenta", "nordic", "orange", "pink", "red", "teal", "violet", "yellow")
FOLDERS_MARK = "# Written by Kinobu (Seasons): Papirus' folders in the theme's colour. Do not edit it."


def accent_folders(accent):
    """Papirus' folder colour nearest to an accent (the hue counts, the lightness barely)."""
    return nearest(accent, {c: PAPIRUS_FOLDERS[c] for c in PAPIRUS_BY_ACCENT}, weights=(0.06, 1, 1))


def folder_links(base, colour):
    """The links of the folders' icons in a colour, {folder/name: target}, and the index.theme
    sections they need. A pack without coloured folders gives none."""
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.optionxform = str
    try:
        parser.read(os.path.join(base, "index.theme"), encoding="utf-8")
        folders = parser.get("Icon Theme", "Directories", fallback="").split(",")
    except (configparser.Error, UnicodeDecodeError):
        return {}, {}
    links, sections = {}, {}
    for folder in (f.strip() for f in folders):
        real = os.path.realpath(os.path.join(base, folder))
        if not folder.endswith("/places") or not parser.has_section(folder) or not os.path.isdir(real):
            continue
        for name in sorted(os.listdir(real)):
            target = os.readlink(os.path.join(real, name)) if os.path.islink(os.path.join(real, name)) else ""
            # folder.svg -> folder-blue.svg, folder-documents.svg -> folder-blue-documents.svg, user-home…
            if re.match(rf"^(folder|user)-{PAPIRUS_DEFAULT}[-.]", target):
                coloured = target.replace(f"-{PAPIRUS_DEFAULT}", f"-{colour}", 1)
                if os.path.isfile(os.path.join(real, coloured)):
                    links[f"{folder}/{name}"] = os.path.join(real, coloured)
        if any(k.startswith(folder + "/") for k in links):
            sections[folder] = dict(parser[folder])
    return links, sections


def ours(path):
    """True for a pack that Kinobu made."""
    try:
        return read(os.path.join(path, "index.theme")).startswith(FOLDERS_MARK)
    except OSError:
        return False


def coloured_folders(icons, colour, before=""):
    """The icon theme to use for a Papirus pack with its folders in a colour: Kinobu's hidden one
    over it (made or updated here), or the pack itself (another pack, Papirus' own colour, or no
    coloured folders). Kinobu's others are removed, except the one in use until now (before),
    which open apps still read for a moment (see link_into_home)."""
    home_icons = os.path.join(DATA, "icons")
    name, links, sections = icons, {}, {}
    base = find_dir(icons, "icons")
    if icons.startswith("Papirus") and base and colour != PAPIRUS_DEFAULT:
        links, sections = folder_links(base, colour)
        if links:
            name = f"{icons}-kinobu-{colour}"
    try:
        others = [d for d in os.listdir(home_icons) if d not in (name, before) and "-kinobu-" in d]
    except OSError:
        others = []
    for other in others:
        if ours(os.path.join(home_icons, other)):
            shutil.rmtree(os.path.join(home_icons, other), ignore_errors=True)
    if name == icons:
        return icons
    folder = os.path.join(home_icons, name)
    lines = [FOLDERS_MARK, f"# {len(links)} links to {colour} folders", "[Icon Theme]",
             f"Name={icons} ({colour} folders)", f"Inherits={icons}", "Hidden=true",
             "Directories=" + ",".join(sections), ""]
    for section, keys in sections.items():
        lines += [f"[{section}]"] + [f"{k}={v}" for k, v in keys.items()] + [""]
    index = "\n".join(lines)
    if os.path.isdir(folder) and not ours(folder):
        return icons   # a folder of the user's with that name: never touched
    if ours(folder) and read(os.path.join(folder, "index.theme")) == index:
        return name
    # Made apart and swapped in whole: the one it replaces may be in use. Its index goes first, to be known if it is cut
    new, old = folder + ".new", folder + ".old"
    for leftover in (new, old):
        shutil.rmtree(leftover, ignore_errors=True)
    write_if_changed(os.path.join(new, "index.theme"), index)
    for path, target in links.items():
        os.makedirs(os.path.join(new, os.path.dirname(path)), exist_ok=True)
        os.symlink(target, os.path.join(new, path))
    if os.path.isdir(folder):
        os.rename(folder, old)
    os.rename(new, folder)
    shutil.rmtree(old, ignore_errors=True)
    return name
