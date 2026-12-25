#!/usr/bin/env bash
# Grove (specs/grove/) in the test VM, from this tree and with nothing of it installed: in a real session, with a touchpad that is plugged in
# and out, a camera, GNOME's Settings and its own logins. GNOME Shell with --unsafe-mode (lock.sh prepare).
#   grove.sh [PART...]   login | settings | touchpad | camera | use | quick; `camera` needs the pretend one (face.sh camera) and face unlock.
#                        All but `camera` without one. A line for each thing, that begins with ok or FAIL.
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
vm() { bash "$HERE/vm.sh" "$@"; }
BUS="export XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus WAYLAND_DISPLAY=wayland-0 XDG_CURRENT_DESKTOP=ubuntu:GNOME LANG=es_ES.UTF-8"
# shellcheck disable=SC2088  # the VM's shell opens it
AUTOSTART='~/.config/autostart'

root() {
    # shellcheck source=/dev/null
    (source "${KINOBU_VM_DIR:-$HOME/VMs/Kinobu-test}/private.env" && printf '%s\n%s\n' "$KINOBU_VM_PASSWORD" "$1") |
        vm ssh "sudo -S -p '' bash -s"
}
session() { vm ssh "$BUS; $1"; }
shell() {
    printf '%s' "$1" | vm ssh "$BUS; gdbus call --session --dest org.gnome.Shell --object-path /org/gnome/Shell \
        --method org.gnome.Shell.Eval \"\$(cat)\"" | sed -E "s/^\((true|false), '//; s/'\)\$//; s/\\\\\"//g; s/\"//g"
}
is() { if [[ $2 =~ $3 ]]; then echo "ok   $1: $2"; else echo "FAIL $1: $2, and not $3"; fi; }      # WHAT WHAT_IT_IS PATTERN
# keys 'super' 'alt s' …: each one pressed whole, as a keyboard does it
keys() {
    local one list=()
    # shellcheck disable=SC2086  # a chord is several keys
    for one in "$@"; do list+=("[$(printf "'%s'," $one)]"); done
    shell "const {Clutter} = imports.gi, P = Clutter.KeyState.PRESSED, R = Clutter.KeyState.RELEASED;
globalThis.VK ??= Clutter.get_default_backend().get_default_seat().create_virtual_device(Clutter.InputDeviceType.KEYBOARD_DEVICE);
const t = () => imports.gi.GLib.get_monotonic_time();
for (const chord of [$(IFS=,; echo "${list[*]}")]) { const of = chord.map(k => Clutter['KEY_' + k]); of.forEach(k => VK.notify_keyval(t(), k, P)); of.reverse().forEach(k => VK.notify_keyval(t(), k, R)); } 1" >/dev/null
    sleep 0.5
}

grove() {   # ARGS…: open, with a hand inside
    session "mkdir -p ~/t; rm -f ~/t/in ~/t/out; mkfifo ~/t/in ~/t/out; (setsid python3 -X utf8 ~/kinobu/tests/vm/driven.py $* >~/t/grove.log 2>&1 &); sleep 2.5"
}
g() { printf '%s' "$1" | session 'cat >~/t/in; timeout 20 cat ~/t/out'; }         # PYTHON: asked of its window
shut() { g 'GLib.timeout_add(200, win.close) and None' >/dev/null; sleep 1; session 'grep -aE "Traceback|CRITICAL|Error" ~/t/grove.log | sort -u' || true; }
ours() { session "cd ~/kinobu/src; python3 -c '
from kinobu.apps import startup as s
print([(e.path.stem, e.on, e.command.wait, e.path.is_symlink()) for e in s.entries() if e.path.stem.startswith((\"t-\", \"org.gnome.Ca\"))])'"; }
clean() { session "rm -f $AUTOSTART/t-*.desktop $AUTOSTART/org.gnome.Calculator.desktop ~/t/opened.txt"; }
relogin() {     # the session ends as somebody ends it; GDM's own login comes with a reboot
    local before
    before=$(vm ssh 'cat /proc/sys/kernel/random/boot_id')
    root 'systemctl reboot' >/dev/null 2>&1 || true
    for _ in $(seq 90); do [[ $(vm ssh "grep -v $before /proc/sys/kernel/random/boot_id" 2>/dev/null) ]] && break; sleep 1; done
    for _ in $(seq 60); do vm ssh 'pgrep -x gnome-shell' >/dev/null 2>&1 && break; sleep 1; done
}

login() {
    clean
    # shellcheck disable=SC2016  # the VM's shell opens them
    session 'mkdir -p ~/t; cat >~/t/say.sh <<"X"
#!/bin/sh
echo "$(date +%s.%N | cut -c1-12) $1" >>~/t/opened.txt
X
chmod +x ~/t/say.sh'
    grove startup
    for one in now:0 five:5 ten:10 off:0 long:40; do
        g "page.add(lambda: app_module.importlib.import_module('kinobu.apps.startup').add_line('t ${one%:*}', '~/t/say.sh ${one%:*}'))" >/dev/null
        [[ ${one#*:} == 0 ]] || g "(row('t-${one%:*}').wait.set_value(${one#*:}), row('t-${one%:*}').save_wait())" >/dev/null
    done
    g "row('t-off').switch.set_active(False)" >/dev/null
    is "what the page says" "$(g "sorted(r.get_subtitle() for p, r in page.rows.items() if p.stem.startswith('t-'))")" "Apagada.*10 segundos.*40 segundos.*5 segundos.*Se abre al iniciar"
    shut
    relogin
    sleep 14
    session 'gnome-session-quit --logout --no-prompt' || true       # with the long one still waiting
    sleep 32
    is "five and ten seconds after the rest, and one that is off" \
        "$(session "awk 'NR == 1 {first = \$1} {printf \"%s %.0f \", \$2, \$1 - first}' ~/t/opened.txt")" "^now 0 five 5 ten 10 $"
    is "nothing is left waiting after a logout" "$(session 'pgrep -af "sleep 40" | grep -v pgrep' || echo nothing)" "^nothing$"
    clean
    relogin
    sleep 8
}

settings() {
    local calc=org.gnome.Calculator
    clean
    session "cd ~/kinobu/src; python3 -c '
from kinobu.apps import startup as s
from gi.repository import GioUnix
e = s.add_app(GioUnix.DesktopAppInfo.new(\"$calc.desktop\")); e.runs(s.Command(e.command.words, \"\", 7))'"
    is "added, with a wait" "$(ours)" "Calculator', True, 7, False"
    grove startup
    session "(LANGUAGE=en LANG=C.UTF-8 setsid gnome-control-center applications $calc >/dev/null 2>&1 &); sleep 4"
    keys 'Alt_L s' 'Alt_L s' space       # Search, Autostart
    is "off in GNOME's Settings, which take the file away" "$(ours)" '^\[\]'
    is "and Grove, open, does not show it any more" "$(g "[p.stem for p in page.rows if 'Calc' in p.stem]")" '^\[\]'
    keys space
    is "on again, a link" "$(ours)" "Calculator', True, 0, True"
    is "and Grove shows it" "$(g "row('$calc').get_subtitle()")" "Se abre al iniciar"
    session 'pkill -x gnome-control-c; sleep 0.5'
    g "row('$calc').switch.set_active(False)" >/dev/null
    is "off in Grove, a file in place of the link" "$(ours)" "Calculator', False, 0, False"
    is "and the app's launcher is as it was" "$(session "dpkg -V gnome-calculator; grep -c Autostart /usr/share/applications/$calc.desktop")" "^0$"
    session "(LANGUAGE=en LANG=C.UTF-8 setsid gnome-control-center applications $calc >/dev/null 2>&1 &); sleep 4"
    keys 'Alt_L s' 'Alt_L s' space
    is "it was off in GNOME's Settings too: pressed there, it is on" "$(ours)" "Calculator', True"
    session 'pkill -x gnome-control-c'
    shut
    clean
}

touchpad() {
    grove touchpad
    is "without one" "$(g "(page.get_child() is page.none, page.none.get_title())")" "True, 'No se ha detectado"
    vm ssh 'cat > ~/t/touchpad.py' <"$HERE/touchpad.py"
    root 'systemd-run -q --unit=kinobu-test-pad python3 /home/tester/t/touchpad.py 12'
    sleep 5
    is "plugged in, with the window open" "$(g "(page.get_child() is page.view, page.rows['3-up'][0].get_selected_item().get_string())")" "True, '"
    sleep 12
    is "and taken out" "$(g "page.get_child() is page.none")" "True"
    shut
}

camera() {
    looked() { session "for pid in \$(pgrep -f '[d]riven.py'); do ls -l /proc/\$pid/fd; done | grep -c video10 || true"; }
    grove notices
    is "in Notices, the camera" "$(looked)" "^0$"
    g "win.show_section('face')" >/dev/null; sleep 3
    is "in Face unlock" "$(looked) $(g "(page.pages.get_visible_child_name(), page.picture.get_paintable() is not None)")" "^[1-9][0-9]* \('face', True"
    g "win.show_section('notices')" >/dev/null; sleep 1
    is "another section" "$(looked)" "^0$"
    g "win.show_section('face')" >/dev/null; sleep 3
    is "back" "$(looked)" "^[1-9]"
    session '(setsid gnome-calculator >/dev/null 2>&1 &); sleep 3'
    is "another window in front" "$(looked)" "^0$"
    session 'pkill -x gnome-calculato; sleep 3'
    is "back in it" "$(looked)" "^[1-9]"
    shell 'Main.screenShield.lock(true); 1' >/dev/null; sleep 3
    is "the screen locked" "$(looked)" "^0$"
    root 'loginctl unlock-sessions'; sleep 4
    is "unlocked" "$(looked)" "^[1-9]"
    shut
    is "closed" "$(session 'pgrep -fc "[d]riven.py"' || true)" "^0$"
}

use() {
    clean
    grove
    is "it opens on Look, with the keyboard in the column" "$(g "(win.split.get_content().get_tag(), [*win.sections], type(win.get_focus()).__name__)")" "^\('look', \['look'\], '"
    is "its size" "$(g "(win.get_width(), win.is_narrow, win.split.get_collapsed())")" "^\([0-9]+, "
    keys Down Down
    is "two arrows down, in the column" "$(g "(win.split.get_content().get_tag(), type(win.get_focus()).__name__)")" "startup', 'ListBoxRow"
    g "win.show_section('startup')" >/dev/null; g "page.list.get_first_child().grab_focus()" >/dev/null
    g "app_module.importlib.import_module('kinobu.apps.startup_page').AppDialog(page).present(page)" >/dev/null; sleep 0.6
    keys c a l c u Return
    sleep 0.5
    is "looked for and chosen with the keyboard" "$(ours) $(g "(win.get_visible_dialog(), row('org.gnome.Calculator').get_expanded())")" "Calculator', True, 0, False.*\(None, True\)"
    g "row('org.gnome.Calculator').out.emit('clicked')" >/dev/null; sleep 0.5
    is "taken out, to the trash" "$(ours) $(session 'gio trash --list | grep -c Calculator')" "^\[\] [1-9]"
    for width in 1100 700 440 1100; do
        g "(win.unmaximize(), win.set_default_size($width, 700))" >/dev/null; sleep 0.8
        echo "     $width: $(g "(win.get_width(), 'tabs below' if win.is_narrow else 'tabs above', 'one at a time' if win.split.get_collapsed() else 'both')")"
    done
    g "win.show_section('look')" >/dev/null; sleep 1
    g "next(c for c in page.theme_cards if c.theme['id'] == 'nord').button.emit('clicked')" >/dev/null
    g "GLib.idle_add(win.close) and None" >/dev/null; sleep 6
    is "closed while a theme is put on, that ends" "$(session 'python3 -I -X utf8 ~/kinobu/src/kinobu/run.py theme current; pgrep -fc "[d]riven.py"' | tr '\n' ' ')" "ord.* 0 $"
    session 'python3 -I -X utf8 ~/kinobu/src/kinobu/run.py theme set kinobu >/dev/null 2>&1; grep -aE "Traceback|CRITICAL|Error" ~/t/grove.log | sort -u' || true
    clean
}

quick() {
    local app
    for app in "grove look" "grove touchpad" "grove startup" "grove"; do
        # shellcheck disable=SC2086  # an app and its words
        set -- $app
        for _ in 1 2 3; do session "QUICK=$1 timeout 20 python3 -X utf8 ~/kinobu/tests/vm/driven.py ${2:-} 2>/dev/null"; done | sort | sed -n 2p
    done
}

parts=("$@")
[[ ${#parts[@]} -gt 0 ]] || parts=(use settings touchpad quick login)
for part in "${parts[@]}"; do echo "== $part"; "$part"; done
echo "== end"
