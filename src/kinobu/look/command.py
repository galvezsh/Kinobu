"""kinobu-theme, the look from the terminal: list | current | set <id> [--palette P | --mode dark|light] | validate [--strict] [<id>...] |
refresh | new | colour | buttons | delete | pick ... | sound login|logout | packs | look | own | remove | css <id> [--palette P] [--gtk3]"""

import argparse
import contextlib
import os
import shutil
import sys
import tomllib

from kinobu import unseen
from kinobu.look.base import (
    APP_ID,
    CONFIG,
    DATA,
    HOME,
    SYSTEM_THEMES,
    USER_THEMES,
    ThemeError,
    files_in,
    read,
    unlink,
)
from kinobu.look.choice import LOOK_FILE, MODE, SOUND_KEYS, alone, current, look_to_change
from kinobu.look.colours import COLOURS, MODES
from kinobu.look.dress import apply, pick
from kinobu.look.own import BUTTON_LAYOUTS, delete_theme, new_theme, set_buttons, set_colours
from kinobu.look.packs import CURSOR_LINKS_FILE, CURSOR_MARK, LINKS_FILE, cursor_themes, icon_families, ours
from kinobu.look.sheets import gtk3_css, gtk4_css, without_import
from kinobu.look.sounds import OWN_SOUNDS, pick_sound, sound_file
from kinobu.look.terminal import PTYXIS_PALETTES
from kinobu.look.themes import (
    load,
    load_all,
    mode_of,
    palette_name,
    quality,
    resolve,
    theme_ids,
    validate,
)
from kinobu.look.wallpapers import WALL_SLOTS, WALLPAPERS_DIR, theme_wallhaven


def own_files():
    """What the user made or chose themselves inside Kinobu's folders: their themes, wallpapers and sounds."""
    factory = set()
    for name in sorted(os.listdir(SYSTEM_THEMES)):
        try:
            theme = tomllib.loads(read(os.path.join(SYSTEM_THEMES, name, "theme.toml")))
        except (OSError, tomllib.TOMLDecodeError):
            continue
        factory.update(f"wallhaven-{w}" for mode in MODES for w in theme_wallhaven(theme, mode))
    themes = [os.path.join(USER_THEMES, d) for d in files_in(USER_THEMES) if os.path.isdir(os.path.join(USER_THEMES, d))]
    pictures = [os.path.join(WALLPAPERS_DIR, f) for f in files_in(WALLPAPERS_DIR) if os.path.splitext(f)[0] not in factory]
    sounds = [os.path.join(OWN_SOUNDS, which, f) for which in SOUND_KEYS for f in files_in(os.path.join(OWN_SOUNDS, which))]
    return themes + pictures + sounds


def remove_files():
    """Takes out the files of the look that are outside Kinobu's own folders: the CSS, the links in the home
    folder, the coloured folders and the terminal's palettes. GNOME's settings are not touched, and what is
    the user's stays as it is. Whoever is putting a theme on ends first, and nobody is asked for the other mode any more (modes.js)."""
    with alone():
        unlink(MODE)
        for version in ("gtk-4.0", "gtk-3.0"):
            unlink(os.path.join(CONFIG, version, f"{APP_ID}.css"))
            without_import(os.path.join(CONFIG, version, "gtk.css"))
        icons, home_icons = os.path.join(DATA, "icons"), os.path.join(HOME, ".icons")
        for record, folder in ((LINKS_FILE, icons), (CURSOR_LINKS_FILE, home_icons)):
            for name in read(record).splitlines() if os.path.isfile(record) else []:
                link = os.path.join(folder, name.strip())
                if os.path.dirname(link) == folder and os.path.islink(link):
                    os.unlink(link)
        default = os.path.join(home_icons, "default", "index.theme")
        if os.path.isfile(default) and CURSOR_MARK in read(default):
            os.unlink(default)
        for name in files_in(icons):
            if ours(os.path.join(icons, name)) and not os.path.islink(os.path.join(icons, name)):
                shutil.rmtree(os.path.join(icons, name))
        for name in files_in(PTYXIS_PALETTES):
            if name.startswith(f"{APP_ID}-") and name.endswith(".palette"):
                unlink(os.path.join(PTYXIS_PALETTES, name))
        for folder in (os.path.dirname(default), home_icons, PTYXIS_PALETTES):
            if os.path.isdir(folder) and not os.path.islink(folder) and not os.listdir(folder):
                os.rmdir(folder)


def typed(picture):
    """A picture as somebody writes it in the terminal: whole, an address as it is, "" for the theme's."""
    return "" if picture in (None, "", "theme") else picture if "://" in picture else os.path.abspath(os.path.expanduser(picture))


def parser():
    """What can be asked for."""
    top = argparse.ArgumentParser(prog="kinobu-theme", description="Kinobu's themes")
    sub = top.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="the themes, the active one marked")
    sub.add_parser("current", help="the active theme, palette and mode")
    p = sub.add_parser("set", help="apply a theme")
    p.add_argument("theme")
    p.add_argument("--palette", help="one of its palettes (kinobu-theme list)")
    p.add_argument("--mode", choices=MODES,
                   help="its palette for this mode (the one in use, or its pair)")
    p = sub.add_parser("validate", help="check themes (all when none is named)")
    p.add_argument("--strict", action="store_true", help="also fail on contrast below Kinobu's bar")
    p.add_argument("themes", nargs="*")
    sub.add_parser("refresh", help="write the active theme again (after an update)")
    p = sub.add_parser("new", help="your own copy of a theme, to change its colours")
    p.add_argument("name", help="the new theme's name")
    p.add_argument("--from", dest="source", default="kinobu", help="the theme to copy (kinobu)")
    p = sub.add_parser("colour", help="change colours of a palette of your own theme")
    p.add_argument("theme")
    p.add_argument("palette")
    p.add_argument("colours", nargs="+", metavar="KEY=#RRGGBB", help=", ".join(COLOURS))
    p = sub.add_parser("buttons", help="the window buttons of your own theme on the left or the right")
    p.add_argument("theme")
    p.add_argument("side", choices=tuple(BUTTON_LAYOUTS))
    p = sub.add_parser("delete", help="send your own theme to the Trash")
    p.add_argument("theme")
    p = sub.add_parser("pick", help="your own icons, cursor, fonts or wallpaper over the theme's "
                       "('theme' goes back to the theme's), and the login and logout sounds")
    p.add_argument("what", choices=("icons", "cursor", "interface-font", "monospace-font", "wallpaper",
                                     "wallpapers", "login-sound", "logout-sound", "panels"))
    p.add_argument("value", help="a name, a font like 'Inter 11', for a wallpaper: N PATH (1-4), "
                   "for wallpapers: PATH on all four, for a sound: kinobu, off or an audio FILE, for "
                   "GNOME's panels: theme (its colours) or off")
    p.add_argument("path", nargs="?")
    p = sub.add_parser("sound", help="the file to play when the session starts or ends (none when off)")
    p.add_argument("which", choices=tuple(SOUND_KEYS))
    sub.add_parser("packs", help="the icon packs and cursors installed, by the name that pick wants")
    sub.add_parser("look", help="your look: the theme and what you picked")
    sub.add_parser("own", help="your own themes, wallpapers and sounds: the files")
    sub.add_parser("remove", help="take the look's files out of your folders (kinobu remove uses it)")
    p = sub.add_parser("css", help="print the GTK CSS a theme makes")
    p.add_argument("theme")
    p.add_argument("--palette")
    p.add_argument("--gtk3", action="store_true")
    return top


def tell(notes):
    """What could not be done, line by line."""
    for note in notes:
        print(f"· {note}")


def list_themes(_args):
    """Each one with its palettes, the one in use marked."""
    active, palette = current()
    for t in load_all(lambda why: print(f"✘ {why}")):
        mark = "●" if t["id"] == active else " "
        own = " (yours)" if t["own"] else ""
        names = ", ".join(("●" if t["id"] == active and p == palette else "") + f"{p} ({mode_of(t, p)})" for p in t["palettes"])
        print(f"{mark} {t['id']:<14} {t.get('name', t['id'])}{own} · {names}")


def say_current(_args):
    """The theme, its palette and its mode, with a tab between them: the folder of a theme may have a space."""
    (active, palette), mode = current(), None
    if active and palette:
        with contextlib.suppress(ThemeError, KeyError):
            mode = mode_of(load(active), palette)
    print("\t".join((active, palette or "-", mode or "-")) if active else "none")


def put_on(args):
    """A theme, or the one in use again."""
    if args.command == "refresh" and not look_to_change()["theme"]:
        print("No theme applied yet")
        return
    tell(apply(args.theme, args.palette, args.mode) if args.command == "set" else apply())
    theme_id, palette = current()
    theme = load(theme_id)
    print(f"✔ {theme.get('name', theme_id)} ({palette_name(theme, palette)}) applied. Open apps take it when they open again.")


def check(args):
    """Whether the themes are right, and how they read. 1 when one is not."""
    bad = 0
    for theme_id in args.themes or theme_ids():
        try:
            theme = load(theme_id)
            problems = validate(theme)
            notes = quality(theme) if not problems else []
        except ThemeError as e:
            problems, notes = [str(e)], []
        failed = bool(problems) or (args.strict and bool(notes))
        bad += failed
        print(("✘ " if failed else "✔ ") + theme_id + "".join(f"\n    {p}" for p in problems) + "".join(f"\n    ! {n}" for n in notes))
    return 1 if bad else 0


def copy(args):
    """A theme of their own."""
    theme_id = new_theme(args.source, args.name)
    print(f"✔ {theme_id}: {os.path.join(USER_THEMES, theme_id, 'theme.toml')}")


def colour(args):
    """Colours of theirs."""
    if odd := [c for c in args.colours if "=" not in c]:
        raise ThemeError(f"{odd[0]}: a colour is written as accent=#D08770")
    tell(set_colours(args.theme, args.palette, dict(c.split("=", 1) for c in args.colours)))
    print("✔ Done (kinobu-theme refresh shows it when it is the theme in use)")


def buttons(args):
    """The side of the window buttons in theirs."""
    set_buttons(args.theme, args.side)
    print("✔ Done (kinobu-theme refresh shows it when it is the theme in use)")


def delete(args):
    """One of theirs, to the Trash."""
    delete_theme(args.theme)
    print("✔ In the Trash")


def choose(args):
    """Something of theirs over the theme's."""
    value = "" if args.value == "theme" else args.value
    if args.what == "panels" and value not in ("", "off"):
        raise ThemeError("GNOME's panels are theme or off")
    if args.what in ("login-sound", "logout-sound"):
        tell(pick_sound(args.what.split("-")[0], args.value))
    elif args.what == "wallpaper":
        if not args.value.isdigit():
            raise ThemeError("wallpaper needs a workspace number: pick wallpaper 2 ~/picture.jpg")
        if not 1 <= int(args.value) <= WALL_SLOTS:
            raise ThemeError(f"there are {WALL_SLOTS} wallpapers: 1 to {WALL_SLOTS}")
        tell(pick(wallpaper=(int(args.value) - 1, typed(args.path))))
    elif args.what == "wallpapers":
        tell(pick(wallpaper_everywhere=typed(args.value)))
    else:
        tell(pick(**{args.what.replace("-", "_"): value}))
    print("✔ Done")


def packs(_args):
    """The icons and the cursors that there are: what `pick` wants is first."""
    for what, there in (("Icons", icon_families()), ("Cursors", cursor_themes())):
        print(f"{what}:")
        for pack, name in there:
            print(unseen.without(f"  {pack}" + (f"  ({name})" if name != pack else "")))


def css(args):
    """A theme's style sheet."""
    theme = load(args.theme)
    pid = resolve(theme, args.palette)
    print(gtk3_css(theme, pid) if args.gtk3 else gtk4_css(theme, pid))


COMMANDS = {
    "list": list_themes, "current": say_current, "set": put_on, "refresh": put_on, "validate": check, "new": copy, "colour": colour,
    "buttons": buttons, "delete": delete, "pick": choose, "packs": packs, "css": css,
    "sound": lambda args: print(sound_file(args.which)),
    "look": lambda _args: print(read(LOOK_FILE) if os.path.isfile(LOOK_FILE) else "No look chosen yet"),
    "own": lambda _args: print("".join(f"{path}\n" for path in own_files()), end=""),
    "remove": lambda _args: remove_files(),
}


def main(argv):
    """Do it, or say in a line why it cannot be done."""
    args = parser().parse_args(argv)
    try:
        return COMMANDS[args.command](args) or 0
    except ThemeError as e:
        print(f"✘ {e}", file=sys.stderr)
    except OSError as e:
        print(f"✘ {e.filename or 'a file'}: {e.strerror or e}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
