#!/usr/bin/env bash
# The test VM (specs/rebuild/testing.md §5): a fresh Ubuntu Desktop in system libvirt, installed
# unattended from Ubuntu's own image. Its files (disks, image, key, password) live in
# $KINOBU_VM_DIR, outside the repository. Snapshots are qcow2 overlays: clean.qcow2 ← NAME.qcow2
# ← run.qcow2, the disk the VM uses (libvirt cannot snapshot a UEFI VM internally).
#
#   vm.sh create [LOCALE KEYBOARD]   install Ubuntu (es_ES.UTF-8 es by default), snapshot "clean"
#   vm.sh start | off | ip | state
#   vm.sh snap NAME | revert NAME    (VM off) keep the disk as NAME | go back to NAME
#   vm.sh ssh [CMD]                  as the test user
#   vm.sh push [REF]                 this working tree, or the commit REF, to ~/kinobu in the VM (no git, no
#                                    CONTEXT.md); KINOBU_VM_VERSION=X.Y.Z makes the copy say it is that version
#   vm.sh session CMD                CMD in the user's GNOME session, answered by answer.py
#   vm.sh shot FILE.png              a screenshot of the VM's screen
set -Eeuo pipefail

NAME=kinobu-test
DIR=${KINOBU_VM_DIR:-$HOME/VMs/Kinobu-test}
ISO=$DIR/ubuntu-26.04.1-desktop-amd64.iso
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../.." && pwd)
VIRSH=(env LC_ALL=C virsh -q -c qemu:///system)
SSH_OPTS=(-i "$DIR/id_ed25519" -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR
          -o ConnectTimeout=5)

die() { echo "vm.sh: $*" >&2; exit 1; }
room() {
    # The disks grow as they are filled, in the folder of whoever has the VM: never until it is full
    local free
    free=$(df --output=avail -BG "$DIR" | tail -1 | tr -dc 0-9)
    ((free >= $1)) || die "only $free GB free for the VM, and it needs $1: take out a snapshot that is of no use"
}
state() { "${VIRSH[@]}" domstate "$NAME" 2>/dev/null || echo "missing"; }

credentials() {
    # A test user and a random password, made once and kept in the VM's folder
    if [[ ! -f $DIR/private.env ]]; then
        umask 077
        printf 'KINOBU_VM_USER=tester\nKINOBU_VM_PASSWORD=%s\n' "$(openssl rand -hex 12)" >"$DIR/private.env"
    fi
    if [[ ! -f $DIR/id_ed25519 ]]; then
        ssh-keygen -q -t ed25519 -N "" -C "kinobu-test" -f "$DIR/id_ed25519"
    fi
    # shellcheck source=/dev/null
    source "$DIR/private.env"
    export KINOBU_VM_USER KINOBU_VM_PASSWORD
}

ip() {
    "${VIRSH[@]}" domifaddr "$NAME" --source lease 2>/dev/null | awk '/ipv4/ {sub("/.*", "", $4); print $4; exit}'
}

wait_off() {
    local limit=$1 start=$SECONDS
    while [[ $(state) != "shut off" ]]; do
        ((SECONDS - start < limit)) || die "still running after ${limit}s"
        sleep 10
    done
}

wait_ssh() {
    local start=$SECONDS address
    while ((SECONDS - start < 600)); do
        address=$(ip)
        if [[ -n $address ]] && ssh "${SSH_OPTS[@]}" "$KINOBU_VM_USER@$address" true 2>/dev/null; then
            return 0
        fi
        sleep 5
    done
    die "no ssh after 600s"
}

overlay() {
    # A new run.qcow2 on top of $1.qcow2
    rm -f "$DIR/run.qcow2"
    # -u: the base is libvirt's (root's) and cannot be opened here; its format and size are known
    qemu-img create -q -f qcow2 -u -b "$DIR/$1.qcow2" -F qcow2 "$DIR/run.qcow2" 60G
}

remote() {
    local address
    address=$(ip)
    [[ -n $address ]] || die "the VM has no address (is it running?)"
    # shellcheck disable=SC2029  # the address is the client's; the command runs in the VM as given
    ssh "${SSH_OPTS[@]}" "$KINOBU_VM_USER@$address" "$@"
}

create() {
    local locale=${1:-es_ES.UTF-8} keyboard=${2:-es} seed
    [[ $(state) == missing ]] || die "$NAME already exists"
    [[ -f $ISO ]] || die "no image at $ISO"
    room 25
    (cd "$DIR" && grep " \*$(basename "$ISO")\$" SHA256SUMS | sha256sum -c --quiet -) || die "the image does not match SHA256SUMS"
    credentials
    # Files a VM used belong to libvirt until removed: make them anew
    rm -f "$DIR/seed.iso" "$DIR/vmlinuz" "$DIR/initrd" "$DIR/run.qcow2"
    seed=$(mktemp -d)
    python3 -I - "$HERE/user-data.yaml" "$seed/user-data" "$locale" "$keyboard" "$KINOBU_VM_USER" \
        "$(openssl passwd -6 "$KINOBU_VM_PASSWORD")" "$(cat "$DIR/id_ed25519.pub")" <<'EOF'
import sys
template, out, locale, keyboard, user, hashed, key = sys.argv[1:]
text = open(template).read()
for mark, value in (("LOCALE", locale), ("KEYBOARD", keyboard), ("USER", user), ("PASSWORD_HASH", hashed),
                    ("SSH_KEY", key)):
    text = text.replace(f"@{mark}@", value)
open(out, "w").write(text)
EOF
    printf 'instance-id: kinobu-test\nlocal-hostname: kinobu-test\n' >"$seed/meta-data"
    xorriso -as mkisofs -quiet -o "$DIR/seed.iso" -V CIDATA -J -r "$seed/user-data" "$seed/meta-data"
    rm -rf "$seed"
    rm -f "$DIR/run.qcow2"
    # The image's own kernel, started directly so it gets "autoinstall" (install phase only);
    # the discs on SATA: the live system's start-up finds no medium on IDE
    xorriso -osirrox on -indev "$ISO" -extract /casper/vmlinuz "$DIR/vmlinuz" -extract /casper/initrd "$DIR/initrd" \
        >/dev/null 2>&1
    chmod 644 "$DIR/vmlinuz" "$DIR/initrd"
    # disk_size: its 60 GB are the most that it can come to, and room() has looked at what there is
    virt-install --connect qemu:///system --name "$NAME" --osinfo ubuntu24.04 --machine q35 --check disk_size=off \
        --memory 8192 --vcpus 4 --cpu host-passthrough \
        --boot uefi,firmware.feature0.name=secure-boot,firmware.feature0.enabled=no \
        --disk "path=$DIR/run.qcow2,size=60,format=qcow2,bus=virtio" \
        --disk "path=$ISO,device=cdrom,bus=sata,readonly=on" \
        --disk "path=$DIR/seed.iso,device=cdrom,bus=sata,readonly=on" \
        --install "kernel=$DIR/vmlinuz,initrd=$DIR/initrd,kernel_args=autoinstall ds=nocloud --- quiet splash,kernel_args_overwrite=yes" \
        --network network=default,model=virtio --graphics spice --video virtio \
        --noautoconsole --noreboot
    echo "Installing (about 15-30 minutes)..."
    wait_off 5400
    # Boot the installed system once: the first start finishes the setup and logs the user in
    for target in $("${VIRSH[@]}" domblklist "$NAME" --details | awk '$2 == "cdrom" {print $3}'); do
        "${VIRSH[@]}" change-media "$NAME" "$target" --eject --config >/dev/null 2>&1 || true
    done
    "${VIRSH[@]}" start "$NAME" >/dev/null
    wait_ssh
    sleep 60
    remote "loginctl list-sessions --no-legend; test -S /run/user/\$(id -u)/bus && echo session-bus-ok"
    "${VIRSH[@]}" shutdown "$NAME" >/dev/null
    wait_off 300
    mv "$DIR/run.qcow2" "$DIR/clean.qcow2"
    overlay clean
    echo "Snapshot: clean"
}

session() {
    credentials
    local uid
    uid=$(remote "id -u")
    python3 -I "$HERE/answer.py" "${KINOBU_VM_LOG:-$DIR/last-run.log}" -- \
        ssh -tt "${SSH_OPTS[@]}" "$KINOBU_VM_USER@$(ip)" \
        "export XDG_RUNTIME_DIR=/run/user/$uid DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$uid/bus \
         WAYLAND_DISPLAY=wayland-0 XDG_CURRENT_DESKTOP=ubuntu:GNOME XDG_SESSION_TYPE=wayland \
         XDG_SESSION_DESKTOP=ubuntu DESKTOP_SESSION=ubuntu; cd ~ && $*"
}

case ${1:-} in
    create) shift; create "$@" ;;
    start) room 12; "${VIRSH[@]}" start "$NAME" >/dev/null; credentials; wait_ssh; ip ;;
    off) "${VIRSH[@]}" shutdown "$NAME" >/dev/null || true; wait_off 300 ;;
    ip) ip ;;
    state) state ;;
    snap)
        [[ -n ${2:-} && $2 != run ]] || die "snap NAME"
        [[ $(state) != running ]] || die "turn it off first"
        # The disk in use is an overlay of the last snapshot: the same name again would replace its own base
        [[ ! -e $DIR/$2.qcow2 ]] || die "there is a snapshot $2 already: give it another name"
        mv "$DIR/run.qcow2" "$DIR/$2.qcow2"
        overlay "$2"
        ;;
    revert)
        [[ -f $DIR/${2:-}.qcow2 ]] || die "no snapshot ${2:-}"
        [[ $(state) != running ]] || "${VIRSH[@]}" destroy "$NAME" >/dev/null
        overlay "$2"
        ;;
    ssh) shift; credentials; remote "$@" ;;
    push)
        credentials
        if [[ -n ${2:-} ]]; then
            git -C "$REPO" rev-parse -q --verify "$2^{commit}" >/dev/null || die "no commit $2"
            git -C "$REPO" archive --format=tar "$2" | remote "rm -rf kinobu && mkdir kinobu && tar -x -C kinobu"
        else
            rsync -a --delete -e "ssh ${SSH_OPTS[*]}" --exclude .git --exclude CONTEXT.md --exclude __pycache__ \
                --exclude dist --exclude drafts "$REPO/" "$KINOBU_VM_USER@$(ip):kinobu/"
        fi
        if [[ -n ${KINOBU_VM_VERSION:-} ]]; then
            [[ $KINOBU_VM_VERSION =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "KINOBU_VM_VERSION=X.Y.Z"
            remote "sed -i 's/^VERSION = .*/VERSION = \"$KINOBU_VM_VERSION\"/' kinobu/src/kinobu/__init__.py"
        fi
        ;;
    session) shift; session "$@" ;;
    shot)
        "${VIRSH[@]}" screenshot "$NAME" "$2.ppm" >/dev/null
        python3 -I -c 'import sys, gi; gi.require_version("GdkPixbuf", "2.0"); from gi.repository import GdkPixbuf
GdkPixbuf.Pixbuf.new_from_file(sys.argv[1]).savev(sys.argv[2], "png", [], [])' "$2.ppm" "$2"
        rm -f "$2.ppm"
        ;;
    *) sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
