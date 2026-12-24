# A scene for tests/desktop/shots.sh: the wallpaper of each workspace, as Kinobu's extension draws it. On the desktop, in each frame of a
# slide by keys and in the overview; a picture chosen in GNOME, one with a light and a dark version, timed ones, a workspace that goes,
# files that are broken or gone, only a colour, a lock, the extension off and on, and the end of the session. Each line of
# OUT_DIR/wallpapers.txt begins with ok or BAD, and the last one is END. With KINOBU_SCREENS="1280x800 1600x900", two screens.
# KINOBU_PARTS: only some of list, files, chosen, moves, aside, ends (the last one: GNOME Shell stops in it); each one in a session of
# its own, at the same time, they take a minute and not three. `aside` is with the folder of workspace-wallpapers@jonathan.aljl.eu in
# KINOBU_EXTENSIONS.
# shellcheck shell=bash disable=SC2154  # $out and $KINOBU come from shots.sh
cd "$KINOBU" || exit 1
gsettings set org.gnome.mutter dynamic-workspaces false
gsettings set org.gnome.desktop.wm.preferences num-workspaces 4
if timeout 300 python3 -I tests/desktop/wallpapers.py >"$out/wallpapers.txt" 2>&1; then ended=END; else ended="BAD it did not get to the end"; fi
# What GNOME says of a file that is not a picture is expected; an error of JavaScript is not
grep -E "JS ERROR|Unhandled|Kinobu: |already disposed" "$out/shell.log" | sed "s/^/BAD shell.log: /" >>"$out/wallpapers.txt"
echo "$ended" >>"$out/wallpapers.txt"
