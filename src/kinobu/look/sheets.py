"""The style sheets that a theme makes, of Kinobu's templates with its colours: GTK 4, GTK 3 and GNOME Shell's panels."""

import os
import re

from kinobu.look.base import APP_ID, DATA, FILES, extension_settings, read, write_if_changed
from kinobu.look.colours import MODES, readable, rgb
from kinobu.look.themes import aside, colours_for, mode_of, pair_of, palette_name

TEMPLATES = os.path.join(FILES, "themes", "templates")
DETAILS = {4: os.path.join(FILES, "desktop", "gtk4.css"), 3: os.path.join(FILES, "desktop", "gtk3.css")}
SHELL_CSS = os.path.join(DATA, "kinobu", "shell-{mode}.css")   # read by Kinobu's GNOME extension
BEGIN, END = f"/* >>> {APP_ID} >>> */", f"/* <<< {APP_ID} <<< */"


def fill(template, values):
    """A text with its @NAME@ marks filled; the ones that are not known stay."""
    return re.sub(r"@([A-Za-z_]+)@", lambda m: values.get(m.group(1), m.group(0)), template)


def gtk4_css(theme, pid):
    """Layer 1 (the palette and its pair, one block per mode) and layer 2 (Kinobu's details). The
    pair answers GNOME's dark-style switch at once; a palette without a pair is used in both modes."""
    template = read(os.path.join(TEMPLATES, "gtk4-palette.css"))
    name = aside(f"{theme.get('name', theme['id'])} {palette_name(theme, pid)}")
    out = [f"/* Written by Kinobu from the theme '{name}': rewritten "
           "whenever a theme is applied. Put your own CSS in gtk.css, outside the kinobu block. */\n"]
    pair = pair_of(theme, pid)
    if pair:
        for one in (pid, pair):
            out.append(f"@media (prefers-color-scheme: {mode_of(theme, one)}) {{\n:root {{\n"
                       f"{fill(template, colours_for(theme, one))}}}\n}}\n")
    else:
        out.append(f":root {{\n{fill(template, colours_for(theme, pid))}}}\n")
    details = read(DETAILS[4])
    details = re.sub(r"^\s*--kinobu-intensity:.*$\n?", "", details, flags=re.M)   # the theme's
    # Who asks for "High contrast" wants GNOME's lines, thick and dark, and no tints: only the palette is the theme's then
    out.append(f"@media not (prefers-contrast: more) {{\n{details}\n}}\n")
    return "\n".join(out)


def gtk3_css(theme, pid):
    """The colours of a theme for the apps with GTK 3."""
    palette = fill(read(os.path.join(TEMPLATES, "gtk3-palette.css")), colours_for(theme, pid))
    return palette + "\n" + read(DETAILS[3])


def shell_css(theme, pid, mode):
    """GNOME's panels in the colours of a palette, over GNOME's style for a mode ("" when its style
    sheet is not one shellcss knows)."""
    from kinobu.look import shellcss
    colours = colours_for(theme, pid)
    css = shellcss.recolour(shellcss.installed(mode == "dark"), colours)
    if not css:
        return ""
    r, g, b = (round(v * 255) for v in rgb(colours["background"]))
    colours["panel"] = f"rgba({r}, {g}, {b}, 0.78)"
    colours["surface"] = f"rgba({r}, {g}, {b}, {0.8 if mode == 'dark' else 0.9})"
    colours["accent_text"] = readable(colours["accent"], colours["background"], colours["foreground"])
    r, g, b = (round(v * 255) for v in rgb(colours["accent"]))
    colours["accent_soft"] = f"rgba({r}, {g}, {b}, 0.35)"
    name = aside(f"{theme.get('name', theme['id'])} {palette_name(theme, pid)}")
    return (f"/* Written by Kinobu from the theme '{name}': rewritten whenever a theme is applied. */\n"
            f"{css}\n{fill(read(os.path.join(TEMPLATES, 'shell-details.css')), colours)}")


def write_shell_css(theme, pid, wanted):
    """One file per mode (the palette and its pair, as in GTK), or none when the user turned it off.
    The extension follows the files, so an open session changes at once."""
    pair = pair_of(theme, pid)
    for mode in MODES:
        path = SHELL_CSS.format(mode=mode)
        one = pair if pair and mode_of(theme, pair) == mode else pid
        css = shell_css(theme, one, mode) if wanted else ""
        if css:
            write_if_changed(path, css)
        elif os.path.exists(path):
            os.unlink(path)
    blur_keeps_theme(wanted)


def blur_keeps_theme(wanted):
    """Blur my Shell paints the panels' buttons its own grey unless it is told to keep the theme's; the blur
    stays. Its own default comes back when the panels do not take the theme's colours."""
    popup = extension_settings(*BLUR_EXTENSION)
    if popup and popup.props.settings_schema.has_key("preserve-shell-theme"):
        if wanted:
            popup.set_boolean("preserve-shell-theme", True)
        else:
            popup.reset("preserve-shell-theme")


def folders_can_be_read(left):
    """Blur my Shell 80 leaves the folders of the app grid in its light style for good when it converts its old settings, at its first
    start (its issue 1384): their names are black over a dark theme. By itself it follows the theme. Only once (`left`): a light style
    that comes later is the person's."""
    schema = BLUR_EXTENSION[1].rpartition(".")[0]
    blur, folders = (extension_settings(BLUR_EXTENSION[0], one) for one in (schema, f"{schema}.appfolder"))
    if not blur or not folders or not folders.props.settings_schema.has_key("style-dialogs"):
        return
    name = folders.props.path + "style-dialogs"
    if name in left.before:
        return
    if blur.get_int("settings-version") >= BLUR_CONVERTED:
        if folders.get_int("style-dialogs") == BLUR_LIGHT:
            folders.reset("style-dialogs")
    elif folders.get_user_value("style-dialogs") is None:
        folders.set_int("style-dialogs", BLUR_OLD_STYLE)
    left.now[name] = "by itself"


def import_block(gtk_css):
    """Adds Kinobu's managed block to gtk.css (the user's own CSS around it is kept). OSError when it cannot be read: it is not empty."""
    try:
        text = read(gtk_css)
    except FileNotFoundError:
        text = ""
    block = f'{BEGIN}\n@import url("{APP_ID}.css");\n{END}'
    if BEGIN in text and END in text:
        text = re.sub(re.escape(BEGIN) + r".*?" + re.escape(END), lambda m: block, text, flags=re.S)
    else:
        text = (text.rstrip("\n") + "\n\n" if text.strip() else "") + block + "\n"
    write_if_changed(gtk_css, text)


BLUR_EXTENSION = ("blur-my-shell@aunetx", "org.gnome.shell.extensions.blur-my-shell.popup")
BLUR_CONVERTED = 12                      # its settings-version since which 0 is the light style of the folders, and 2 by itself
BLUR_LIGHT, BLUR_OLD_STYLE = 0, 1        # and the number of before that it converts into "by itself"


def without_import(gtk_css):
    """Takes Kinobu's block out of gtk.css, with the blank line import_block() put before it; the file goes
    when nothing else is in it, unless it is a link to where the person keeps it."""
    if not os.path.isfile(gtk_css) or BEGIN not in (text := read(gtk_css)):
        return
    text = re.sub(r"(\A|\n)\n*" + re.escape(BEGIN) + r".*?" + re.escape(END) + r"\n?", r"\1", text, flags=re.S)
    if text.strip() or os.path.islink(gtk_css):
        write_if_changed(gtk_css, text)
    else:
        os.unlink(gtk_css)
