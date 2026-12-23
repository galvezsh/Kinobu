#!/bin/bash
# Kinobu's windows opened for real with no screen: GTK draws them for its own server (Broadway, which Ubuntu has with GTK),
# in a session, a home and a settings database of nobody's. Run by tests/unit/test_windows.py. Usage: windows.sh SCRIPT ARGS…
set -u
# Guard: never against a real home (see themes-apply.sh)
if [[ ${KINOBU_TEST_HOME:-} != "$HOME" || -z ${XDG_CONFIG_HOME:-} || $XDG_CONFIG_HOME != "$HOME"/* ]]; then
    echo "Run it through tests/run: it needs a fake home of its own" >&2
    exit 1
fi
cd "$(dirname "$0")/../.." || exit 1
gtk4-broadwayd --unixsocket "$XDG_RUNTIME_DIR/http" :1 >"$HOME/broadway.log" 2>&1 &
server=$!
for _ in $(seq 1 100); do [[ -S $XDG_RUNTIME_DIR/broadway2.socket ]] && break; sleep 0.02; done
export GDK_BACKEND=broadway BROADWAY_DISPLAY=:1
python3 -X utf8 "$@"
code=$?
kill "$server"
exit "$code"
