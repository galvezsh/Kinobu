# A scene for tests/desktop/shots.sh: Grove, page by page, with entries of nobody's to open at the login. KINOBU_PARTS: only some of its pictures,
# by the beginning of their names.
# shellcheck shell=bash disable=SC2154  # start, stop, shot, $out and $KINOBU come from shots.sh
cd "$KINOBU" || exit 1
folder="$XDG_CONFIG_HOME/autostart"
mkdir -p "$folder" "$HOME/.local/bin" "$XDG_DATA_HOME/applications"
export PATH="$HOME/.local/bin:$PATH"
for app in spotify nextcloud geary; do printf '#!/bin/sh\n' >"$HOME/.local/bin/$app"; done
chmod +x "$HOME"/.local/bin/*
entry() {   # FILE NAME ICON EXEC [ANOTHER LINE]
    printf '[Desktop Entry]\nType=Application\nName=%s\nIcon=%s\nExec=%s\n%s\n' "$2" "$3" "$4" "${5:-}" >"$folder/$1.desktop"
}
entry spotify Spotify multimedia-player 'sh -c "sleep 10; exec spotify"'
entry geary Geary org.gnome.Geary 'geary --gapplication-service'
entry nextcloud Nextcloud folder-remote 'nextcloud --background'
entry nextcloud-2 'Nextcloud (otra vez)' folder-remote nextcloud
entry notes 'Copia de mis notas' '' 'sh -c "sleep 60; cd ~/Notas && git pull"' X-GNOME-Autostart-enabled=false
entry gone 'Un juego de antes' '' /opt/juego/juego
theme() { python3 -I -X utf8 src/kinobu/run.py theme set "$@" >/dev/null 2>&1; }
draw() {    # NAME SECONDS WAYS… -- ARGS…
    local name=$1 wait=$2
    shift 2
    [[ -n $KINOBU_PARTS && " $KINOBU_PARTS " != *" ${name%%-*} "* ]] && return
    start python3 -X utf8 tests/desktop/grove_scene.py "$@"
    sleep "$wait"
    shot "$name"
    stop
}
theme kinobu
draw 1-look 5 -- look
draw 2-notices 3 -- notices
draw 3-startup 4 then=unfold -- startup
draw 4-add 4 then=add -- startup
draw 5-command 4 then=command -- startup
draw 6-touchpad 3 -- touchpad
draw 7-none 3 no-touchpad -- touchpad
draw 8-face 3 -- face
draw 9-uninstalled 3 no-face -- face
draw 10-small 5 small then=column --
draw 11-small-look 5 small -- look
draw 15-small-walls 5 small -- look wallpapers
draw 12-small-startup 4 small then=unfold -- startup
theme kinobu --palette meadow
draw 13-light 5 -- look
draw 14-light-startup 4 then=unfold -- startup
