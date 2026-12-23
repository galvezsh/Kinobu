"""Iris, Kinobu's face unlock app (specs/face/): it shows what the infrared camera sees, adds the person's face,
tries it and deletes it. What needs the administrator is done by `kinobu-face` with pkexec."""

import os
import pwd
import subprocess
import sys
import threading
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Gtk  # noqa: E402

from kinobu.apps.i18n import texts  # noqa: E402
from kinobu.paths import Paths  # noqa: E402
from kinobu.system.camera import NO_PICTURE, infrared  # noqa: E402

APP_ID = "os.kinobu.Iris"
COMMAND = str(Paths.installed().command("kinobu-face"))
MODELS = "/etc/howdy/models"
RATE = 15                           # pictures a second
DISMISSED = (126, 127)              # pkexec: the password was not given
SIZE = 260
CSS = ".iris-eye { border-radius: 9999px; background: #000; } .iris-wait { color: #fff; }"
T = texts("iris")


def t(key: str) -> str:
    """A text in the desktop's language."""
    return T.get(key, key)


def has_face() -> bool:
    """True when this person added a face (one may ask for its name, not read it)."""
    return os.path.exists(f"{MODELS}/{pwd.getpwuid(os.getuid()).pw_name}.dat")


def message(action: str, word: str) -> str:
    """What the window says after `kinobu-face` ends."""
    return t(f"done_{action}" if word == "ok" else f"why_{word or 'error'}")


class Camera:
    """The pictures of the infrared camera, read in a thread; `show` gets each one and `ended` hears that there
    are no more (another program has the camera, or it was unplugged)."""

    def __init__(self, show, ended) -> None:
        """Off until `start`."""
        self.show, self.ended = show, ended
        self.thread: threading.Thread | None = None
        self.on = threading.Event()

    def start(self, path: str) -> None:
        """Read from this camera."""
        if self.thread is None:
            self.on = threading.Event()
            self.on.set()
            self.thread = threading.Thread(target=self.read, args=(path, self.on), daemon=True)
            self.thread.start()

    def stop(self) -> None:
        """Let the camera go: only one program at a time can use it."""
        self.on.clear()
        if self.thread is not None:
            self.thread.join(5)                 # one that gives nothing: two waits of 2 s (NO_PICTURE)
            self.thread = None

    def read(self, path: str, on: threading.Event) -> None:
        """The thread: a picture, a pause."""
        os.environ.update(NO_PICTURE)
        import cv2
        camera, brightest = cv2.VideoCapture(path, cv2.CAP_V4L), 1.0
        while on.is_set():
            start = time.monotonic()
            good, picture = camera.read()
            if not good:
                break
            # The infrared light blinks: the pictures taken without it are left out
            light = float(picture.mean())
            brightest = max(light, brightest * 0.98)
            if light >= brightest / 2:
                grey = picture.ndim == 2
                height, width = picture.shape[:2]
                side = min(height, width)           # the middle square: it is shown in a circle
                picture = picture[(height - side) // 2:(height + side) // 2, (width - side) // 2:(width + side) // 2]
                colours = cv2.cvtColor(cv2.flip(picture, 1), cv2.COLOR_GRAY2RGB if grey else cv2.COLOR_BGR2RGB)
                height, width = colours.shape[:2]
                GLib.idle_add(self.give, on, width, height, GLib.Bytes.new(colours.tobytes()))
            time.sleep(max(0.0, 1 / RATE - (time.monotonic() - start)))
        camera.release()
        if on.is_set():
            GLib.idle_add(self.lost, on)

    def give(self, on: threading.Event, width: int, height: int, data: GLib.Bytes) -> bool:
        """One picture, in the window's thread."""
        if on.is_set():
            self.show(Gdk.MemoryTexture.new(width, height, Gdk.MemoryFormat.R8G8B8, data, width * 3))
        return GLib.SOURCE_REMOVE

    def lost(self, on: threading.Event) -> bool:
        """No more pictures."""
        if on.is_set():
            self.stop()
            self.ended()
        return GLib.SOURCE_REMOVE


class Window(Adw.ApplicationWindow):
    """The camera's picture and what can be done with the face."""

    def __init__(self, app: Adw.Application) -> None:
        """Build both pages and look for the camera."""
        super().__init__(application=app, title="Iris", default_width=460, default_height=640)
        self.working = False
        self.camera = Camera(self.on_picture, self.on_ended)
        self.pages = Gtk.Stack()
        self.pages.add_named(Adw.StatusPage(icon_name="camera-web-symbolic", title=t("no_camera"),
                                            description=t("no_camera_desc")), "none")
        self.pages.add_named(self.face_page(), "face")
        view = Adw.ToolbarView(content=self.pages)
        view.add_top_bar(Adw.HeaderBar(title_widget=Adw.WindowTitle(title="Iris", subtitle=t("subtitle"))))
        self.set_content(view)
        self.connect("notify::is-active", lambda *_: self.look())
        self.connect("close-request", self.on_close)
        self.timer = GLib.timeout_add_seconds(2, self.look)
        self.show_state()
        self.look()

    def face_page(self) -> Gtk.Widget:
        """The picture in a circle, what it is about, and the buttons."""
        self.picture = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, width_request=SIZE, height_request=SIZE,
                                   css_classes=["iris-eye"], overflow=Gtk.Overflow.HIDDEN, halign=Gtk.Align.CENTER,
                                   valign=Gtk.Align.CENTER, alternative_text=t("picture"))
        self.spinner = Adw.Spinner(width_request=48, height_request=48, halign=Gtk.Align.CENTER,
                                   valign=Gtk.Align.CENTER, visible=False, css_classes=["iris-wait"])
        eye = Gtk.Overlay(child=Adw.Clamp(child=self.picture, maximum_size=SIZE), halign=Gtk.Align.CENTER)
        eye.add_overlay(self.spinner)
        self.title = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER, css_classes=["title-2"])
        self.said = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER)
        self.add_face = Gtk.Button(label=t("add"), css_classes=["pill", "suggested-action"], halign=Gtk.Align.CENTER)
        self.add_face.connect("clicked", lambda _b: self.ask("add"))
        self.safer = Gtk.Label(label=t("safer"), wrap=True, justify=Gtk.Justification.CENTER, css_classes=["dim-label"])
        self.rows = Adw.PreferencesGroup()
        for key, action in (("try", lambda: self.ask("check")), ("another", lambda: self.ask("add")),
                            ("delete", self.on_delete)):
            row = Adw.ActionRow(title=t(key), subtitle=t(f"{key}_desc"), activatable=True)
            row.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
            row.connect("activated", lambda _r, action=action: action())
            self.rows.add(row)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin_top=18, margin_bottom=24,
                      margin_start=18, margin_end=18)
        for widget in (eye, self.title, self.said, self.add_face, self.safer, self.rows):
            box.append(widget)
        return Gtk.ScrolledWindow(child=Adw.Clamp(child=box, maximum_size=460),
                                  hscrollbar_policy=Gtk.PolicyType.NEVER)

    def show_state(self, said: str = "") -> None:
        """The texts and buttons for who has a face and who has not, or while the camera works."""
        face = has_face()
        self.title.set_label(t("look") if self.working or not face else t("has_face"))
        self.said.set_label(said)
        self.said.set_visible(bool(said))
        self.spinner.set_visible(self.working)
        self.add_face.set_visible(not face)
        self.safer.set_visible(not face)
        self.rows.set_visible(face)
        self.add_face.set_sensitive(not self.working)
        self.rows.set_sensitive(not self.working)

    def look(self) -> bool:
        """Is there a camera? Its picture is shown while the window is the one in use: the lock screen needs the camera at once, and GNOME
        says that a window is not seen three seconds later."""
        if self.working:
            return GLib.SOURCE_CONTINUE
        if not self.is_active():
            self.camera.stop()
            self.picture.set_paintable(None)
        elif self.camera.thread is None:
            path = infrared()
            self.pages.set_visible_child_name("face" if path else "none")
            if path:
                self.camera.start(path)
        return GLib.SOURCE_CONTINUE

    def on_picture(self, texture: Gdk.Texture) -> None:
        """What the camera sees."""
        self.picture.set_paintable(texture)
        if self.said.get_label() == t("why_busy"):
            self.show_state()

    def on_ended(self) -> None:
        """No pictures: unplugged, or another program has it."""
        self.picture.set_paintable(None)
        if infrared():
            self.show_state(t("why_busy"))
        else:
            self.pages.set_visible_child_name("none")

    def ask(self, action: str) -> None:
        """Run `kinobu-face`, with the camera free for it."""
        if self.working:
            return
        self.camera.stop()
        self.picture.set_paintable(None)
        self.working = True
        self.show_state()
        threading.Thread(target=self.run, args=(action,), daemon=True).start()

    def run(self, action: str) -> None:
        """The thread that waits for it."""
        try:
            done = subprocess.run(["pkexec", COMMAND, action], capture_output=True, text=True, check=False)
            word = "" if done.returncode in DISMISSED else message(action, done.stdout.strip())
        except OSError:
            word = t("why_error")
        GLib.idle_add(self.on_done, word)

    def on_done(self, said: str) -> bool:
        """The answer, and the picture again."""
        self.working = False
        self.show_state(said)
        self.look()
        return GLib.SOURCE_REMOVE

    def on_delete(self) -> None:
        """Ask first."""
        dialog = Adw.AlertDialog(heading=t("delete_ask"), body=t("delete_text"))
        dialog.add_response("cancel", t("cancel"))
        dialog.add_response("delete", t("delete"))
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")
        dialog.connect("response", lambda _d, answer: self.ask("clear") if answer == "delete" else None)
        dialog.present(self)

    def on_close(self, *_args) -> bool:
        """The camera off with the window."""
        GLib.source_remove(self.timer)
        self.camera.stop()
        return False


def activate(app: Adw.Application) -> None:
    """Open the window, or bring the open one to the front."""
    if app.get_active_window() is None:
        provider = Gtk.CssProvider()
        provider.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    (app.get_active_window() or Window(app)).present()


def main(argv: list[str] | None = None) -> int:
    """Run the app."""
    app = Adw.Application(application_id=APP_ID)
    app.connect("activate", activate)
    return app.run([])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
