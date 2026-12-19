#!/usr/bin/env bash
# Willow against a real GNOME, in the test VM (specs/rebuild/testing.md §5), with Kinobu installed in it.
#
#   willow.sh account          a pretend account in GNOME (a CalDAV server of the VM's own), after each restart
#   willow.sh calendar         made, read, changed and undone in it and in this computer's calendar
#   willow.sh notices MINUTES  one of each in so many minutes; then restart the VM and run `willow.sh came`
#   willow.sh came             waits for the notices, and says which came
#   willow.sh here             this working tree in the place of the Kinobu installed there, and the VM started again
#   willow.sh windows          Willow's tools for the windows and the text, as the model calls them: as `door`
#   willow.sh files            found and read in its home, with GNOME's own index
#   willow.sh changes          moved, renamed and thrown away in it, with the real trash and another disk
#   willow.sh projects         opened in a real terminal, with a made-up Claude Code
#   willow.sh door             the extension's door with real windows: after `here`, with GNOME in --unsafe-mode (lock.sh prepare)
set -Eeuo pipefail
here=$(cd "$(dirname "$0")" && pwd)
vm() { bash "$here/vm.sh" "$@"; }
session='export XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus LANG=es_ES.UTF-8'
inside() { vm ssh "$session; $1"; }

# As root in the VM
root() {
    # shellcheck source=/dev/null
    (source "${KINOBU_VM_DIR:-$HOME/VMs/Kinobu-test}/private.env" && printf '%s\n%s\n' "$KINOBU_VM_PASSWORD" "$1") \
        | vm ssh "sudo -S -p '' bash -s"
}

here() {
    vm push >/dev/null
    root 'cd /usr/local/share
          rsync -a --delete /home/*/kinobu/src/ kinobu/current/src/ && rsync -a /home/*/kinobu/files/ kinobu/current/files/
          rsync -a --delete /home/*/kinobu/files/extension/shell@kinobu.os/ gnome-shell/extensions/shell@kinobu.os/
          chown -R root:root kinobu/current/ gnome-shell/extensions/shell@kinobu.os'
    local before; before=$(vm ssh cat /proc/sys/kernel/random/boot_id)
    inside 'gsettings set org.gnome.shell disable-user-extensions false'      # GNOME turns them all off when it has gone down
    # Without the pretend account, whose password asks for the keyring in front of everything, nor reports of an earlier fall
    vm ssh 'rm -f ~/.config/goa-1.0/accounts.conf ~/.local/share/keyrings/*'
    root 'rm -f /var/crash/*; sync; nohup systemctl reboot >/dev/null 2>&1 &' || true
    until [[ $(timeout 5 bash "$here/vm.sh" ssh cat /proc/sys/kernel/random/boot_id 2>/dev/null || echo "$before") != "$before" ]]; do sleep 1; done
    until inside 'gdbus wait --session --timeout 60 os.kinobu.Shell' 2>/dev/null; do sleep 1; done
    # What opens by itself with the session
    vm ssh 'pkill -x geary; pkill -f "[g]nome-initial-setup"; pkill -f "[r]un.py"; true'
}

account() {
    root 'apt-get install -y -q gir1.2-ecal-2.0 radicale; systemctl disable --now radicale' >/dev/null 2>&1
    vm push >/dev/null
    inside 'bash -s' <<'VM'
mkdir -p ~/rad && printf 'ana:pretend\n' >~/rad/users
printf '[server]\nhosts = 127.0.0.1:5232\n[auth]\ntype = htpasswd\nhtpasswd_filename = %s/rad/users\nhtpasswd_encryption = plain\n[storage]\nfilesystem_folder = %s/rad/data\n' \
    "$HOME" "$HOME" >~/rad/conf
systemctl --user --quiet is-active rad || systemd-run --user --quiet --unit=rad radicale --config ~/rad/conf
until curl -s -o /dev/null http://127.0.0.1:5232/; do sleep 0.2; done
for name in work family; do
    curl -s -o /dev/null -u ana:pretend -X MKCALENDAR "http://127.0.0.1:5232/ana/$name/" -H 'Content-Type: application/xml' \
        -d "<?xml version='1.0'?><C:mkcalendar xmlns:D='DAV:' xmlns:C='urn:ietf:params:xml:ns:caldav'><D:set><D:prop><D:displayname>$name</D:displayname><C:supported-calendar-component-set><C:comp name='VEVENT'/></C:supported-calendar-component-set></D:prop></D:set></C:mkcalendar>"
done
# A session that opens by itself leaves the keyring locked: another one, empty, and who keeps the accounts looks at it again
rm -f ~/.local/share/keyrings/*
systemctl --user restart gnome-keyring-daemon
pkill -x goa-daemon || true
until busctl --user status org.freedesktop.secrets >/dev/null 2>&1; do sleep 0.2; done
python3 - <<'PY'
from gi.repository import Gio, GLib
bus = Gio.bus_get_sync(Gio.BusType.SESSION)
def call(name, path, what, method, args):
    """One order on the bus."""
    return bus.call_sync(name, path, what, method, args, None, 0, 60000, None).unpack()
secrets, home = "org.freedesktop.secrets", "/org/freedesktop/secrets"
session = call(secrets, home, "org.freedesktop.Secret.Service", "OpenSession", GLib.Variant("(sv)", ("plain", GLib.Variant("s", ""))))[1]
call(secrets, home, "org.gnome.keyring.InternalUnsupportedGuiltRiddenInterface", "CreateWithMasterPassword", GLib.Variant("(a{sv}(oayays))", (
    {"org.freedesktop.Secret.Collection.Label": GLib.Variant("s", "Login")}, (session, b"", b"pretend", "text/plain"))))
call(secrets, home, "org.freedesktop.Secret.Service", "SetAlias", GLib.Variant("(so)", ("default", f"{home}/collection/Login")))
for path in call("org.gnome.OnlineAccounts", "/org/gnome/OnlineAccounts", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects", None)[0]:
    if "/Accounts/" in path:                   # that of before has lost its password with the restart
        call("org.gnome.OnlineAccounts", path, "org.gnome.OnlineAccounts.Account", "Remove", None)
place = "http://127.0.0.1:5232/ana/"
call("org.gnome.OnlineAccounts", "/org/gnome/OnlineAccounts/Manager", "org.gnome.OnlineAccounts.Manager", "AddAccount", GLib.Variant("(sssa{sv}a{ss})", (
        "webdav", "ana", "ana@example.org", {"password": GLib.Variant("s", "pretend")}, {"Uri": place, "CalDavUri": place, "CalendarEnabled": "true",
        "ContactsEnabled": "false", "FilesEnabled": "false", "AcceptSslErrors": "false"})))
PY
python3 ~/kinobu/tests/vm/willow_calendar.py connected
VM
}

came() {
    # "Do not disturb" hides them, and the log on the bus is what counts
    # shellcheck disable=SC2016  # it is the VM that reads it
    inside 'gsettings set org.gnome.desktop.notifications show-banners true
            timeout 400 dbus-monitor --session "type=method_call,member=AddNotification" "type=method_call,member=Notify" >/tmp/notices.log 2>/dev/null &
            until grep -aq "Local notice" /tmp/notices.log && grep -aq "Account notice" /tmp/notices.log; do kill -0 $! || break; sleep 1; done
            kill $! 2>/dev/null; for one in Local Account; do grep -aq "$one notice" /tmp/notices.log && echo "ok   $one" || echo "FAIL $one"; done'
}

case ${1:-} in
    account) account ;;
    calendar) vm push >/dev/null; inside "python3 ~/kinobu/tests/vm/willow_calendar.py calendar" ;;
    notices) vm push >/dev/null; inside "python3 ~/kinobu/tests/vm/willow_calendar.py notices ${2:?MINUTES}" ;;
    came) came ;;
    here) here ;;
    windows) vm push >/dev/null; inside "python3 ~/kinobu/tests/vm/willow_windows.py" ;;
    projects) vm push >/dev/null; inside "python3 ~/kinobu/tests/vm/willow_projects.py" ;;
    files) vm push >/dev/null; inside "python3 ~/kinobu/tests/vm/willow_files.py" ;;
    changes) vm push >/dev/null
             # two more disks, which are the tester's: one like a USB stick, and one where GNOME has no trash
             root 'umount /media/otro /media/sin 2>/dev/null; mkdir -p /media/otro /media/sin
                   truncate -s 64M /var/tmp/usb.img; mkfs.vfat /var/tmp/usb.img >/dev/null; mount -o loop,uid=1000 /var/tmp/usb.img /media/otro
                   mount -t tmpfs -o uid=1000,mode=755 tmpfs /media/sin'
             inside "python3 ~/kinobu/tests/vm/willow_changes.py" ;;
    door) vm push >/dev/null; inside "python3 ~/kinobu/tests/vm/willow_door.py" ;;
    *) sed -n '2,14s/^# \{0,1\}//p' "$0"; exit 2 ;;
esac
