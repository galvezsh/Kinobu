#!/bin/bash
# Kinobu's windows opened for real with no screen: GTK draws them for its own server (Broadway, which Ubuntu has with GTK),
# in a session, a home and a settings database of nobody's. Run by tests/unit/test_windows.py. Usage: windows.sh SCRIPT CASE[,CASE…] ARGS…
# (several cases are at the same time, each with a server of its own: only one window of each has the keyboard)
set -u
# Guard: never against a real home (see themes-apply.sh)
if [[ ${KINOBU_TEST_HOME:-} != "$HOME" || -z ${XDG_CONFIG_HOME:-} || $XDG_CONFIG_HOME != "$HOME"/* ]]; then
    echo "Run it through tests/run: it needs a fake home of its own" >&2
    exit 1
fi
cd "$(dirname "$0")/../.." || exit 1
script=$1 cases=${2//,/ }
shift 2

one() {     # NUMBER CASE ARGS…
    local number=$1 server code
    shift
    gtk4-broadwayd --unixsocket "$XDG_RUNTIME_DIR/http$number" ":$number" >"$HOME/broadway$number.log" 2>&1 &
    server=$!
    for _ in $(seq 1 100); do [[ -S $XDG_RUNTIME_DIR/broadway$((number + 1)).socket ]] && break; sleep 0.02; done
    GDK_BACKEND=broadway BROADWAY_DISPLAY=":$number" python3 -X utf8 "$script" "$@"
    code=$?
    kill "$server"
    return "$code"
}

number=0 pids=() failed=0
for case in $cases; do
    number=$((number + 1))
    one "$number" "$case" "$@" >"$HOME/$number.out" 2>&1 &
    pids+=($!)
done
for number in "${!pids[@]}"; do
    wait "${pids[$number]}" || failed=1
    cat "$HOME/$((number + 1)).out"
done
exit "$failed"
