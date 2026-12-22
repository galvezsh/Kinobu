# A scene for tests/desktop/shots.sh, with KINOBU_SCREENS="1280x800 1600x900": Willow's capsule and Ubuntu's dock on two screens.
# What it finds is in OUT_DIR/places.txt: the capsule, 100 px over the bottom with the dock out and 12 without it.
# shellcheck shell=bash disable=SC2154  # start, stop, js, $out and $KINOBU come from shots.sh
cd "$KINOBU" || exit 1
dock=org.gnome.shell.extensions.dash-to-dock
gsettings set $dock dock-position BOTTOM; gsettings set $dock dock-fixed false; gsettings set $dock dash-max-icon-size 48
gsettings set $dock multi-monitor false
gnome-extensions enable ubuntu-dock@ubuntu.com
gnome-extensions enable shell@kinobu.os
sleep 3
places() {
    js "const w = global.get_window_actors().map(a => a.meta_window).find(w => w.get_title() === 'Willow'), r = w?.get_frame_rect(), m = Main.layoutManager.monitors[w?.get_monitor()];
        [r ? \`capsule on \${m.index}, \${m.y + m.height - r.y - r.height} over the bottom, \${Math.round(r.x + r.width / 2 - m.x - m.width / 2)} from the middle\` : 'no capsule',
         'docks ' + Main.layoutManager.uiGroup.get_children().filter(c => c.name === 'dashtodockContainer').map(d => \`\${d.monitorIndex}:\${d.getDockState()}\`)].join(' | ')" \
        | sed "s/^(true, '\"/$1 | /; s/\"')\$//" >>"$out/places.txt"
}
other() { js "const t = global.get_window_actors().map(a => a.meta_window).find(w => w.get_wm_class()?.includes('TextEditor')); $1; 1" >/dev/null; sleep 1; }
: >"$out/places.txt"
start gnome-text-editor --standalone --new-window; editor=${pids[-1]}; pids=()
sleep 3
js 'Main.overview.hide()' >/dev/null
for many in false true; do
    gsettings set $dock multi-monitor $many
    for screen in 0 1; do
        other "t.unmaximize(); t.move_to_monitor($screen); t.move_resize_frame(false, Main.layoutManager.monitors[$screen].x + 100, 60, 700, 300); Main.activateWindow(t)"
        start python3 tests/desktop/willow_scene.py first
        sleep 2
        places "a dock in each: $many, window on $screen, away"
        other 't.maximize()'; places "a dock in each: $many, window on $screen, maximised"
        other 't.unmaximize()'; places "a dock in each: $many, window on $screen, away again"
        stop
    done
done
kill "$editor"
