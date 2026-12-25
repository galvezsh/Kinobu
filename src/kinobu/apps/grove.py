"""Grove, one window for Kinobu's settings (specs/grove/): a column of sections, and the page of each one at its right, made the first
time that it is seen. It took the place of four apps, Seasons, Ripple, Echo and Iris: their names live on in
those of its modules and of the files where the choices are kept.

Usage: run.py grove [look|notices|startup|touchpad|face] [ONE OF ITS PAGES] [--edit THEME]"""

import importlib
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio  # noqa: E402

from kinobu.apps.i18n import texts  # noqa: E402
from kinobu.apps.page import Host, Page  # noqa: E402

APP_ID = "os.kinobu.Grove"
T = texts("grove")
# Each section: its icon, its module and its page. What one sees and uses, and the hardware
GROUPS = ({"look": ("applications-graphics-symbolic", "seasons", "LookPage"),
           "notices": ("org.gnome.Settings-notifications-symbolic", "echo", "NoticesPage"),       # GNOME Settings': not every pack has a bell
           "startup": ("system-run-symbolic", "startup_page", "StartupPage")},
          {"touchpad": ("input-touchpad-symbolic", "ripple", "TouchpadPage"),
           "face": ("camera-web-symbolic", "iris", "FacePage")})
SECTIONS = {name: parts for group in GROUPS for name, parts in group.items()}
NARROW, SMALL = "max-width: 1080sp", "max-width: 720sp"         # the tabs of a page go down; and there is one thing at a time


class Section(Adw.NavigationPage):
    """The right side: the bar of a page, with its tabs and its buttons, and the page."""

    def __init__(self, name: str) -> None:
        """Made when it is first seen: the themes take a moment to be drawn."""
        super().__init__(title=T[name], tag=name)
        _icon, module, page = SECTIONS[name]
        self.page: Page = getattr(importlib.import_module(f"kinobu.apps.{module}"), page)()
        self.bar = Adw.HeaderBar()
        for one in self.page.buttons:
            self.bar.pack_end(one)
        view = Adw.ToolbarView(content=self.page)
        view.add_top_bar(self.bar)
        self.tabs = self.above = None
        if self.page.tabs:
            self.above = Adw.ViewSwitcher(stack=self.page.tabs, policy=Adw.ViewSwitcherPolicy.WIDE)
            self.tabs = Adw.ViewSwitcherBar(stack=self.page.tabs)
            view.add_bottom_bar(self.tabs)
        self.set_child(view)

    def narrow(self, so: bool) -> None:
        """The tabs under the page, for they do not fit over it."""
        if self.page.tabs:
            self.bar.set_title_widget(None if so else self.above)
            self.tabs.set_reveal(so)


class Window(Host):
    """The column and the sections."""

    def __init__(self, app: Adw.Application) -> None:
        """The column, with no section made."""
        super().__init__(app, title="Grove", default_width=1140, default_height=820, width_request=440, height_request=300)
        self.sections: dict[str, Section] = {}
        self.is_narrow = False
        self.column = Adw.Sidebar()
        for group in GROUPS:
            part = Adw.SidebarSection()
            for name, (icon, *_rest) in group.items():
                part.append(Adw.SidebarItem(title=T[name], icon_name=icon))
            self.column.append(part)
        self.column.connect("activated", lambda _c, at: self.show_section([*SECTIONS][at]))
        self.column.connect("notify::selected", self.on_selected)
        view = Adw.ToolbarView(content=self.column)
        view.add_top_bar(Adw.HeaderBar(title_widget=Adw.WindowTitle(title="Grove", subtitle=T["subtitle"])))
        self.split = Adw.NavigationSplitView(sidebar=Adw.NavigationPage(title="Grove", child=view), min_sidebar_width=230, max_sidebar_width=260)
        self.set_content(self.split)
        for width, small in ((NARROW, False), (SMALL, True)):
            point = Adw.Breakpoint.new(Adw.BreakpointCondition.parse(width))
            if small:
                point.add_setter(self.split, "collapsed", True)
                point.add_setter(self.column, "mode", Adw.SidebarMode.PAGE)
            point.connect("apply", lambda _p: self.narrow(True))
            point.connect("unapply", lambda _p: self.narrow(False))
            self.add_breakpoint(point)

    def narrow(self, so: bool) -> None:
        """Where each page has its tabs."""
        self.is_narrow = so
        for section in self.sections.values():
            section.narrow(so)

    def on_selected(self, column: Adw.Sidebar, _what: object) -> None:
        """With the arrows in the column, its page goes with them; when there is one thing at a time, only a press brings it."""
        if not self.split.get_collapsed() and column.get_selected() < len(SECTIONS):
            self.show_section([*SECTIONS][column.get_selected()])

    def show_section(self, name: str) -> Section:
        """That one at the right, or in front."""
        if name not in self.sections:
            section = self.sections[name] = Section(name)
            section.narrow(self.is_narrow)
            self.pages.append(section.page)
        section = self.sections[name]
        if self.split.get_content() is not section:
            self.split.set_content(section)
        self.split.set_show_content(True)
        self.column.set_selected([*SECTIONS].index(name))
        return section


def called(app: Adw.Application, line: Gio.ApplicationCommandLine) -> int:
    """Asked for, the first time or once more, with a section."""
    words = line.get_arguments()[1:]
    theme = words.pop(words.index("--edit") + 1) if "--edit" in words[:-1] else ""
    name, tab = [*(word for word in words if word != "--edit"), "", ""][:2]
    window = app.get_active_window()
    new = window is None
    if new:
        window = Window(app)
    if theme or name in SECTIONS or new:
        section = window.show_section(name if name in SECTIONS else "look")
        if new and not name and not theme:
            window.split.set_show_content(False)            # in a narrow one, the column first
        window.present()
        section.page.asked(tab, theme)
    window.present()
    return 0


def main(argv: list[str] | None = None) -> int:
    """Open the window on a section, or bring there the open one."""
    app = Adw.Application(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
    app.connect("command-line", called)
    return app.run(["grove", *(sys.argv[1:] if argv is None else argv)])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
