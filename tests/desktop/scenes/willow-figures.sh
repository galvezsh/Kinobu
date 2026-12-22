# A scene for tests/desktop/shots.sh: how quick and how light Willow is (willow_figures.py). The figures are in OUT_DIR/figures.txt.
# shellcheck shell=bash disable=SC2154  # js, $out and $KINOBU come from shots.sh
cd "$KINOBU" || exit 1
gnome-extensions enable shell@kinobu.os
FAKES=$(mktemp -d "$HOME/fakes.XXXX"); export FAKES PATH="$FAKES:$PATH"
python3 tests/desktop/willow_figures.py fakes "$FAKES"
sleep 3
js 'Main.overview.hide()' >/dev/null
python3 tests/desktop/willow_figures.py >"$out/figures.txt" 2>&1
