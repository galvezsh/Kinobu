# A scene for tests/desktop/shots.sh: what the extension does for Willow with the text of the person, in what goes wrong: an app that is
# busy, a keyboard with no Latin letters, cells and a password in the clipboard, an enormous text, a settings file that is a link,
# a sheet of colours that is broken. Each line of OUT_DIR/hands.txt begins with ok or BAD. KINOBU_HANDS: only some of files, copies, busy.
# shellcheck shell=bash disable=SC2154  # start, js, $out and $KINOBU come from shots.sh
cd "$KINOBU" || exit 1
kept="$HOME/dotfiles" config="$XDG_CONFIG_HOME/kinobu"
mkdir -p "$kept" "$config" "$XDG_DATA_HOME/kinobu"
echo '{"off": []}' >"$kept/echo.json"
ln -s "$kept/echo.json" "$config/echo.json"
gnome-extensions enable shell@kinobu.os
PYTHONPATH=src timeout 150 python3 tests/desktop/hands.py "$out" >"$out/hands.txt" 2>&1
