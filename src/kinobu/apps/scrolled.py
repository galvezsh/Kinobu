"""What somebody has to say yes to, whole, in a box that may be smaller than it (Gate, Willow's cards)."""

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk  # noqa: E402


def scrolled(child: Gtk.Widget, height: int, more: str, *, full: bool = False) -> Gtk.Widget:
    """All of it. When it does not fit in `height`, its bar is always in sight, and the line `more` is below until its end is reached.
    `full`: it is known that it does not fit."""
    scroll = Gtk.ScrolledWindow(child=child, propagate_natural_height=True, max_content_height=height, min_content_height=height if full else -1,
                                hscrollbar_policy=Gtk.PolicyType.NEVER)
    below = Gtk.Label(label=f"↓ {more}", css_classes=["warning", "caption-heading"], margin_top=6, margin_bottom=6, visible=full and bool(more))
    place = scroll.get_vadjustment()

    def look() -> bool:
        """How much is left below."""
        if place.get_upper() > place.get_page_size() + 2:
            scroll.set_overlay_scrolling(False)
        below.set_visible(bool(more) and place.get_value() + place.get_page_size() < place.get_upper() - 2)
        return GLib.SOURCE_REMOVE

    for moved in ("changed", "value-changed"):
        place.connect(moved, lambda *_: GLib.idle_add(look))       # not while its size is being given
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    box.append(scroll)
    box.append(below)
    return box
