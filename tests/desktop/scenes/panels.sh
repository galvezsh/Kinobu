# A scene for tests/desktop/shots.sh: the theme's colours in GNOME's own panels, dark and light, and off.
# The quick settings show this computer's networks: never share those pictures.
# shellcheck shell=bash disable=SC2154  # js, shot and $KINOBU come from shots.sh
cd "$KINOBU" || exit 1
theme() { python3 -I -X utf8 src/kinobu/run.py theme "$@" >/dev/null; }
gnome-extensions enable shell@kinobu.os
gdbus call --session --dest org.freedesktop.Notifications --object-path /org/freedesktop/Notifications \
    --method org.freedesktop.Notifications.Notify Files 0 folder "Copy finished" "Twelve files are in Documents" \
    "[]" "{}" 0 >/dev/null
panels() {   # panels NAME: both panels open, one at a time
    js "Main.panel.toggleCalendar()" >/dev/null; shot "$1-calendar"; js "Main.panel.toggleCalendar()" >/dev/null
    sleep 1
    js "Main.panel.toggleQuickSettings()" >/dev/null; shot "$1-quick"; js "Main.panel.toggleQuickSettings()" >/dev/null
    sleep 1
}
theme set kinobu; sleep 2; panels forest
theme set catppuccin --palette latte; sleep 2; panels latte
gsettings set org.gnome.desktop.interface color-scheme prefer-dark; sleep 2; panels latte-dark-switch
theme pick panels off; sleep 2; panels off
