# A scene for tests/desktop/shots.sh: Sprout's page of what is hard to find, dark and light, on a computer whose battery
# can rest and on one that cannot (or has none).
# shellcheck shell=bash disable=SC2154  # start, stop, shot and $KINOBU come from shots.sh
cd "$KINOBU" || exit 1
cat > ~/page.py <<'PY'
"""Sprout opened on one of its pages: page.py REPOSITORY PAGE yes|no (the battery can rest)."""
import sys

sys.path.insert(0, sys.argv[1] + "/src")
from gi.repository import GLib  # noqa: E402

from kinobu.apps import welcome  # noqa: E402

build, welcome.battery_can_rest = welcome.build, lambda: sys.argv[3] == "yes"


def opened(app):
    """The window, moved to the page once it is drawn."""
    carousel = build(app).carousel
    GLib.timeout_add(1000, lambda: carousel.scroll_to(carousel.get_nth_page(int(sys.argv[2])), False))


welcome.build = opened
welcome.main()
PY
for mode in dark light; do
    gsettings set org.gnome.desktop.interface color-scheme "$([[ $mode == dark ]] && echo prefer-dark || echo default)"
    for battery in yes no; do
        start python3 -I -X utf8 ~/page.py "$KINOBU" 6 "$battery"; sleep 4; shot "sprout-$mode-$battery"; stop
    done
done
