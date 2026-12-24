"""What the pages of Seasons share: its words, its boxes, and the row that follows the theme or chooses another thing."""


import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gsk", "4.0")
gi.require_version("Graphene", "1.0")
from gi.repository import Adw, Gdk, Graphene, Gsk, Gtk  # noqa: E402

from kinobu import look as engine  # noqa: E402
from kinobu.apps import wallhaven  # noqa: E402
from kinobu.apps.i18n import texts  # noqa: E402

T, SENTENCES = texts("seasons"), texts("look")


def t(key, **values):
    """A text of Seasons, with its values."""
    text = T.get(key, key)
    return text.format(**values) if values else text   # some texts hold braces (code)


def told(what):
    """What the engine says, a note or an error, in the person's language when it is one of its sentences."""
    said = what.args[0] if isinstance(what, Exception) and what.args else what
    if isinstance(what, wallhaven.WallhavenError):
        return t(what.key)
    if isinstance(what, OSError) and what.strerror:
        return f"{what.strerror}: {what.filename}" if what.filename else what.strerror
    return SENTENCES[said.key].format(**said.values) if isinstance(said, engine.Said) else str(what)


def named(widget, text):
    """What a screen reader says of a control that has no text, or one that many others have too ("Use")."""
    target = widget.get_first_child() if isinstance(widget, Gtk.MenuButton) else widget
    target.update_property([Gtk.AccessibleProperty.LABEL], [text])
    return widget


def next_to(widget):
    """The keyboard goes to the control that is nearest to one that cannot have it any more."""
    while widget and not isinstance(widget, Gtk.Window):
        for step in (Gtk.Widget.get_next_sibling, Gtk.Widget.get_prev_sibling):
            other = step(widget)
            while other:
                if other.child_focus(Gtk.DirectionType.TAB_FORWARD):
                    return
                other = step(other)
        widget = widget.get_parent()


def rgba(colour, alpha=1.0):
    """A colour of a theme, for GTK."""
    r, g, b = engine.rgb(colour)
    return Gdk.RGBA(red=r, green=g, blue=b, alpha=alpha)


def black(alpha):
    """A shadow."""
    return Gdk.RGBA(red=0, green=0, blue=0, alpha=alpha)


def box(x, y, w, h):
    """A rectangle, for GTK."""
    rect = Graphene.Rect()
    rect.init(x, y, w, h)   # in place: PyGObject's copy of the return value is not usable
    return rect


def rounded_box(x, y, w, h, radius):
    """A rectangle with round corners, for GTK."""
    out = Gsk.RoundedRect()
    out.init_from_rect(box(x, y, w, h), min(radius, w / 2, h / 2))
    return out


def point(x, y):
    """A point, for GTK."""
    out = Graphene.Point()
    out.init(x, y)
    return out


def badge(text, css="season-badge"):
    """A short word over a card."""
    return Gtk.Label(label=text, css_classes=[css, "caption-heading"], valign=Gtk.Align.CENTER)


def page_box(intro):
    """A scrolling page: a short explanation, then its content (returned)."""
    scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
    clamp = Adw.Clamp(maximum_size=1180, margin_top=18, margin_bottom=24, margin_start=18, margin_end=18)
    scroll.set_child(clamp)
    page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
    clamp.set_child(page)
    page.append(Gtk.Label(label=intro, xalign=0, wrap=True, margin_start=6, margin_end=6))
    return scroll, page


def section(title, hint=None):
    """A small heading over a group of cards (System, User), and a hint when the group is empty."""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin_start=6, margin_top=6)
    box.append(Gtk.Label(label=title, xalign=0, css_classes=["heading", "season-section"]))
    if hint:
        box.append(Gtk.Label(label=hint, xalign=0, wrap=True, css_classes=["dim-label"]))
    return box


def notice(toasts, text, seconds=5):
    """A notice at the bottom of a window. The text is what it is: a theme called "Rock & Roll" is no markup."""
    toast = Adw.Toast(title=text, timeout=seconds, use_markup=False)
    toasts.add_toast(toast)
    return toast


def whereabouts(file):
    """A file that somebody chose, for the engine: its path, or its address when it has none (it is in a phone)."""
    return file.get_path() or file.get_uri()


def flow():
    """Cards in rows, as many as fit, three at most."""
    return Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, min_children_per_line=1,
                       max_children_per_line=3, column_spacing=18, row_spacing=18)


class FollowRow:
    """The switch at the top of a page: on, the theme chooses (and the choices below rest); off,
    what the theme gives now is kept as your own choice, to change as you like."""

    def __init__(self, win, kinds, intro):
        """The switch, for these parts of the look."""
        self.win, self.kinds = win, kinds
        self.group = Adw.PreferencesGroup()
        self.row = Adw.SwitchRow(title=t("follow_theme"), subtitle=intro)
        self.row.connect("notify::active", self.on_switch)
        self.group.add(self.row)
        self.quiet = False

    def following(self, state):
        """True when none of them is one of the person's."""
        look = state["look"]
        return not any(any(look[k]) if k == "wallpapers" else look[k] for k in self.kinds)

    def on_switch(self, row, _pspec):
        """Off, what is in use stays as the person's; on, the theme's again."""
        if self.quiet:
            return
        if row.get_active():
            self.win.run(lambda: engine.pick(**{k: ([] if k == "wallpapers" else "") for k in self.kinds}),
                         t("back_to_theme"))
        else:
            own = {k: self.win.state["use"][k] for k in self.kinds}
            self.win.run(lambda: engine.pick(**own), t("now_yours"))

    def refresh(self, state, busy=False):
        """What the look says. While something is being changed the switch stays where it was put."""
        if not busy:
            self.quiet = True
            self.row.set_active(self.following(state))
            self.quiet = False
        self.row.set_sensitive(not busy)
        return self.following(state)
