#!/usr/bin/env bash
# Face unlock in the test VM (specs/face/, T3 and T4), with a pretend infrared camera (v4l2loopback) that shows
# portraits of the public domain. The VM is on, with Kinobu's desktop open by itself.
#
#   face.sh camera            the camera: package, module and the first portrait (then install Kinobu: it finds it)
#   face.sh show collins|armstrong|nobody    who is in front of it
#   face.sh unlock [password]  lock, press a key and say how long it takes to open (with the password typed at once)
#   face.sh checks            everything of T3, with the face of "collins" added and kinobu-face installed
#   face.sh root CMD          CMD in the VM as root
set -Eeuo pipefail

VM=$(cd "$(dirname "$0")" && pwd)/vm.sh
# shellcheck source=/dev/null
source "${KINOBU_VM_DIR:-$HOME/VMs/Kinobu-test}/private.env"
VIRSH=(env LC_ALL=C virsh -q -c qemu:///system)
COLLINS=https://raw.githubusercontent.com/scikit-image/scikit-image/v0.22.0/skimage/data/astronaut.png
ARMSTRONG=https://upload.wikimedia.org/wikipedia/commons/0/0d/Neil_Armstrong_pose.jpg

vm() { bash "$VM" ssh "$@"; }
root() { printf '%s\n%s\n' "$KINOBU_VM_PASSWORD" "$1" | vm "sudo -S -p '' bash -s"; }
key() { "${VIRSH[@]}" send-key kinobu-test "$@"; }
password() {
    local i c
    for ((i = 0; i < ${#KINOBU_VM_PASSWORD}; i++)); do
        c=${KINOBU_VM_PASSWORD:i:1}
        key "KEY_${c^^}"
        sleep 0.05
    done
    key KEY_ENTER
}
seat() { vm "loginctl list-sessions --no-legend | awk '\$4 == \"seat0\" {print \$1; exit}'"; }
locked() { vm "loginctl show-session $1 -p LockedHint --value"; }
asked() { root "journalctl -b --no-pager --since '-$1s' | grep -c pam_howdy || true"; }

camera() {
    root "set -e; export DEBIAN_FRONTEND=noninteractive
        apt-get install -y --no-install-recommends v4l2loopback-dkms ffmpeg linux-headers-\$(uname -r) >/dev/null
        modprobe v4l2loopback video_nr=10 card_label='Test IR Camera' exclusive_caps=0
        mkdir -p /opt/faces /dev/v4l/by-path && cd /opt/faces
        curl -fsSL -o collins.src $COLLINS && curl -fsSL -A kinobu-test -o armstrong.src $ARMSTRONG
        ffmpeg -loglevel error -y -i collins.src -vf 'crop=300:300:80:0,scale=640:640,crop=640:480:0:20,format=gray' collins.png
        ffmpeg -loglevel error -y -i armstrong.src -vf 'crop=iw*0.6:iw*0.45:iw*0.2:ih*0.05,scale=640:480,format=gray' armstrong.png
        ffmpeg -loglevel error -y -f lavfi -i 'testsrc=size=640x480,format=gray' -frames:v 1 nobody.png
        ln -sf ../../video10 /dev/v4l/by-path/kinobu-test-video-index0"
    show collins
}

show() {
    root "systemctl stop kinobu-test-camera 2>/dev/null; systemctl reset-failed kinobu-test-camera 2>/dev/null
        systemd-run -q --unit=kinobu-test-camera ffmpeg -loglevel error -re -loop 1 -i /opt/faces/$1.png \
            -vf format=gray -r 15 -f v4l2 /dev/video10
        sleep 2; systemctl is-active kinobu-test-camera"
}

unlock() {
    local session start
    session=$(seat)
    vm "loginctl lock-session $session"
    sleep 3
    [[ $(locked "$session") == yes ]] || { echo "it did not lock"; return 1; }
    key KEY_SPACE
    start=$(date +%s%N)
    if [[ ${1:-} == password ]]; then sleep 0.6; password; fi
    for _ in $(seq 1 30); do
        if [[ $(locked "$session") == no ]]; then
            echo "open in $((($(date +%s%N) - start) / 1000000)) ms"
            return 0
        fi
        sleep 0.3
    done
    echo "still locked"
    [[ ${1:-} == password ]] || { password; sleep 3; echo "with the password typed then: locked=$(locked "$session")"; }
}

# One piece missing at a time: the password has to open it
broken() {
    local what=$1 out=$2 back=$3
    root "$out"
    echo "$what: $(unlock password)"
    root "$back"
}

checks() {
    local lib=/usr/lib/security/howdy config=/etc/howdy/config.ini
    show collins >/dev/null; echo "the right face: $(unlock)"
    show armstrong >/dev/null; echo "another face: $(unlock)"; echo "another face, password at once: $(unlock password)"
    show nobody >/dev/null; echo "nobody, password at once: $(unlock password)"
    show collins >/dev/null; sleep 5
    root "true"; echo "sudo: pam_howdy asked $(asked 3) times"
    broken "without the gate" "mv /usr/lib/kinobu-face/gate /root/" "mv /root/gate /usr/lib/kinobu-face/"
    broken "without pam_howdy.so" "mv $lib/pam_howdy.so /root/" "mv /root/pam_howdy.so $lib/"
    broken "without dlib" "mv $lib/dlib /root/" "mv /root/dlib $lib/"
    broken "without the camera" "systemctl stop kinobu-test-camera; sleep 1; modprobe -r v4l2loopback" \
        "modprobe v4l2loopback video_nr=10 card_label='Test IR Camera' exclusive_caps=0
         ln -sf ../../video10 /dev/v4l/by-path/kinobu-test-video-index0"
    show collins >/dev/null
    broken "with no camera set" "cp $config /root/; sed -i 's/^device_path.*/device_path = none/' $config" \
        "cp /root/config.ini $config"
    echo "the right face again: $(unlock)"
}

case ${1:-} in
    camera) camera ;;
    show) show "$2" ;;
    unlock) unlock "${2:-}" ;;
    checks) checks ;;
    root) root "$2" ;;
    *) sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
