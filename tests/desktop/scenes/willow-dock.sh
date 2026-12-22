# A scene for tests/desktop/shots.sh, with KINOBU_SCREENS="1280x800 1600x900": Willow's capsule and Ubuntu's dock on two screens.
# What it finds is in OUT_DIR/places.txt: the capsule, 100 px over the bottom with the dock out and 12 without it. Then it is dragged,
# and is found in that same place on both.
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
# Dragged by its line, `$1` and `$2` px from where it is
drag() {
    js "const {Clutter} = imports.gi, now = () => GLib.get_monotonic_time();
        globalThis.hand ??= Clutter.get_default_backend().get_default_seat().create_virtual_device(Clutter.InputDeviceType.POINTER_DEVICE);
        const r = global.get_window_actors().map(a => a.meta_window).find(w => w.get_title() === 'Willow').get_frame_rect(), x = r.x + r.width / 2, y = r.y + 9;
        hand.notify_absolute_motion(now(), x, y); let i = 0;
        GLib.timeout_add(0, 40, () => {
            if (++i === 2) hand.notify_button(now(), Clutter.BUTTON_PRIMARY, Clutter.ButtonState.PRESSED);
            else if (i > 2 && i <= 12) hand.notify_absolute_motion(now(), x + $1 * (i - 2) / 10, y + $2 * (i - 2) / 10);
            else if (i > 13) hand.notify_button(now(), Clutter.BUTTON_PRIMARY, Clutter.ButtonState.RELEASED);
            return i <= 13; }); 1" >/dev/null
    sleep 1.5
}
gsettings set $dock multi-monitor false
other "t.move_to_monitor(0); Main.activateWindow(t)"
start python3 tests/desktop/willow_scene.py first; sleep 2
drag 0 0                    # a hand just made is not listened to
drag 200 -300; places "dragged 200 to the right and 300 up"; stop
for screen in 1 0; do
    other "t.move_to_monitor($screen); Main.activateWindow(t)"
    start python3 tests/desktop/willow_scene.py first; sleep 2; places "come again, window on $screen"; stop
done
start python3 tests/desktop/willow_scene.py first; sleep 2
drag 1200 -100; places "dragged from the first to the second"; stop
other "t.move_to_monitor(0); Main.activateWindow(t)"
start python3 tests/desktop/willow_scene.py first; sleep 2; places "come again, window on 0"
kill "$editor"
