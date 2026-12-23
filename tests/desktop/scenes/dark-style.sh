# A scene for tests/desktop/shots.sh: GNOME's own "Dark Style" button with a theme of Kinobu's, pressed as somebody would, twice and
# in a hurry. What each press leaves goes to dark-style.txt: the icons and the cursor have to be the theme's in both modes.
# shellcheck shell=bash disable=SC2154  # js, shot, $KINOBU and $out come from shots.sh
cd "$KINOBU" || exit 1
mkdir -p "$HOME/.local/bin"
# With a file `slow` in the home, it takes its time to begin, as in a computer that is busy
# shellcheck disable=SC2016  # $HOME and $@ are for the program that is written
printf '#!/bin/sh\n[ ! -e "$HOME/slow" ] || sleep 0.6\nexec python3 -I -X utf8 "%s/src/kinobu/run.py" theme "$@"\n' "$KINOBU" >"$HOME/.local/bin/kinobu-theme"
chmod +x "$HOME/.local/bin/kinobu-theme"
export KINOBU_NO_DOWNLOAD=1
theme() { "$HOME/.local/bin/kinobu-theme" "$@" >/dev/null 2>&1; }
press() { js "Main.panel.statusArea.quickSettings._darkMode.quickSettingsItems[0].emit('clicked', 1)" >/dev/null; }
look() {     # look WHAT: what there is now
    local key
    printf '%-34s' "$1"
    for key in color-scheme gtk-theme icon-theme cursor-theme; do printf ' %s' "$(gsettings get org.gnome.desktop.interface "$key")"; done
    printf ' | GTK 3: %s\n' "$(grep -m1 -o 'theme_bg_color [^;]*' "$XDG_CONFIG_HOME/gtk-3.0/kinobu.css")"
}
{
    for one in ${KINOBU_THEMES:-nord}; do
        gnome-extensions disable shell@kinobu.os; sleep 0.5
        theme set "$one" --mode dark
        look "$one, dark"
        press; sleep 1; press; sleep 1; look "  without Kinobu's extension"
        theme set "$one" --mode dark
        gnome-extensions enable shell@kinobu.os; sleep 1
        press; sleep 2.5; look "  Dark Style off"
        press; sleep 2.5; look "  Dark Style on"
        press; sleep 0.5; press; sleep 0.4; press; sleep 3; look "  three times in a hurry"
        press; sleep 2.5; look "  and once more"
        touch "$HOME/slow"
        press; sleep 0.5; press; sleep 0.45; press; sleep 4; look "  in a hurry, with a slow engine"
        press; sleep 0.5; press; sleep 0.65; press; sleep 4; look "  the same, a moment later"
        rm "$HOME/slow"
    done
} >"$out/dark-style.txt" 2>&1
