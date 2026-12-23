#!/bin/bash
# Applies themes with kinobu-theme in a fake home and prints what GNOME and the files got.
# Run by tests/unit/test_desktop.py: it is started with `env -i` and its own D-Bus, so the bus and
# every service it starts (dconf-service among them) use the fake home, never the real one.
set -u
# Guard: never against a real home. On 2026-11-18 a direct run applied a theme to the author's desktop.
if [[ ${KINOBU_TEST_HOME:-} != "$HOME" || $HOME != /tmp/* || -z ${XDG_CONFIG_HOME:-} ]]; then
    echo "Run it through tests/run: it needs a fake home of its own" >&2
    exit 1
fi
cd "$(dirname "$0")/../.." || exit 1
k() { python3 -I -X utf8 src/kinobu/run.py theme "$@"; }
get() { gsettings get "$@"; }
profile() { echo "org.gnome.Ptyxis.Profile:/org/gnome/Ptyxis/Profiles/$(get org.gnome.Ptyxis default-profile-uuid | tr -d "'")/"; }
k set kinobu --mode light >/dev/null
echo "kinobu-light scheme=$(get org.gnome.desktop.interface color-scheme) accent=$(get org.gnome.desktop.interface accent-color) icons=$(get org.gnome.desktop.interface icon-theme) palette=$(get "$(profile)" palette) style=$(get org.gnome.Ptyxis interface-style)"
grep -c 'kinobu.css' "$XDG_CONFIG_HOME/gtk-4.0/gtk.css" | sed 's/^/gtk4-import=/'
grep -c 'prefers-color-scheme' "$XDG_CONFIG_HOME/gtk-4.0/kinobu.css" | sed 's/^/gtk4-variants=/'
echo "kinobu-light-palette=$(k current)"
# Palettes: one asked for by name; a mode moves to the pair; the dark-style switch's CSS has both
k set tokyo-night --palette storm >/dev/null
echo "palette-storm=$(k current) css=$(grep -c 'prefers-color-scheme' "$XDG_CONFIG_HOME/gtk-4.0/kinobu.css") bg=$(grep -m1 -o 'window-bg-color: #[0-9A-F]*' "$XDG_CONFIG_HOME/gtk-4.0/kinobu.css")"
k set tokyo-night --mode light >/dev/null
echo "mode-light=$(k current) scheme=$(get org.gnome.desktop.interface color-scheme)"
k set tokyo-night --palette nothing 2>&1 | head -1
# GNOME's own dark-style switch: what is put on again (an update, a pick) stays in the mode where the person has it, and the
# palette they chose is still the one of before
k set tokyo-night --palette storm >/dev/null
gsettings set org.gnome.desktop.interface color-scheme default
k refresh >/dev/null
echo "switched=$(k current) scheme=$(get org.gnome.desktop.interface color-scheme) gtk3=$(grep -m1 -o 'theme_bg_color #[0-9A-F]*' "$XDG_CONFIG_HOME/gtk-3.0/kinobu.css") gtk-theme=$(get org.gnome.desktop.interface gtk-theme)"
k pick icons Yaru >/dev/null
echo "switched-pick scheme=$(get org.gnome.desktop.interface color-scheme) icons=$(get org.gnome.desktop.interface icon-theme)"
gsettings set org.gnome.desktop.interface color-scheme prefer-dark
k pick icons theme >/dev/null
echo "switched-back=$(k current) scheme=$(get org.gnome.desktop.interface color-scheme) gtk3=$(grep -m1 -o 'theme_bg_color #[0-9A-F]*' "$XDG_CONFIG_HOME/gtk-3.0/kinobu.css")"
k set tokyo-night --mode light >/dev/null
# kinobu-do style, as Willow uses it (its kinobu-theme found under a prefix of the test's own)
export KINOBU_PREFIX="$HOME/prefix"
mkdir -p "$KINOBU_PREFIX/bin" && printf '#!/bin/sh\nexec python3 -I -X utf8 %s/src/kinobu/run.py theme "$@"\n' "$PWD" >"$KINOBU_PREFIX/bin/kinobu-theme"
chmod +x "$KINOBU_PREFIX/bin/kinobu-theme"
echo "do-style=$(python3 -I -X utf8 src/kinobu/run.py "do" style dark) now=$(k current)"
# A theme whose icon pack is not installed anywhere falls back to Yaru
mkdir -p "$XDG_CONFIG_HOME/kinobu/themes/missing-pack"
sed 's/^icons = .*/icons = "NoSuchIconPack"/' files/themes/macos/theme.toml >"$XDG_CONFIG_HOME/kinobu/themes/missing-pack/theme.toml"
k set missing-pack --mode light >/dev/null
echo "missing-pack icons=$(get org.gnome.desktop.interface icon-theme)"
k set macos >/dev/null
echo "macos buttons=$(get org.gnome.desktop.wm.preferences button-layout) icons=$(get org.gnome.desktop.interface icon-theme) palette=$(get "$(profile)" palette)"
test -s "$XDG_DATA_HOME/org.gnome.Ptyxis/palettes/kinobu-macos.palette" && echo "macos-palette-file=yes"
for mode in dark light; do
    grep -qE '^[0-9]+;[0-9]+;[0-9]+ [0-9]+;[0-9]+;[0-9]+ [0-9]+;[0-9]+;[0-9]+$' "$HOME/.local/state/kinobu/terminal-$mode" && echo "terminal-accent-$mode=yes"
done
k current
k set nothing-like-this 2>&1 | head -1
# The user's picks: kept when the theme changes, back to the theme's with "theme"
k pick icons Adwaita >/dev/null
k pick cursor Adwaita >/dev/null
k set tokyo-night >/dev/null
echo "picks-kept icons=$(get org.gnome.desktop.interface icon-theme) cursor=$(get org.gnome.desktop.interface cursor-theme)"
grep -c '^icons = "Adwaita"' "$XDG_CONFIG_HOME/kinobu/look.toml" | sed 's/^/look-file=/'
k pick icons theme >/dev/null
echo "back-to-theme icons=$(get org.gnome.desktop.interface icon-theme)"
# Links in the home folder: the packs in use that are not in /usr/share/icons, nothing of the user's touched
mkdir -p "$HOME/.icons/TestPack" && printf '[Icon Theme]\nName=TestPack\nInherits=Yaru\nDirectories=\n' > "$HOME/.icons/TestPack/index.theme"
mkdir -p "$HOME/.local/share/icons" && ln -s /usr/share/icons/Yaru "$HOME/.local/share/icons/MyOwn"
k set kinobu --mode dark >/dev/null
echo "ubuntus-link=$(readlink "$HOME/.local/share/icons/Yaru-olive-dark" || echo none)"
k pick icons TestPack >/dev/null
echo "home-link=$(readlink "$HOME/.local/share/icons/TestPack" | sed "s#^$HOME/##")"
k pick icons theme >/dev/null
# Open GTK 3 apps still read the pack they had: its link goes with the next change, not this one
echo "previous-link-kept=$([[ -e $HOME/.local/share/icons/TestPack ]] && echo yes || echo no)"
k set nord >/dev/null
echo "old-link-gone=$([[ -e $HOME/.local/share/icons/TestPack ]] && echo no || echo yes) own-link-kept=$([[ -L $HOME/.local/share/icons/MyOwn ]] && echo yes || echo no)"
echo "default-cursor=$(grep '^Inherits' "$HOME/.icons/default/index.theme")"
# The cursor of X11 apps (Spotify, VLC): their library must find a pack that is not in /usr/share/icons
# (a cursor with a name of its own, or the library would quietly take another theme's)
mkdir -p "$HOME/.local/share/icons/TestCursors/cursors" "$HOME/.icons/MyCursors/cursors"
cp -L /usr/share/icons/Yaru/cursors/left_ptr "$HOME/.local/share/icons/TestCursors/cursors/kinobu-test"
x11_cursor() {   # the size of the test cursor libXcursor loads from a theme (apps use "default"), or "none"
    python3 -I -c '
import ctypes, sys
try:
    lib = ctypes.CDLL("libXcursor.so.1")
except OSError:
    sys.exit(print("no-library"))
lib.XcursorLibraryLoadImage.restype = ctypes.POINTER(ctypes.c_uint32)
image = lib.XcursorLibraryLoadImage(b"kinobu-test", sys.argv[1].encode(), 48)
print(image[2] if image else "none")' "$1"
}
echo "x11-cursor-before=$(x11_cursor TestCursors)"
k pick cursor TestCursors >/dev/null
echo "x11-cursor=$(x11_cursor TestCursors) x11-default=$(x11_cursor default)"
k pick cursor Adwaita >/dev/null
k set nord >/dev/null
echo "x11-link-gone=$([[ -e $HOME/.icons/TestCursors ]] && echo no || echo yes) own-cursors-kept=$([[ -d $HOME/.icons/MyCursors/cursors ]] && echo yes || echo no)"
# GNOME's panels: one style sheet per mode while the user wants them, none when not
shell_css() { find "$XDG_DATA_HOME/kinobu" -maxdepth 1 -name 'shell-*.css' -size +1k | wc -l; }
echo "panels=$(shell_css) marks-left=$(cat "$XDG_DATA_HOME"/kinobu/shell-*.css 2>/dev/null | grep -c '@[a-z_]*@')"
k pick panels off >/dev/null
echo "panels-off=$(shell_css)"
k set nord >/dev/null
echo "panels-still-off=$(shell_css)"
k pick panels theme >/dev/null
echo "panels-back=$(shell_css)"
# Wallpapers: four; changing one makes the four yours; one on every workspace
mkdir -p "$HOME/Pictures" && cp /usr/share/backgrounds/warty-final-ubuntu.png "$HOME/Pictures/a.png" 2>/dev/null \
    || printf 'x' >"$HOME/Pictures/a.png"
k pick wallpaper 2 "$HOME/Pictures/a.png" >/dev/null
echo "one-wallpaper=$(grep -o '"[^"]*"' <<<"$(grep '^wallpapers' "$XDG_CONFIG_HOME/kinobu/look.toml")" | wc -l)"
k pick wallpapers "$HOME/Pictures/a.png" >/dev/null
echo "everywhere=$(grep -o 'a.png' "$XDG_CONFIG_HOME/kinobu/look.toml" | wc -l)"
cp "$HOME/Pictures/a.png" "$HOME/Pictures/a #1 100%.png"
k pick wallpapers "$HOME/Pictures/a #1 100%.png" >/dev/null
for key in background/picture-uri background/picture-uri-dark screensaver/picture-uri; do
    echo "odd-name=$(python3 -c '
import sys
from gi.repository import Gio
print(Gio.File.new_for_uri(sys.argv[1].strip(chr(39))).query_exists(None))' "$(dconf read "/org/gnome/desktop/$key")")"
done | sort | uniq -c
k pick wallpapers "$HOME/Pictures/a.png" >/dev/null
k pick wallpaper 5 "$HOME/Pictures/a.png" 2>&1 | head -1
# Papirus' folders in the theme's colour: a hidden theme of the user's over Papirus, one at a time
if [[ -d /usr/share/icons/Papirus ]]; then
    k set catppuccin --palette mocha >/dev/null
    echo "folders-violet=$(get org.gnome.desktop.interface icon-theme) links=$(find "$XDG_DATA_HOME/icons/Papirus-Dark-kinobu-violet" -type l | wc -l)"
    readlink "$XDG_DATA_HOME/icons/Papirus-Dark-kinobu-violet/48x48/places/folder.svg" | sed 's/^/folder-link=/'
    k set nord >/dev/null
    echo "violet-kept=$([[ -e $XDG_DATA_HOME/icons/Papirus-Dark-kinobu-violet ]] && echo yes || echo no)"
    k set nord >/dev/null
    echo "folders-nord=$(get org.gnome.desktop.interface icon-theme) violet-gone=$([[ -e $XDG_DATA_HOME/icons/Papirus-Dark-kinobu-violet ]] && echo no || echo yes)"
    k set macos >/dev/null
    k set macos >/dev/null
    echo "folders-blue=$(get org.gnome.desktop.interface icon-theme) none-left=$(find "$XDG_DATA_HOME/icons" -maxdepth 1 -name '*-kinobu-*' | wc -l)"
fi
# Session sounds: Kinobu's by default, off, or the user's own file (copied); a theme keeps them
echo "sound-default=$(basename "$(k sound login)")"
k pick logout-sound off >/dev/null
echo "sound-off=[$(k sound logout)]"
printf 'x' >"$HOME/Pictures/bell.ogg"
k pick login-sound "$HOME/Pictures/bell.ogg" >/dev/null
rm "$HOME/Pictures/bell.ogg"
k set kinobu >/dev/null
echo "sound-own=$(k sound login) logout-kept=[$(k sound logout)]"
k pick login-sound /etc/hostname 2>&1 | head -1
k pick login-sound kinobu >/dev/null
k pick login-sound own >/dev/null
echo "sound-own-again=$(basename "$(k sound login)")"
# What was chosen in GNOME's own Settings: an update, a pick of something else and the other palette leave it; that very thing picked, or
# another theme, goes over it. A terminal's profile made since then too, but for one with a palette of its own
k set tokyo-night --palette storm >/dev/null
gsettings set org.gnome.desktop.interface accent-color pink
gsettings set org.gnome.desktop.interface font-name 'Ubuntu Sans 15'
gsettings set org.gnome.desktop.interface cursor-theme Adwaita
gsettings set org.gnome.desktop.interface icon-theme HighContrast
gsettings set org.gnome.desktop.wm.preferences button-layout 'close:'
gsettings set org.gnome.desktop.background picture-uri "file://$HOME/Pictures/mine.png"
gsettings set org.gnome.desktop.screensaver picture-uri "file://$HOME/Pictures/mine.png"
gsettings set "$(profile)" palette dracula
gsettings set org.gnome.Ptyxis interface-style dark
first=$(get org.gnome.Ptyxis default-profile-uuid)
gsettings set org.gnome.Ptyxis profile-uuids "[$first, 'new', 'red']"
gsettings set org.gnome.Ptyxis.Profile:/org/gnome/Ptyxis/Profiles/red/ palette red
theirs() {
    echo "$1 $(get org.gnome.desktop.interface accent-color) $(get org.gnome.desktop.interface font-name) $(get org.gnome.desktop.interface document-font-name)" \
        "$(get org.gnome.desktop.interface cursor-theme) $(get org.gnome.desktop.interface icon-theme) $(get org.gnome.desktop.wm.preferences button-layout)" \
        "$(get org.gnome.desktop.background picture-uri | grep -o '[a-z]*.png') $(get org.gnome.desktop.screensaver picture-uri | grep -o '[a-z]*.png')" \
        "$(get "$(profile)" palette) $(get org.gnome.Ptyxis interface-style) new=$(get org.gnome.Ptyxis.Profile:/org/gnome/Ptyxis/Profiles/new/ palette) red=$(get org.gnome.Ptyxis.Profile:/org/gnome/Ptyxis/Profiles/red/ palette)"
}
for again in "refresh" "pick monospace-font theme" "set tokyo-night --mode light" "set tokyo-night --mode dark"; do
    # shellcheck disable=SC2086
    k $again >/dev/null
    theirs "theirs-$(cut -d' ' -f1 <<<"$again")"
done | sort | uniq -c
k pick interface-font theme >/dev/null
k pick icons Yaru >/dev/null
theirs "theirs-picked"
k pick icons theme >/dev/null
k pick wallpapers theme >/dev/null
k set nord >/dev/null
theirs "theirs-another-theme"
gsettings set org.gnome.Ptyxis profile-uuids "[$first]"
k pick wallpapers "$HOME/Pictures/a.png" >/dev/null
# GNOME's accent of a colour that only Ubuntu has
k new Clay --from nord >/dev/null && k colour clay polar-night accent=#D08770 >/dev/null
sed -i '/^gnome_accent/d' "$XDG_CONFIG_HOME/kinobu/themes/clay/theme.toml"
k set clay >/dev/null
echo "clay=$(get org.gnome.desktop.interface accent-color)"
# A gtk.css that is a link to a theme of the whole computer: the rest of the look is put on, and it is said
rm "$XDG_CONFIG_HOME/gtk-4.0/gtk.css" && ln -s /usr/share/themes/Yaru/gtk-4.0/gtk.css "$XDG_CONFIG_HOME/gtk-4.0/gtk.css"
k set gruvbox | grep -o 'the windows of GTK 4 keep the colours'
echo "linked-css=$(k current) $(get org.gnome.desktop.interface accent-color) $(test -e "$HOME/.local/state/kinobu/look.applying" && echo cut || echo whole)"
rm "$XDG_CONFIG_HOME/gtk-4.0/gtk.css"
# Willow's tools, from a thread as in a talk: done, and the whole desktop as it was with their undos, with what was
# chosen in GNOME's own Settings and not in Seasons (the accent, the fonts, the cursor, the buttons, each wallpaper)
desktop_now() { dconf dump / | cksum; cksum <"$XDG_CONFIG_HOME/kinobu/look.toml"; cksum <"$XDG_CONFIG_HOME/gtk-4.0/kinobu.css"; }
k set tokyo-night --palette storm >/dev/null
gsettings set org.gnome.desktop.notifications show-banners true      # written, as their undo leaves them
gsettings set org.gnome.settings-daemon.plugins.color night-light-enabled false
gsettings set org.gnome.desktop.interface accent-color pink
gsettings set org.gnome.desktop.interface font-name 'Ubuntu Sans 15'
gsettings reset org.gnome.desktop.interface monospace-font-name
gsettings set org.gnome.desktop.interface cursor-theme Adwaita
gsettings set org.gnome.desktop.wm.preferences button-layout 'close:'
gsettings set org.gnome.desktop.background picture-uri "file://$HOME/Pictures/mine.png"
gsettings set org.gnome.desktop.background picture-uri-dark "file://$HOME/Pictures/mine-dark.png"
gsettings set "$(profile)" palette mine
before=$(desktop_now)
dconf dump / >"$HOME/before.ini"
python3 -I -X utf8 - "$HOME/Pictures/a.png" <<'PYTHON'
import sys
import threading

sys.path.insert(0, "src")
from kinobu.apps import theme
from kinobu.tools import do
from kinobu.willow import settings_tools, tools
from kinobu.willow.desk import Desk

desk = Desk(None, (*settings_tools.TOOLS, *tools.TOOLS))


def call(tool, /, **args):
    """One call, on its own thread."""
    said = []
    thread = threading.Thread(target=lambda: said.append(desk.answer(tool, args, threading.Event()).text))
    thread.start()
    thread.join()
    return said[0]


for name, value in (("style", "light"), ("theme", "gruvbox dark"), ("wallpaper", sys.argv[1]), ("icons", "Yaru"),
                    ("font", "Ubuntu Sans 13"), ("night_light", "on"), ("do_not_disturb", "on")):
    print("willow", name, call("setting", name=name, value=value))
print("willow-did", *theme.current(), do.out("gsettings", "get", "org.gnome.desktop.interface", "font-name"), do.now("dnd"))
for _ in range(7):
    print("willow undo", call("undo"))
PYTHON
echo "willow-undone=$([[ $(desktop_now) == "$before" ]] && echo yes || echo no)"
diff "$HOME/before.ini" <(dconf dump /)
# Leaving Kinobu, in another home with a gtk.css and icons of its own: the same files as before, byte for byte
export HOME="$HOME/leaving"
mkdir -p "$HOME/.config/gtk-4.0" "$HOME/.local/share/icons/Mine" "$HOME/.local/share/kinobu/wallpapers"
printf '/* mine */\nwindow { color: red; }\n' >"$HOME/.config/gtk-4.0/gtk.css"
printf '[Icon Theme]\nName=Mine\n' >"$HOME/.local/share/icons/Mine/index.theme"
ln -s /usr/share/icons/Yaru "$HOME/.local/share/icons/MyLink"
files_now() { (cd "$HOME" && find . -path '*/kinobu' -prune -o \( -type f -o -type l \) -print | sort | while read -r f; do echo "$f $(cksum <"$f" 2>/dev/null || readlink "$f")"; done); }
before=$(files_now)
k set catppuccin >/dev/null
k pick cursor Yaru >/dev/null
k pick icons Papirus-Dark >/dev/null
echo "leaving-something-there=$([[ $(files_now) != "$before" ]] && echo yes)"
k new "My own" --from nord >/dev/null
factory=$(grep -oh 'wallhaven:[a-z0-9]*' files/themes/*/theme.toml | head -1 | cut -d: -f2)
touch "$HOME/.local/share/kinobu/wallpapers/wallhaven-$factory.jpg" "$HOME/.local/share/kinobu/wallpapers/wallhaven-mine00.jpg"
echo "own=$(k own | sed "s|$HOME/||" | tr '\n' ' ')"
k remove
left=$(diff <(echo "$before") <(files_now))
echo "leaving=${left:-same}"
