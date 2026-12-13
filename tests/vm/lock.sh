#!/usr/bin/env bash
# How long the desktop of the test VM stands still when it is locked and unlocked, and whether it stands any rhythm.
# For a change in Kinobu's GNOME extension that touches either (specs/rebuild/testing.md §5).
#   prepare     GNOME Shell started with --unsafe-mode (only ever in the VM) and the computer started again
#   restart     the computer started again: a session that was broken stays so
#   calm [N]    N locks and unlocks at a calm pace: ms until it answers, ms busy, the longest stop, times the look was worked out
#   fast MS     24 of them with MS between one and the next; 0: 60 all at once
#   odd         things that happen while it is locked: the mode changes, Kinobu's extension is turned off
#   state       extensions that are not running, stylesheets that are missing, and the ones there are, in order
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
vm() { bash "$HERE/vm.sh" "$@"; }
BUS="export XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus"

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
    shell '
const St = imports.gi.St, context = St.ThemeContext.get_for_stage(global.stage), m = Main.extensionManager;
globalThis.T ??= {};
if (!T.id) T.id = context.connect("changed", () => T.looks++);
T.start = act => { T.looks = 0; T.stops = []; const from = GLib.get_monotonic_time(); let last = from;
    T.poll = GLib.timeout_add(0, 5, () => { const now = GLib.get_monotonic_time();
        if (now - last > 50000) T.stops.push([(last - from) / 1000, (now - from) / 1000]); last = now; return true; }); act(); };
T.end = () => { GLib.source_remove(T.poll); const long = T.stops.map(([a, b]) => b - a);
    return [T.stops.at(-1)?.[1] ?? 0, long.reduce((a, b) => a + b, 0), Math.max(0, ...long), T.looks].map(Math.round).join(" "); };
T.lock = () => Main.screenShield.lock(true);
T.unlock = () => Main.screenShield.deactivate(true);
T.state = () => { const sheets = context.get_theme().get_custom_stylesheets(), on = [...new Set(m._enabledExtensions)].map(u => m.lookup(u)).filter(Boolean);
    const name = e => e.uuid.split("@")[0], path = f => f.get_path().split("/").slice(-2).join("/").replace(/@[^/]*/, "");
    const off = on.filter(e => e.state !== 1), bare = on.filter(e => e.state === 1 && e.stylesheet && !sheets.some(f => f.equal(e.stylesheet)));
    return [Main.sessionMode.isLocked ? "LOCKED" : "open", off.length ? `NOT RUNNING ${off.map(e => `${name(e)} (${e.error ?? e.state})`).join(", ")}` : "all running",
        bare.length ? `NO STYLESHEET ${bare.map(name).join(" ")}` : "all dressed", `${sheets.length}: ${sheets.map(path).join(" ")}`].join(" | "); };
1' >/dev/null
}

restart() {
    root "sync; rm -f /var/crash/*.crash; nohup systemctl reboot >/dev/null 2>&1 &" 2>/dev/null || true
    sleep 22
    for _ in $(seq 90); do
        [[ $(shell 1 2>/dev/null || true) == 1 ]] && break
        sleep 2
    done
    sleep 20
    helpers
}

# What GNOME Shell said or broke since it started
complaints() {
    vm ssh 'journalctl -b --no-pager _COMM=gnome-shell | grep -E "gsignal|GLib-GObject-CRITICAL|St-CRITICAL|Kinobu: |JS ERROR" | sed "s,.*gnome-shell[^ ]* ,," | cut -c1-160 | sort | uniq -c
        ls /var/crash/*.crash 2>/dev/null' || true
}

case ${1:-} in
    prepare)
        root 'mkdir -p /etc/systemd/user/org.gnome.Shell@.service.d
printf "[Service]\nExecStart=\nExecStart=/usr/bin/gnome-shell --mode=%%i --unsafe-mode\n" >/etc/systemd/user/org.gnome.Shell@.service.d/unsafe.conf
systemctl mask --now cups-browsed 2>/dev/null' || true
        session 'gsettings set org.gnome.desktop.session idle-delay 0'
        restart
        ;;
    restart) restart ;;
    calm)
        helpers
        for _ in $(seq "${2:-10}"); do
            shell 'T.start(T.lock); 1' >/dev/null
            sleep 4
            locked=$(shell 'T.end()')
            shell 'T.start(T.unlock); 1' >/dev/null
            sleep 4
            echo "lock $locked · unlock $(shell 'T.end()')"
        done
        shell 'T.state()'
        complaints
        ;;
    fast)
        helpers
        if [[ ${2:-0} == 0 ]]; then
            shell 'for (let i = 0; i < 60; i++) { Main.screenShield.lock(true); Main.screenShield.deactivate(false); } 1' >/dev/null
        else
            shell "let n = 0; T.over = false; const next = () => { if (n === 48) { T.over = true; return false; }
                if (n++ % 2) Main.screenShield.deactivate(false); else Main.screenShield.lock(false);
                GLib.timeout_add(0, $2, next); return false; }; next(); 1" >/dev/null
            for _ in $(seq 150); do
                [[ $(shell 'T.over') == true ]] && break
                sleep 1
            done
        fi
        sleep 5
        shell 'Main.screenShield.deactivate(false); 1' >/dev/null
        sleep 5
        echo "after them: $(shell 'T.state()')"
        shell 'T.lock(); 1' >/dev/null
        sleep 5
        shell 'T.unlock(); 1' >/dev/null
        sleep 5
        echo "one more:   $(shell 'T.state()')"
        complaints
        ;;
    odd)
        helpers
        us=shell@kinobu.os
        locked() {
            shell 'T.lock(); 1' >/dev/null
            sleep 4
            session "$1"
            sleep 2
            echo "$2, locked:   $(shell 'T.state()' | cut -d'|' -f1,4)"
            shell 'T.unlock(); 1' >/dev/null
            sleep 5
            echo "$2, unlocked: $(shell 'T.state()')"
        }
        locked 'gsettings set org.gnome.desktop.interface color-scheme default' "light mode"
        locked 'gsettings set org.gnome.desktop.interface color-scheme prefer-dark' "dark mode"
        locked "gnome-extensions disable $us" "Kinobu's turned off"
        session "gnome-extensions enable $us"
        sleep 4
        echo "on again: $(shell 'T.state()')"
        locked true "then a calm one"
        shell "T.lock(); 1" >/dev/null
        sleep 4
        shell "T.unlock(); Main.extensionManager.disableExtension('$us'); 1" >/dev/null
        sleep 5
        echo "turned off in the middle of an unlock: $(shell 'T.state()')"
        session "gnome-extensions enable $us"
        sleep 4
        shell "Main.extensionManager.disableExtension('$us'); T.lock(); 1" >/dev/null
        sleep 4
        shell 'T.unlock(); 1' >/dev/null
        sleep 5
        echo "turned off and locked at once: $(shell 'T.state()')"
        session "gnome-extensions enable $us"
        sleep 4
        locked true "at the end"
        complaints
        ;;
    state)
        helpers
        shell 'T.state()'
        complaints
        ;;
    *)
        sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'
        exit 2
        ;;
esac
