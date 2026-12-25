"""A page of settings that lives in any window: Grove's, with the others in its column, or one of its own (`Alone`) while each app has
its icon. It knows when somebody is looking at it, which is what the camera and what others may have changed need."""

from collections.abc import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

PAUSE = 2                           # seconds between two looks at what is plugged in


class Page(Adw.Bin):
    """What is under the bar of the window."""

    tabs: Adw.ViewStack | None = None              # its own pages, when it has them: their switcher is of the window
    buttons: tuple[Gtk.Widget, ...] = ()           # for the end of the window's bar
    watch: Callable[[], object] | None = None      # each PAUSE while it is in sight: what somebody plugs in or takes out

    def __init__(self) -> None:
        """Nothing in it yet, and in no window."""
        super().__init__()
        self.window: Gtk.Window | None = None
        self.heard = self.timer = 0
        self.connect("notify::root", lambda *_: self.placed())
        self.connect("map", lambda _p: self.seen(True))
        self.connect("unmap", lambda _p: self.seen(False))

    def placed(self) -> None:
        """In a window, or out of it."""
        if self.window:
            self.window.disconnect(self.heard)
        root = self.get_root()
        self.window = root if isinstance(root, Gtk.Window) else None
        if self.window:
            self.heard = self.window.connect("notify::is-active", lambda *_: self.look())

    def seen(self, now: bool) -> None:
        """It comes to sight, or it goes."""
        if self.timer:
            GLib.source_remove(self.timer)
        self.timer = GLib.timeout_add_seconds(PAUSE, lambda: (self.watch(), GLib.SOURCE_CONTINUE)[1]) if now and self.watch else 0
        self.look()

    def in_use(self) -> bool:
        """Whether somebody is looking at it: it is the page that is seen, in the window that is in use."""
        return self.get_mapped() and self.window is not None and self.window.is_active()

    def look(self) -> object:
        """It begins to be seen, or it ends, or its window is in use again: others may have changed what it shows."""

    def asked(self, tab: str, theme: str) -> None:
        """Somebody asked for one of its own pages, or for the colours of a theme."""

    def close(self) -> bool:
        """The window is going: what was waiting is done now. True: something of this page is not done yet, and the window goes out of
        sight until `done`."""
        return False

    def done(self) -> None:
        """What the window waited for has ended."""
        if self.window and not self.window.get_visible():
            self.window.destroy()


class Host(Adw.ApplicationWindow):
    """A window of pages."""

    def __init__(self, app: Adw.Application, **more: object) -> None:
        """Still with none."""
        super().__init__(application=app, **more)
        self.pages: list[Page] = []
        self.connect("close-request", lambda _w: self.closing())

    def closing(self) -> bool:
        """Closed while something is being changed, it goes out of sight with its other windows, and closes when that ends."""
        waits = [page.close() for page in self.pages]
        if any(waits):
            for one in Gtk.Window.list_toplevels():
                if one.get_transient_for() is self:
                    one.close()
            self.set_visible(False)
        return any(waits)


class Alone(Host):
    """One page in a window of its own."""

    def __init__(self, app: Adw.Application, page: Page, name: str, subtitle: str, width: int, height: int) -> None:
        """Its bar and its page."""
        super().__init__(app, title=name, default_width=width, default_height=height)
        self.pages.append(page)
        self.page = page
        bar = Adw.HeaderBar(title_widget=Adw.WindowTitle(title=name, subtitle=subtitle))
        for one in page.buttons:
            bar.pack_end(one)
        view = Adw.ToolbarView(content=page)
        view.add_top_bar(bar)
        if page.tabs:
            view.add_bottom_bar(Adw.ViewSwitcherBar(stack=page.tabs, reveal=True))
        self.set_content(view)


def main(app_id: str, window: Callable[[Adw.Application], Adw.ApplicationWindow]) -> int:
    """Open the window, or bring the open one to the front."""
    app = Adw.Application(application_id=app_id)
    app.connect("activate", lambda a: (a.get_active_window() or window(a)).present())
    return app.run([])


def nothing(icon: str, title: str, text: str) -> Adw.StatusPage:
    """In place of the options, when this computer has not what they are for."""
    return Adw.StatusPage(icon_name=icon, title=title, description=text)


def named(widget: Gtk.Widget, text: str) -> Gtk.Widget:
    """What a screen reader says of a control that has no text, or one that many others have too ("Use")."""
    target = widget.get_first_child() if isinstance(widget, Gtk.MenuButton) else widget
    target.update_property([Gtk.AccessibleProperty.LABEL], [text])
    return widget


def next_to(widget: Gtk.Widget | None) -> None:
    """The keyboard goes to the control that is nearest to one that cannot have it any more."""
    while widget and not isinstance(widget, Gtk.Window):
        for step in (Gtk.Widget.get_next_sibling, Gtk.Widget.get_prev_sibling):
            other = step(widget)
            while other:
                if other.child_focus(Gtk.DirectionType.TAB_FORWARD):
                    return
                other = step(other)
        widget = widget.get_parent()


def still(widget: Gtk.Widget) -> None:
    """The wheel moves the page over it too, and what it says stays as it was."""
    for one in list(widget.observe_controllers()):
        if isinstance(one, Gtk.EventControllerScroll):
            one.set_propagation_phase(Gtk.PropagationPhase.NONE)
    child = widget.get_first_child()
    while child:
        still(child)
        child = child.get_next_sibling()
