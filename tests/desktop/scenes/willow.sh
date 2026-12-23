# A scene for tests/desktop/shots.sh: Willow's capsule in its moments, dark and light, in the colours of Kinobu's theme
# (only its CSS: applying the theme would bring its wallpapers from the internet).
# shellcheck shell=bash disable=SC2154  # start, stop, shot and $KINOBU come from shots.sh
cd "$KINOBU" || exit 1
mkdir -p "$XDG_CONFIG_HOME/gtk-4.0"
gnome-extensions enable shell@kinobu.os
sleep 3
for look in dark:forest light:meadow; do
    python3 -I -X utf8 src/kinobu/run.py theme css kinobu --palette "${look#*:}" >"$XDG_CONFIG_HOME/gtk-4.0/gtk.css"
    gsettings set org.gnome.desktop.interface color-scheme "prefer-${look%:*}"
    gsettings set org.gnome.desktop.interface accent-color green
    for name in event repeated question list page text undone muted first saying long longest longest-saying thinking writing looking doing speaking \
            paused erased typing card-saying fault menu examples \
            settings settings-plan settings-key settings-both settings-ways; do
        start python3 tests/desktop/willow_scene.py "$name"
        sleep 2
        shot "${look%:*}-$name"
        stop
    done
done
