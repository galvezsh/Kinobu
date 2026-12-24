# ruff: noqa: F401
"""The look: the engine behind Seasons, Willow and the kinobu-theme command. A theme fills Kinobu's templates with its colours (the GTK CSS, a
Ptyxis palette) and sets GNOME's settings; nothing runs in the background. Design: specs/themes.md. No window in here.

Each part has its module, and none asks for one that is below it: base, colours, packs, themes, sheets, terminal, wallpapers, choice, own,
sounds, dress, command. What the apps use of them is here."""

from kinobu.look.base import HOME, SYSTEM_THEMES, USER_THEMES, Said, ThemeError, settings
from kinobu.look.choice import LOOK_FILE, alone, current, effective, in_use, read_look, write_look
from kinobu.look.colours import GNOME_ACCENTS, MODES, QUALITY, contrast, mix, rgb
from kinobu.look.dress import apply, bring_wallpapers, mode_now, pick, seen_palette
from kinobu.look.own import BUTTON_LAYOUTS, button_side, change_theme, delete_theme, new_theme
from kinobu.look.packs import (
    FONT_SIZES,
    cursor_file,
    cursor_themes,
    default_cursor,
    font_families,
    font_family,
    icon_families,
    icon_theme,
    users_pack,
)
from kinobu.look.sounds import SOUND_TYPES, kinobu_sound, own_sound, pick_sound, sound_choice
from kinobu.look.terminal import terminal_colours
from kinobu.look.themes import (
    colours_for,
    gnome_accent,
    load,
    load_all,
    mode_of,
    palette_name,
    resolve,
    theme_value,
    validate,
)
from kinobu.look.wallpapers import (
    WALL_SLOTS,
    backgrounds,
    current_wallpapers,
    each_is_on,
    each_wallpaper,
    the_list,
    wallpapers_to_download,
    write_list,
)
