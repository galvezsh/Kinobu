"""Kinobu's window for a Windows drive that does not open (NTFS, unplugged without ejecting it): repair.py DEVICE, such
as sdb1. Kinobu's GNOME extension opens it from its notice. UDisks repairs the drive and opens it, without a password
for who is at the computer; nothing is done before the person presses Repair."""

import re
import sys
from collections.abc import Callable
from dataclasses import dataclass

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from kinobu.apps.i18n import texts  # noqa: E402

UDISKS = "org.freedesktop.UDisks2"
NO_LIMIT = GLib.MAXINT                      # a big drive takes its time
T = texts("repair")


@dataclass(frozen=True)
class Drive:
    """What the window needs to know of the drive."""

    uuid: str
    name: str
    folder: str                             # where it is open, "" when it is not


class Repairer:
    """Talks to UDisks and says how it goes: tell(state, folder), the state being busy, done, failed or gone."""

    def __init__(self, bus: Gio.DBusConnection, device: str, tell: Callable[[str, str], None]) -> None:
        """Look at the drive: it is None when it is not there, or not one that Kinobu repairs."""
        self.bus, self.tell = bus, tell
        self.path = f"/org/freedesktop/UDisks2/block_devices/{device}"
        self.drive = self.look()

    def look(self) -> Drive | None:
        """The drive as it is now; only a Windows one, on USB or removable."""
        try:
            objects = self.bus.call_sync(UDISKS, "/org/freedesktop/UDisks2", "org.freedesktop.DBus.ObjectManager",
                                         "GetManagedObjects", None, None, Gio.DBusCallFlags.NONE, 5000, None).unpack()[0]
        except GLib.Error:
            return None
        block = objects.get(self.path, {}).get(f"{UDISKS}.Block", {})
        disk = objects.get(block.get("Drive"), {}).get(f"{UDISKS}.Drive", {})
        if block.get("IdType") != "ntfs" or not (disk.get("Removable") or disk.get("ConnectionBus") == "usb"):
            return None
        folders = objects[self.path].get(f"{UDISKS}.Filesystem", {}).get("MountPoints", [])
        return Drive(block.get("IdUUID", ""), block.get("IdLabel") or disk.get("Model") or self.path.split("/")[-1],
                     bytes(folders[0]).rstrip(b"\0").decode(errors="replace") if folders else "")

    def start(self) -> None:
        """Repair it and open it; nothing to repair when it is open already."""
        now = self.look()
        if not now or not self.drive or now.uuid != self.drive.uuid:        # unplugged, or another one in its place
            self.tell("gone", "")
        elif now.folder:
            self.tell("done", now.folder)
        else:
            self.tell("busy", "")
            self.ask("Repair", lambda _repaired: self.ask("Mount", self.opened))

    def ask(self, method: str, then: Callable[[str | None], None]) -> None:
        """One of UDisks' methods: its answer, or None when it fails."""
        def answered(bus: Gio.DBusConnection, result: Gio.AsyncResult) -> None:
            """Opening it is the only proof: a repair that fails is only written down."""
            try:
                answer = bus.call_finish(result).unpack()[0]
            except GLib.Error as error:
                print(f"repair: {method}: {error.message}", file=sys.stderr)
                answer = None
            then(answer)

        self.bus.call(UDISKS, self.path, f"{UDISKS}.Filesystem", method, GLib.Variant("(a{sv})", ({},)), None,
                      Gio.DBusCallFlags.NONE, NO_LIMIT, None, answered)

    def opened(self, folder: str | None) -> None:
        """The end: open, still closed, or unplugged meanwhile."""
        if folder:
            self.tell("done", folder)
        else:
            self.tell("failed" if self.look() else "gone", "")


class Window(Adw.ApplicationWindow):
    """What happens to the drive, Repair, and how it went."""

    def __init__(self, app: Adw.Application, device: str) -> None:
        """The question, or that the drive is not there."""
        super().__init__(application=app, title=T["title"], default_width=500, default_height=430)
        self.folder = ""
        self.page = Adw.StatusPage(vexpand=True)
        self.page.add_css_class("compact")
        self.close_button = self.button("close", lambda _b: self.close())
        self.repair_button = self.button("repair", lambda _b: self.repairer.start(), "suggested-action")
        self.open_button = self.button("open", self.on_open, "suggested-action")
        buttons = Gtk.Box(spacing=10, halign=Gtk.Align.CENTER, margin_bottom=24)
        for button in (self.close_button, self.repair_button, self.open_button):
            buttons.append(button)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(self.page)
        box.append(buttons)
        view = Adw.ToolbarView(content=box)
        view.add_top_bar(Adw.HeaderBar(title_widget=Adw.WindowTitle(title="Kinobu", subtitle=T["title"])))
        self.set_content(view)
        self.busy = False
        self.connect("close-request", lambda _win: self.busy)      # half a repair is left to its end, that is to open the drive again
        self.repairer = Repairer(Gio.bus_get_sync(Gio.BusType.SYSTEM), device, self.show_state)
        self.show_state("ask" if self.repairer.drive else "gone")

    def button(self, text: str, pressed: Callable[[Gtk.Button], None], *css: str) -> Gtk.Button:
        """One of the buttons at the bottom."""
        button = Gtk.Button(label=T[text], css_classes=["pill", *css])
        button.connect("clicked", pressed)
        return button

    def show_state(self, state: str, folder: str = "") -> None:
        """ask, busy, done, failed or gone."""
        self.folder, self.busy = folder, state == "busy"
        name = self.repairer.drive.name if self.repairer.drive else ""
        title, text = {
            "ask": (T["title"], f"{T['what'].format(name=name)}\n\n{T['note']}"),
            "busy": (T["busy"], name),
            "done": (T["done"], name),
            "failed": (name, T["failed"]),
            "gone": (T["gone"], ""),
        }[state]
        self.page.set_title(title)             # as it is: only the text under it is read as markup
        self.page.set_description(GLib.markup_escape_text(text))
        if state == "busy":
            self.page.set_paintable(Adw.SpinnerPaintable(widget=self.page))
        else:
            self.page.set_icon_name({"done": "object-select-symbolic", "failed": "dialog-warning-symbolic"}.get(
                state, "drive-removable-media-symbolic"))
        self.close_button.set_sensitive(state != "busy")
        self.repair_button.set_visible(state in ("ask", "busy"))
        self.repair_button.set_sensitive(state == "ask")
        self.open_button.set_visible(state == "done")

    def on_open(self, _button: Gtk.Button) -> None:
        """The drive in Files, and this window is done."""
        def opened(launcher: Gtk.FileLauncher, result: Gio.AsyncResult) -> None:
            """If it did not open, the window stays."""
            try:
                launcher.launch_finish(result)
            except GLib.Error as error:
                print(error.message, file=sys.stderr)
            else:
                self.close()
        Gtk.FileLauncher(file=Gio.File.new_for_path(self.folder)).launch(self, None, opened)


def main(argv: list[str] | None = None) -> int:
    """Open the window for one device."""
    device = (sys.argv[1:] if argv is None else argv)[:1]
    if not device or not re.fullmatch("[a-z0-9]+", device[0]):
        print("Usage: run.py repair DEVICE (such as sdb1)", file=sys.stderr)
        return 2
    # Grove's name, for its icon; not unique, or an open Grove would come to the front instead
    app = Adw.Application(application_id="os.kinobu.Grove", flags=Gio.ApplicationFlags.NON_UNIQUE)
    app.connect("activate", lambda a: Window(a, device[0]).present())
    return app.run([])


if __name__ == "__main__":
    sys.exit(main())
