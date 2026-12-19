# A scene for tests/desktop/shots.sh: Trail, dark and light, with the shortcuts of this tree: its top and its end.
# shellcheck shell=bash disable=SC2154  # start, stop, shot and $KINOBU come from shots.sh
cd "$KINOBU" || exit 1
export KINOBU_PREFIX="$HOME/prefix"
mkdir -p "$KINOBU_PREFIX/share/kinobu/data"
PYTHONPATH=src python3 -c 'from kinobu.blocks.shortcuts import cheat_sheet; print(cheat_sheet(), end="")' \
    > "$KINOBU_PREFIX/share/kinobu/data/shortcuts.tsv"
for mode in dark light; do
    gsettings set org.gnome.desktop.interface color-scheme "$([[ $mode == dark ]] && echo prefer-dark || echo default)"
    start python3 -I -X utf8 src/kinobu/run.py keys; sleep 4; shot "trail-$mode"; stop
done
