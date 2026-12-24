"""A theme put on: its files, GNOME's settings and the wallpapers, with what the person picked on top. Nothing runs in the background."""

import os

from kinobu.look.base import APP_ID, CONFIG, ThemeError, say, settings, write_if_changed
from kinobu.look.choice import (
    APPLYING,
    HOLDS,
    LEFT,
    LOOK_KEYS,
    MODE,
    alone,
    effective,
    kept_apart,
    lasting,
    lasting_if_any,
    look_to_change,
    own_wallpapers,
    read_look,
    write_look,
)
from kinobu.look.colours import GNOME_ACCENTS
from kinobu.look.left import Left
from kinobu.look.packs import (
    FONT_SIZES,
    coloured_folders,
    default_cursor,
    find_dir,
    font_can_be_read,
    font_families,
    font_family,
    icon_theme,
    link_into_home,
    not_there,
)
from kinobu.look.sheets import folders_can_be_read, gtk3_css, gtk4_css, import_block, write_shell_css
from kinobu.look.terminal import dress_terminal, terminal_palette
from kinobu.look.themes import folder_colour, gnome_accent, load, mode_of, pair_of, resolve, validate
from kinobu.look.wallpapers import (
    EXTENSION_SLOTS,
    PICTURE_KEYS,
    WALL_SLOTS,
    fetch_wallpapers,
    four_of,
    hang_wallpapers,
    wallpapers_to_download,
)


def bring_wallpapers():
    """The pictures of the theme in use that are not on this computer, brought and hung. It may take minutes, and nobody has to wait
    for it: whoever holds the look (`alone`) lets it go before. Returns notes."""
    try:
        look, theme, _chosen, seen = wanted(None, None, None)
    except ThemeError:
        return []
    missing = [] if all(four_of(look["wallpapers"])) else wallpapers_to_download(theme, seen)
    notes = fetch_wallpapers(missing)
    if len(wallpapers_to_download(theme, seen)) == len(missing):        # not one came, or none was missing
        return notes
    with alone():
        look, now, _chosen, seen = wanted(None, None, None)
        if now["id"] == theme["id"]:                                    # and no other theme was put on meanwhile
            left = Left(LEFT, True)
            notes += hang_wallpapers(effective(look, now, seen)["wallpapers"], left, True)
            left.save()
    return notes


PICKED = {"icons": {"icon-theme"}, "cursor": {"cursor-theme"}, "interface_font": {"font-name", "document-font-name"},
          "monospace_font": {"monospace-font-name"}, **dict.fromkeys(("wallpapers", "wallpaper_everywhere"), {*PICTURE_KEYS, *range(EXTENSION_SLOTS)})}


def pick(**changes):
    """Changes the user's picks (icons, cursor, fonts, wallpapers; "" goes back to the theme's)
    and applies the look again. Changing one wallpaper makes all four the user's own."""
    picked = set()                             # what of GNOME this is about: its settings, and the places of the wallpapers
    with alone():
        look = look_to_change()
        for key, value in changes.items():
            picked |= PICKED.get(key, set())
            if key == "wallpaper":
                index, path = value
                picked |= {index % WALL_SLOTS, *(PICTURE_KEYS if index % WALL_SLOTS == 0 else ())}
                chosen, walls = lasting(path), own_wallpapers(look)
                walls[index % WALL_SLOTS] = chosen
                look["wallpapers"] = walls
            elif key == "wallpaper_everywhere":
                look["wallpapers"] = [lasting(value)] * WALL_SLOTS if value else []
            elif key == "wallpapers":
                look["wallpapers"] = [lasting_if_any(one) for one in value[:WALL_SLOTS]]
            elif key in LOOK_KEYS or key == "panels":
                if why := not_there(key, value) if value else "":
                    raise ThemeError(why)
                look[key] = value
        write_look(look)
    return apply(quiet=True, picked=picked)


def wanted(theme_id, palette, mode, now=""):
    """What is asked for: the look as it is, the theme, its palette, and the palette that is seen. They are the same, but for the theme
    in use put on again (no `theme_id`): in the mode where GNOME's own dark-style switch has it (`now`), the pair is seen and the choice stays."""
    again = not theme_id
    look = look_to_change() if again else read_look()
    if again and not look["theme"]:
        raise ThemeError("No theme applied yet: choose one first")
    theme = load(theme_id or look["theme"])
    problems = validate(theme)
    if problems:
        raise ThemeError(f"{theme['id']}: " + "; ".join(problems))
    chosen = resolve(theme, palette, mode, look["palette"] if look["theme"] == theme["id"] else None)
    return look, theme, chosen, seen_palette(theme, chosen, now) if again else chosen


def seen_palette(theme, chosen, now=""):
    """The palette in use as GNOME shows it: its pair, when the dark-style switch is in the other mode (`now`, if it was already asked)."""
    pair = pair_of(theme, chosen)
    return pair if pair and mode_of(theme, pair) == (now or mode_now()) else chosen


def mode_now():
    """The mode GNOME is in, "" when it cannot be known."""
    interface = settings("org.gnome.desktop.interface")
    return "" if not interface else "dark" if interface.get_string("color-scheme") == "prefer-dark" else "light"


def apply(theme_id=None, palette=None, mode=None, quiet=False, picked=None):
    """Applies a theme in one of its palettes (or the one of a mode), or the one in use again, with the user's picks on top (`picked`:
    those that they have just made). What they chose in GNOME's own Settings stays until another theme is put on, or this one once more by
    its name. Returns notes for the user (what could not be used and why); quiet leaves out what the user already knows (a theme without
    wallpapers)."""
    notes = []
    with alone():
        if broken := kept_apart():
            notes.append(say("kept_apart", file=broken))
        now = "" if theme_id else mode_now()                    # asked once: whoever presses GNOME's switch meanwhile is seen by the extension
        look, theme, chosen, seen = wanted(theme_id, palette, mode, now)
        left = Left(LEFT, not theme_id or (look["theme"] == theme["id"] and (bool(mode) or look["palette"] != chosen)), picked or ())
        look["theme"], look["palette"] = theme["id"], chosen
        use = effective(look, theme, seen)
        if gone := sum(1 for one in look["wallpapers"] if one and not os.path.isfile(one)):
            notes.append(say("pictures_gone", n=gone))
        # Everything is generated first, so a failing template changes nothing
        sheets = {"4.0": gtk4_css(theme, chosen), "3.0": gtk3_css(theme, seen)}
        terminal = terminal_palette(theme, chosen)
        cut = os.path.exists(APPLYING)
        write_if_changed(APPLYING, "")
        write_look(look)                                       # what is finished at the next login, if this is cut, is what was chosen
        notes += dress_apps(sheets, bool(theme_id))
        write_shell_css(theme, chosen, look["panels"] != "off")
        folders_can_be_read(left)
        notes += dress_gnome(theme, seen, use, now, left)
        notes += hang_wallpapers(use["wallpapers"], left, quiet or bool(wallpapers_to_download(theme, seen)), cut)
        dress_terminal(theme, chosen, *terminal, left)
        from gi.repository import Gio
        Gio.Settings.sync()
        left.save()
        os.unlink(APPLYING)
        write_if_changed(MODE, f"{now or mode_of(theme, seen)}\n")
    if not getattr(HOLDS, "it", False) and (picked is None or picked & {*range(WALL_SLOTS)}):
        notes += bring_wallpapers()                            # who holds the look asks for them when it lets it go
    return notes


def dress_apps(sheets, asked):
    """The colours of the windows, for each version of GTK. Returns what could not be written: a gtk.css that is a link to a theme
    of the whole computer, or a folder that is not theirs. The rest of the look goes on without it."""
    notes = []
    for version, css in sheets.items():
        sheet, theirs = (os.path.join(CONFIG, f"gtk-{version}", name) for name in (f"{APP_ID}.css", "gtk.css"))
        try:
            if asked or not os.path.exists(sheet):             # who took the block out of gtk.css has it so until they apply a theme
                import_block(theirs)
            write_if_changed(sheet, css)                       # the last one: a cut between them does not pass for that
        except OSError as e:
            notes.append(say("css_kept", version=version[0], file=theirs, why=e.strerror))
    return notes


def dress_gnome(theme, pid, use, mode, left):
    """GNOME's settings for a palette and what is used with it: the mode (the one it is in, when `mode` says it), the accent, the icons,
    the cursor, the fonts and the window buttons; but for what the person put in one of them (`left`). Returns what could not be used."""
    notes = []
    accent = gnome_accent(theme, pid)
    yaru = GNOME_ACCENTS.get(accent, ("", ""))[1]
    scheme = mode or mode_of(theme, pid)
    interface = settings("org.gnome.desktop.interface")
    if interface:
        before = [interface.get_string("icon-theme"), interface.get_string("cursor-theme")]
        if not mode:
            interface.set_string("color-scheme", f"prefer-{scheme}")
        schema = interface.props.settings_schema
        if schema.has_key("accent-color") and accent in schema.get_key("accent-color").get_range().unpack()[1]:      # "brown" is only Ubuntu's
            left.put(interface, "accent-color", accent)
        yarus = interface.get_string("gtk-theme")              # Ubuntu's dark-style switch writes the icons with the same name: not the person
        gtk_theme = "Yaru" + (f"-{yaru}" if yaru else "") + ("-dark" if scheme == "dark" else "")
        if find_dir(gtk_theme, "themes"):
            left.put(interface, "gtk-theme", gtk_theme)
        # A pack that is not installed falls back to Yaru in the theme's accent, never to the
        # icons of the theme before
        icons = icon_theme(use["icons"], scheme, yaru)
        if not icons:
            notes.append(say("icons_yaru", name=use["icons"]))
            icons = icon_theme("Yaru", scheme, yaru)
        if icons:
            icons = left.put(interface, "icon-theme", coloured_folders(icons, folder_colour(theme, pid), before[0]), (yarus,)).split("-kinobu-")[0]
        cursor = use["cursor"]
        if not find_dir(cursor, "icons"):
            notes.append(say("cursor_yaru", name=cursor))
            cursor = "Yaru"
        if find_dir(cursor, "icons"):
            cursor = left.put(interface, "cursor-theme", cursor)
        link_into_home(icons, cursor, before)
        default_cursor(cursor)
        notes += set_fonts(interface, use, left)
    wm = settings("org.gnome.desktop.wm.preferences")
    if wm and theme.get("button_layout"):
        left.put(wm, "button-layout", theme["button_layout"])
    elif wm:
        left.take_back(wm, "button-layout")                    # that of the theme before
    return notes


def set_fonts(interface, use, left):
    """The fonts: the pick, or the theme's, or GNOME's own (a theme without fonts resets them). Returns those not installed."""
    notes = []
    families = {one.casefold() for one in font_families()} if use["interface_font"] or use["monospace_font"] else set()
    for value, keys in ((use["interface_font"], ("font-name", "document-font-name")),
                        (use["monospace_font"], ("monospace-font-name",))):
        if value and not font_can_be_read(value):              # written by hand in look.toml
            notes.append(say("font_size_kept", name=value, least=FONT_SIZES[0], most=FONT_SIZES[1]))
            value = ""
        elif value and font_family(value).casefold() not in families:
            notes.append(say("font_kept", name=font_family(value)))
            value = ""
        for key in keys:
            left.put(interface, key, value or None)
    return notes
