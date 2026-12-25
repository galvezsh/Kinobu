#!/usr/bin/env bash
# The thumb and three fingers on the pretend touchpad of the test VM, with this tree's Kinobu there and GNOME Shell started
# with --unsafe-mode (lock.sh prepare): each criterion of specs/pinch/spec.md, a line each.
#   pinch.sh [PART...]   first | follow | inside | once | still | swipes | other | faults; all of them without one. `first` needs a session
#                        that has just begun, whose overview nobody has seen yet (lock.sh restart)
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
vm() { bash "$HERE/vm.sh" "$@"; }
BUS="export XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus WAYLAND_DISPLAY=wayland-0"

root() {
    # shellcheck source=/dev/null
    (source "${KINOBU_VM_DIR:-$HOME/VMs/Kinobu-test}/private.env" && printf '%s\n%s\n' "$KINOBU_VM_PASSWORD" "$1") |
        vm ssh "sudo -S -p '' bash -s"
}

session() { vm ssh "$BUS; $1"; }

# JavaScript inside GNOME Shell; prints what it gives
shell() {
    printf '%s' "$1" | vm ssh "$BUS; gdbus call --session --dest org.gnome.Shell --object-path /org/gnome/Shell \
        --method org.gnome.Shell.Eval \"\$(cat)\"" | sed -E "s/^\((true|false), '//; s/'\)\$//; s/\\\\\"//g; s/\"//g"
}

helpers() {
    # shellcheck disable=SC2016  # JavaScript, not the shell's
    # A line for each gesture, some time after its end: where the overview is, the most that it moved in one step, how far it went,
    # the windows that are seen, the workspace. They are the places of the overview: 0 the desktop, 1 the windows, 2 the app grid
    shell '
const {Clutter, GLib, St} = imports.gi, place = Main.overview._overview.controls._stateAdjustment;
if (!globalThis.H) {
    globalThis.H = {told: [], steps: [], id: 0};
    place.connect("notify::value", () => H.steps.push(place.value));
    H.heard = (_stage, event) => {
        const pinch = event.type() === Clutter.EventType.TOUCHPAD_PINCH, phase = event.get_gesture_phase(), PHASE = Clutter.TouchpadGesturePhase;
        if (!pinch && event.type() !== Clutter.EventType.TOUCHPAD_SWIPE) return false;
        const what = `${pinch ? "pinch" : "swipe"}${event.get_touchpad_gesture_finger_count()}`;
        if (phase === PHASE.BEGIN) H.steps = [place.value];
        if (phase === PHASE.UPDATE) H.passed = (H.passed ?? 0) + 1;
        if (phase === PHASE.BEGIN || phase === PHASE.UPDATE) return false;
        const cancelled = phase === PHASE.CANCEL ? " cancelled" : "", passed = H.passed ?? 0; H.passed = 0;
        GLib.timeout_add(0, 600, () => { H.told.push(`${what}${cancelled}: ${H.now()} passed ${passed > 0}`); return false; });
        return false; };
}
H.now = () => { const jumps = H.steps.slice(1).map((one, i) => Math.abs(one - H.steps[i])), windows = global.get_window_actors().map(a => a.meta_window).filter(w => w.window_type === 0);
    return [`at ${+place.value.toFixed(2)}`, `least ${Math.min(...H.steps).toFixed(1)}`, `most ${Math.max(...H.steps).toFixed(1)}`, `jump ${Math.max(0, ...jumps) < 0.3 ? "none" : Math.max(...jumps).toFixed(2)}`,
        `seen ${windows.filter(w => !w.minimized).length}`, `large ${windows.filter(w => w.is_maximized()).length}`, `workspace ${global.workspace_manager.get_active_workspace_index()}`,
        `mode ${Main.actionMode}`, `hand ${place.gestureInProgress}`].join(" "); };
// Always after the extension, that connects again when the screen is unlocked: "passed" says whether it let the movement through
H.fresh = () => { H.told = []; H.steps = [place.value]; if (H.id) global.stage.disconnect(H.id); H.id = global.stage.connect("captured-event::touchpad", H.heard); };
if (!St.Settings.get().enable_animations) St.Settings.get().uninhibit_animations();
1' >/dev/null
}

# What Ripple wrote; the extension follows the file
chosen() { session "mkdir -p ~/.config/kinobu; printf '%s' '{\"gestures\": $1}' > ~/.config/kinobu/ripple.json"; sleep 0.7; }

# hands 'MOVES' EXPECTED...: the moves of touchpad.py, and what each one must leave (a pattern for each gesture, in order)
hands() {
    local what=$1 moves=$2 told line n=0
    shift 2
    shell 'H.fresh(); 1' >/dev/null
    root "python3 /home/tester/touchpad.py ${moves// / 0.4 } 0.4"
    # A thumb that begins at the lower edge is not counted at first: three fingers, that end as soon as it is
    told=$(shell 'H.told.filter(one => !one.startsWith("swipe3 cancelled")).join("|")')
    while IFS= read -r line; do
        if [[ $n -lt $# ]] && [[ $line =~ ^${*:n+1:1} ]]; then echo "ok   $what: $line"; else echo "FAIL $what: $line, and not ${*:n+1:1}"; fi
        n=$((n + 1))
    done < <([[ -z $told ]] || tr "|" "\n" <<<"$told")
    [[ $n == "$#" ]] || echo "FAIL $what: $n gestures were told of $#"
}

# nothing 'MOVES' PATTERN: with something of GNOME over the desktop, that takes the touchpad for itself: how it all is afterwards
nothing() {
    local now
    shell 'H.fresh(); 1' >/dev/null
    root "python3 /home/tester/touchpad.py ${2// / 0.4 } 0.4"
    now=$(shell 'H.now()')
    if [[ $now =~ $3 ]]; then echo "ok   $1: $now"; else echo "FAIL $1: $now, and not $3"; fi
}

there() { shell "$1; 1" >/dev/null; sleep "${2:-0.8}"; }       # something done in GNOME, and its time
desk() { there 'Main.overview.hide(); global.workspace_manager.get_workspace_by_index(0).activate(global.get_current_time()); global.get_window_actors().map(a => a.meta_window).forEach(w => w.unminimize())'; }
MINE='{"4-pinch": "apps", "4-spread": "desktop"}'

first() {
    chosen "$MINE"
    if [[ $(shell 'const place = Main.overview._overview.controls._stateAdjustment; place.value === 1 && !Main.overview.visible') != true ]]; then echo "ok   the first one: not now, the overview has been seen"; return; fi
    hands "the first one after logging in, there and back" "p4:1.1:0.6:1.1 p4:1:0.4 p4:0.5:1.3" "pinch4: at 0 .*mode 1 hand false" "pinch4: at 2 .*mode 2 hand false" "pinch4: at 0 .*mode 1 hand false"
}

follow() {
    chosen "$MINE"
    desk
    hands "the apps follow the hand, there and back" "p4:1:0.4 p4:0.5:1.3 p4:1.1:0.6:1.1 p4:1:0.7 p4:1:0.55" \
        "pinch4: at 2 least 0.0 most 2.0 jump none .*mode 2 hand false passed false" "pinch4: at 0 least 0.0 most 2.0 jump none seen 2 .*mode 1 hand false" \
        "pinch4: at 0 .*most [12].* jump none seen 2 .*mode 1 hand false" "pinch4: at 0 .*most 0.[1-4] jump none .*mode 1" "pinch4: at 2 "
    desk
    hands "a thumb that begins at the lower edge" "p4:1.3:0.45" "pinch4: at 2 .*jump none .*mode 2 hand false"
    desk
    hands "a hand that leaves finger by finger" "P4:1:0.4 P4:0.5:1.2" "pinch4 cancelled: at 2 " "pinch4 cancelled: at 0 "
    desk
    chosen '{"4-pinch": "overview", "4-spread": "apps"}'
    hands "the overview, and the apps by opening" "p4:1:0.4 p4:0.6:1.3 p4:0.6:1.3 p4:1.3:0.45" \
        "pinch4: at 1 .*most 1.0 jump none" "pinch4: at 0 .*jump none" "pinch4: at 2 .*jump none" "pinch4: at 2"
    desk
}

inside() {
    chosen "$MINE"
    desk
    there 'Main.overview.show()'
    hands "from the windows to the apps, and once more" "p4:1:0.4 p4:1:0.4" "pinch4: at 2 least 1.0 .*jump none" "pinch4: at 2 least 2.0 .*mode 2 hand false"
    desk
    there 'Main.overview.show()'
    hands "opening it closes the overview" "p4:0.6:1.3" "pinch4: at 0 .*jump none seen 2 .*mode 1"
    chosen '{"4-pinch": "maximise", "4-spread": "desktop"}'
    there 'Main.overview.show()'
    hands "any other action does nothing there" "p4:1:0.4 p4:0.6:1.3" "pinch4: at 1 .*seen 2 large 0 .*mode 2" "pinch4: at 1 .*seen 2 large 0 .*mode 2"
    desk
}

once() {
    chosen '{"4-pinch": "maximise", "4-spread": "desktop"}'
    desk
    hands "a brush" "p4:1:0.85 p4:0.9:1.1" "pinch4: at 0 .*seen 2 large 0" "pinch4: at 0 .*seen 2 large 0"
    hands "once in each pinch, however much it goes on" "p4:1:0.4 p4:1:0.5:1:0.5" "pinch4: at 0 .*large 1" "pinch4: at 0 .*large 0"
    hands "the desktop, and the windows back" "p4:0.6:1.3 p4:0.6:1.3" "pinch4: at 0 .*seen 0" "pinch4: at 0 .*seen 2"
}

still() {
    chosen "$MINE"
    desk
    there 'Main.panel.statusArea.dateMenu.menu.open()'
    nothing "with a menu open" "p4:1:0.4 p4:0.6:1.3" "at 0 .*most 0.0 .*seen 2 .*mode 128 "
    there 'Main.panel.statusArea.dateMenu.menu.close()'
    there 'Main.openRunDialog()'
    nothing "in a dialog" "p4:1:0.4 p4:0.6:1.3" "at 0 .*most 0.0 .*seen 2 .*mode 32 "
    there 'Main.runDialog.close()'
    there 'Main.screenShield.lock(false)' 3
    nothing "with the screen locked" "p4:1:0.4 p4:0.6:1.3" "at 0 .*most 0.0 .*seen 2 .*mode (4|8) "
    there 'Main.screenShield.deactivate(false)' 4
    hands "and unlocked again" "p4:1:0.4 p4:0.6:1.3" "pinch4: at 2 " "pinch4: at 0 .*mode 1 hand false"
    there 'imports.gi.St.Settings.get().inhibit_animations()'
    hands "with no animations, at once" "p4:1:0.4 p4:0.6:1.3 p4:1:0.75" "pinch4: at 2 .*jump 2.00 .*mode 2 hand false" "pinch4: at 0 .*jump 2.00 seen 2 .*mode 1 hand false" "pinch4: at 0 .*most 0.0"
    there 'imports.gi.St.Settings.get().uninhibit_animations()'
}

swipes() {
    chosen '{"3-down": "desktop", "4-sides": "windows", "4-up": "maximise", "4-down": "minimise", "4-pinch": "apps", "4-spread": "desktop"}'
    there 'Main.overview.show()'            # GNOME's own swipe up is wrong until it has been seen once: from the windows to the apps
    desk
    hands "the swipes" "3:-25:0 3:25:0 3:0:-30 3:0:30 3:0:30 3:0:30 4:0:-30 4:0:-30 4:-40:0 4:0:30" \
        "swipe3: at 0 .*workspace 1" "swipe3: at 0 .*workspace 0" "swipe3: at 1 .*mode 2" "swipe3: at 0 .*mode 1" "swipe3: at 0 .*seen 0" "swipe3: at 0 .*seen 2" \
        "swipe4: at 0 .*large 1" "swipe4: at 0 .*large 0" "swipe4: at 0 .*seen 2" "swipe4: at 0 .*seen 1"
    desk
    hands "two and three fingers are not ours" "p2:1:0.4 p3:1:0.4" "pinch2: at 0 .*passed true" "(pinch|swipe)3: at 0 .*seen 2"
    chosen '{"3-down": "desktop"}'
    hands "with nothing chosen" "p4:1:0.4 p4:0.6:1.3" "pinch4: at 0 .*seen 2 .*passed true" "pinch4: at 0 .*seen 2 .*passed true"
}

# A GNOME whose overview has no such steps, or has them and they fail: what is chosen is done as any other, or nothing is, and nothing stays half way
other() {
    chosen "$MINE"
    desk
    there 'Main.overview._gestureEnd = null'
    hands "without GNOME's steps" "p4:1:0.4" "pinch4: at 2 .*mode 2 hand false"
    there 'delete Main.overview._gestureEnd; Main.overview.hide(); Main.overview._gestureBegin = () => { throw new Error("made up"); }'
    hands "steps that fail" "p4:1:0.4" "pinch4: at 0 .*mode 1 hand false"
    there 'delete Main.overview._gestureBegin'
    hands "and they are there again" "p4:1:0.4 p4:0.5:1.3" "pinch4: at 2 .*mode 2 hand false" "pinch4: at 0 .*mode 1 hand false"
}

faults() {
    local said
    said=$(vm ssh "journalctl -b --no-pager _COMM=gnome-shell | grep -E 'CRITICAL|Kinobu: |JS ERROR|gsignal|Invalid overview' | grep -v 'made up' | sed 's,.*gnome-shell[^ ]* ,,' | cut -c1-200 | sort | uniq -c")
    if [[ -n $said ]]; then echo "FAIL what GNOME Shell complains of: $said"; else echo "ok   GNOME Shell complains of nothing"; fi
}

vm ssh 'cat > ~/touchpad.py' <"$HERE/touchpad.py"
helpers
before=$(session 'cat ~/.config/kinobu/ripple.json 2>/dev/null || true')
shell 'global.get_window_actors().map(a => a.meta_window).filter(w => w.window_type === 0).forEach(w => w.delete(global.get_current_time()));
    global.workspace_manager.get_workspace_by_index(0).activate(global.get_current_time()); 1' >/dev/null
# shellcheck disable=SC2016  # it is the VM that reads it
session 'pkill -x geary; sleep 1; for app in gnome-text-editor gnome-calculator; do systemd-run --user -q --setenv=WAYLAND_DISPLAY=wayland-0 "/usr/bin/$app"; done; sleep 3'
for part in "${@:-all}"; do
    # The first time that the overview is seen GNOME takes a while to make it, and there is a jump: only `first` looks at that one
    case $part in all | first) ;; *) there 'Main.overview.show()'; desk ;; esac
    case $part in
        all) for one in first follow inside once still swipes other faults; do "$one"; done ;;
        first | follow | inside | once | still | swipes | other | faults) "$part" ;;
        *) sed -n '2,5s/^# \{0,1\}//p' "$0"; exit 2 ;;
    esac
done
if [[ -n $before ]]; then printf '%s\n' "$before" | vm ssh 'cat > ~/.config/kinobu/ripple.json'; else session 'rm -f ~/.config/kinobu/ripple.json'; fi
