"""The windows of Kinobu's apps, opened and used in the session of windows.sh. Each case is a function here; it prints what it saw,
and tests/unit/test_windows.py says what it has to be. Usage: windows.py CASE [FOLDER FOR PICTURES]"""

import os
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

import gi  # noqa: E402

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, Gdk, GdkPixbuf, Gio, GLib, Gsk, Gtk  # noqa: E402

HOME = Path(os.environ["KINOBU_TEST_HOME"])


def until(so, what="", seconds=20):
    """Lets the window work until something is so."""
    context, end = GLib.MainContext.default(), time.monotonic() + seconds
    while not so():
        if time.monotonic() > end:
            sys.exit(f"it did not come: {what or so}")
        if not context.iteration(False):
            time.sleep(0.002)


def rest(seconds=0.1):
    """Lets it work for a moment."""
    end = time.monotonic() + seconds
    until(lambda: time.monotonic() > end)


def opened(main, argv, use):
    """An app's main(), with its loop in our hands: `use` gets the app, as often as somebody asks for it."""
    def run(app, argv=None):
        """The app begins, is used, and ends."""
        app.register(None)
        use(app, argv or [])
        for win in app.get_windows():
            win.destroy()
        rest()
        return 0
    with mock.patch.object(Adw.Application, "run", run):
        return main(argv)


def draw(win, name):
    """Draws what is in a window, as the screen would have it. With a folder as the second argument, a picture of it goes there.
    Nobody looks at Broadway here, so the window has no frames: its place is given to each thing by hand."""
    snapshot, child = Gtk.Snapshot(), win.get_first_child()
    while child:
        child.measure(Gtk.Orientation.HORIZONTAL, -1)
        child.allocate(win.get_width(), win.get_height(), -1, None)
        win.snapshot_child(child, snapshot)
        child = child.get_next_sibling()
    node = snapshot.to_node()
    if not node:
        sys.exit(f"nothing was drawn: {name}")
    if len(sys.argv) > 2:
        renderer = Gsk.CairoRenderer()
        renderer.realize(None)
        renderer.render_texture(node, None).save_to_png(f"{sys.argv[2]}/{name}.png")
        renderer.unrealize()


def inside(widget, kind):
    """Every widget of a kind in another one."""
    child, found = widget.get_first_child(), []
    while child:
        found += [child] if isinstance(child, kind) else []
        found += inside(child, kind)
        child = child.get_next_sibling()
    return found


def by_keyboard(win):
    """How many things the Tab key goes through, and how many of them are out at a side of the window."""
    seen, out = [], 0
    win.set_focus(None)
    while win.child_focus(Gtk.DirectionType.TAB_FORWARD) and (has := win.get_focus()) not in seen and len(seen) < 40:
        seen.append(has)
        place = has.compute_bounds(win)[1]
        out += place.get_x() < 0 or place.get_x() + place.get_width() > win.get_width()
    return f"{len(seen)}, out of sight: {out}" if out else len(seen)


def short(win):
    """Whether the least size that it needs, with letters of twice their size, is no more than what it has; or than the least of the
    window, for one that changes with its width."""
    settings = Gtk.Settings.get_default()
    before = settings.props.gtk_xft_dpi
    settings.props.gtk_xft_dpi = 2 * 96 * 1024
    rest(0.05)
    least = win.get_first_child().measure(Gtk.Orientation.HORIZONTAL, -1)[0]
    high = win.get_first_child().measure(Gtk.Orientation.VERTICAL, win.get_width())[0]
    if split := getattr(win, "split", None):
        least, has = max(one.get_child().measure(Gtk.Orientation.HORIZONTAL, -1)[0] for one in (split.get_sidebar(), split.get_content())), win.props.width_request
        settings.props.gtk_xft_dpi = before
        return "fits" if least <= has else f"does not fit: {least} of {has}"
    settings.props.gtk_xft_dpi = before
    return "fits" if least <= win.get_width() and high <= win.get_height() else f"does not fit: {least}×{high} of {win.get_width()}×{win.get_height()}"


def seen(app):
    """Its window, once it is there."""
    app.activate()
    win = app.get_active_window()
    until(lambda: win.get_width() > 0, "the window")
    return win


def section(name):
    """Grove's main(), to be opened on one of its sections."""
    from kinobu.apps import grove as app_module
    return lambda argv: app_module.main([name, *argv])


def on_it(app, argv):
    """Grove's window, once it is there, with the page that is seen as its `page`."""
    ask(argv)
    win = app.get_active_window()
    until(lambda: win.get_width() > 0, "the window")
    in_sight(win)
    win.page = win.split.get_content().page
    return win


def words(widget):
    """What is written in it."""
    return [one.get_text() for one in inside(widget, Gtk.Label) if one.get_mapped() and one.get_text()]


def ripple():
    """The touchpad: a gesture, while somebody else changes another; the speed, with the window closed at once; and nowhere to write."""
    from kinobu.apps import ripple as app_module
    from kinobu.apps import ripple_settings as kept
    library, config = HOME / "libkinobu-scroll.so", Path(kept.CONFIG)
    library.write_text("")
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text('{"later": 1, "gestures": {"3-up": "explode", "5-up": "apps", "4-down": "lock", "4-pinch": "apps"}}')

    def use(app, argv):
        """What somebody does with it."""
        win = on_it(app, argv)
        page = win.page
        draw(win, "ripple")
        print("ripple, big letters:", short(win), "| by keyboard:", by_keyboard(win))
        print("ripple, as the file says:", page.rows["4-down"][0].get_selected_item().get_string(), "|", page.rows["3-up"][0].get_selected())
        print("ripple, the hand:", *(page.rows[slot][0].get_selected_item().get_string() for slot in ("4-pinch", "4-spread")))
        kept.choose("4-up", "terminal")
        page.rows["3-sides"][0].set_selected(1)
        print("ripple, the file:", " ".join(config.read_text().split()).replace("{ ", "{").replace(" }", "}"))
        print("ripple, what Willow did is seen:", page.rows["4-up"][0].get_selected_item().get_string())
        page.reset.emit("activated")
        print("ripple, all of GNOME:", kept.written(), page.rows["4-up"][0].get_selected(), page.reset.get_sensitive())
        with mock.patch.object(kept.whole, "write", side_effect=OSError(28, "no space")):
            page.rows["3-sides"][0].set_selected(1)
            print("ripple, not kept:", page.rows["3-sides"][0].get_selected(), words(page.toasts)[-1:])
        page.scale.set_value(50)
        until(lambda: not page.waiting, "the speed")
        print("ripple, a speed:", kept.scroll_speed(), "log out:", page.later.get_visible())
        wheel = [one.get_propagation_phase() for one in page.scale.observe_controllers() if isinstance(one, Gtk.EventControllerScroll)]
        print("ripple, a wheel over the speed:", *{one.value_nick for one in wheel})
        for there in (False, True):
            with mock.patch.object(app_module, "has_touchpad", lambda there=there: there):
                page.watch()
                print("ripple, a touchpad:", there, words(page)[:2])
        page.scale.set_value(60)
        win.close()
        print("ripple, closed at once:", kept.scroll_speed(), kept.DROP_IN.is_file())
    with mock.patch.object(app_module, "LIBRARY", library), mock.patch.object(kept, "LIBRARY", library), mock.patch.object(app_module, "has_touchpad", lambda: True):
        opened(section("touchpad"), [], use)


def echo():
    """The notices: one off, with one of a newer Kinobu that is off too; the agents' sounds; and one that is heard."""
    from kinobu.apps import echo as app_module
    app_module.shellext.write(app_module.CONFIG, off=["usb", "of a newer one"])

    def use(app, argv):
        """What somebody does with it."""
        win = on_it(app, argv)
        page = win.page
        draw(win, "echo")
        for why in ("log_out", "part_off", "part_old", ""):
            with mock.patch.object(app_module.shellext, "problem", return_value=why):
                page.look()
            print(f"echo, {why or 'it works'}:", page.banner.get_revealed() and page.banner.get_title(), "|", page.banner.get_button_label())
        with mock.patch.object(app_module.shellext, "problem", return_value=""), mock.patch.object(app_module.shellext, "turn_on") as on:
            page.banner.emit("button-clicked")
        print("echo, turned on:", on.called)
        print("echo, big letters:", short(win), "| by keyboard:", by_keyboard(win))
        page.rows["disk"].set_active(False)
        page.rows["usb"].set_active(True)
        page.sounds.set_active(False)
        print("echo, the file:", app_module.shellext.read(app_module.CONFIG))
        with mock.patch.object(page.player, "play") as play:
            next(one for one in inside(win, Gtk.Button) if one.get_icon_name() == "media-playback-start-symbolic").emit("clicked")
        print("echo, heard:", Path(play.call_args.args[0]).name)
    opened(section("notices"), [], use)


def repair():
    """The window of a Windows drive, whose name has signs, from the question to its end."""
    from kinobu.apps import repair as app_module
    from tests.unit.test_apps import FakeUDisks
    disks = FakeUDisks(Repair=True)
    disks.block["IdLabel"] = "R&D <2026>"

    def use(app, _argv):
        """What somebody does with it."""
        win = seen(app)
        draw(win, "repair")
        print("repair, big letters:", short(win), "| by keyboard:", by_keyboard(win))
        for moment in ("ask", "failed", "done"):
            if moment != "ask":
                disks.answers["Mount"] = "/media/me/RD" if moment == "done" else None
                win.repairer.start()
            rest(0.05)
            print(f"repair, {moment}:", [one.split("\n")[0] for one in words(win.page)], [one.get_label() for one in inside(win, Gtk.Button) if one.get_mapped() and one.get_label()])
            draw(win, f"repair-{moment}")
        win.show_state("busy")
        win.close()
        print("repair, closed while it works:", win.get_visible())
        disks.there = False
        win.repairer.start()
        print("repair, gone:", words(win.page))
    with mock.patch.object(app_module.Gio, "bus_get_sync", return_value=disks):
        opened(app_module.main, ["sdb1"], use)


def iris():
    """The face unlock with a camera that is made up: none, one that is plugged in, a face added, tried and deleted, and one that another program has."""
    from kinobu.apps import iris as app_module
    state, asked = {"camera": "", "face": False, "sees": True, "says": "ok"}, []

    class Frame:
        """A picture."""
        ndim, shape = 2, (48, 64)
        mean = staticmethod(lambda: 100.0)
        tobytes = staticmethod(lambda: bytes(48 * 64 * 3))
        __getitem__ = __call__ = lambda self, *_: self

    class Capture:
        """The camera."""
        def __init__(self, *_):
            """Turned on."""
            state["on"] = True

        def read(self):
            """One of them."""
            return state["sees"], Frame()

        def release(self):
            """Turned off."""
            state["on"] = False

    def command(argv, **_more):
        """kinobu-face, with the administrator's yes."""
        asked.append((argv[-1], state["on"]))
        state["face"] = {"add": True, "clear": False}.get(argv[-1], state["face"]) if state["says"] == "ok" else state["face"]
        return subprocess.CompletedProcess(argv, 0, f"{state['says']}\n", "")
    cv2 = mock.Mock(VideoCapture=Capture, flip=Frame(), cvtColor=Frame())

    def use(app, argv):
        """What somebody does with it."""
        win = on_it(app, argv)
        page = win.page
        used = {"now": True}
        win.is_active = lambda: used["now"] and win.get_visible()        # nobody uses a window of Broadway

        def ended(action):
            """A press, and what it says at the end."""
            action()
            print("iris, meanwhile:", page.working, page.spinner.get_visible(), page.add_face.get_sensitive(), page.rows.get_sensitive())
            until(lambda: not page.working, "kinobu-face")
            return page.title.get_label(), page.said.get_label()
        print("iris:", page.pages.get_visible_child_name())
        state["camera"] = "/dev/video9"
        with mock.patch.object(app_module, "COMMAND", "/nothing"):
            page.look()
            print("iris, a camera and no face unlock:", page.pages.get_visible_child_name(), state.get("on"))
        page.look()
        until(page.picture.get_paintable, "its picture")
        draw(win, "iris-none")
        print("iris, a camera:", page.pages.get_visible_child_name(), "| big letters:", short(win), "| by keyboard:", by_keyboard(win))
        state["says"] = "dark"
        print("iris, not seen:", ended(lambda: page.add_face.emit("clicked")))
        state["says"] = "ok"
        print("iris, added:", ended(lambda: page.add_face.emit("clicked")), page.rows.get_visible())
        draw(win, "iris-added")
        until(page.picture.get_paintable, "its picture again")
        page.on_delete()
        until(win.get_visible_dialog, "the question")
        ended(lambda: next(one for one in inside(win.get_visible_dialog(), Gtk.Button) if one.get_label() == app_module.t("delete")).emit("clicked"))
        print("iris, deleted:", page.add_face.get_visible(), "| what was asked, and the camera then:", asked)
        state["sees"] = False
        until(lambda: page.said.get_label() == app_module.t("why_busy"), "that somebody else has it")
        state["sees"] = True
        page.look()
        until(lambda: page.picture.get_paintable() and not page.said.get_label(), "its picture, a third time")
        used["now"] = False
        win.notify("is-active")
        print("iris, the screen is locked: the camera is", "on" if state["on"] else "off", page.picture.get_paintable())
        used["now"] = True
        win.notify("is-active")
        until(page.picture.get_paintable, "its picture, back at the desktop")
        win.close()
        print("iris, closed: the camera is", "on" if state["on"] else "off", os.environ["OPENCV_VIDEOIO_V4L_SELECT_TIMEOUT"])
    with mock.patch.dict(sys.modules, cv2=cv2), mock.patch.object(app_module, "infrared", lambda: state["camera"]), \
            mock.patch.object(app_module, "has_face", lambda: state["face"]), \
            mock.patch.object(app_module, "COMMAND", "/bin/true"), mock.patch.object(app_module.subprocess, "run", command):
        opened(section("face"), [], use)


def settings():
    """Willow's Settings: each choice once, with what it changes in what is kept; who pays, by what Claude Code says; and what was half written."""
    from kinobu.apps import willow_settings as app_module
    from tests.desktop import willow_scene as scene
    app = Adw.Application(application_id="os.kinobu.Trial")
    app.register(None)
    app.saying, app.scene = False, "settings"
    talk = scene.Pretend(app, "paused", True)
    talk.voice, talk.try_voice = mock.Mock(), lambda: "it is heard"
    account = scene.Account("plan")
    account.models = []                        # Claude Code has not said them yet
    talk.mind.agent = mock.Mock(account=account)

    def row(text):
        """The one with that title."""
        return next(one for one in inside(dialog, Adw.PreferencesRow) if one.get_title() == app_module.t(text))

    def chosen(text, at):
        """That one of its list; and what is kept that was not."""
        before = dict(talk.config)
        row(text).set_selected(at)
        rest(0.1)
        return {key: value for key, value in talk.config.items() if before.get(key) != value}
    with mock.patch.object(app_module.claude, "has_both", return_value=True), mock.patch.object(app_module.claude.spent, "month", return_value=3.2), \
            mock.patch.object(app_module.agenda, "places", return_value=scene.CALENDARS):
        dialog = app_module.show(talk)
        until(lambda: row("calendar").get_visible() and row("pays").get_visible(), "the calendars and who pays")
        print("settings, no models yet:", row("model").get_visible(), row("effort").get_visible())
        ways = list(app_module.WAYS)
        print("settings, the way:", chosen("intelligence", ways.index("custom")), row("model").get_visible(), row("effort").get_visible())
        account.models = scene.MODELS
        until(lambda: row("model").get_model().get_n_items() == len(scene.MODELS), "the models")
        print("settings, a model:", chosen("model", 0), "an effort:", chosen("effort", 0))
        rows = inside(dialog, Adw.ComboRow)
        for one in rows[:2]:
            one.activate()                     # its list is drawn: the stars, the dots, "Older"
            rest(0.1)
        draw(dialog.get_root(), "settings")
        voice = chosen("engine", 0)
        print("settings, the engine:", sorted(voice), talk.voice.warm.called, "| a voice:", list(chosen("voice", 1)))
        listen = next(one for one in inside(row("voice"), Gtk.Button) if one.get_icon_name() == "media-playback-start-symbolic")
        listen.emit("clicked")
        print("settings, listen:", row("voice").get_subtitle())
        row("continuous").set_active(not row("continuous").get_active())
        print("settings, the calendar:", chosen("calendar", 2), "| it goes on:", talk.config["continuous"])
        print("settings, the plan:", row("month").get_visible(), row("pays").get_subtitle() == app_module.t("pays_note"))
        account.who = "key"
        print("settings, a key:", chosen("pays", 1), row("month").get_visible(), row("pays").get_subtitle() == app_module.t("pays_note"))
        row("manner_example").set_text("  like a pirate ")
        print("settings, by keyboard:", by_keyboard(dialog.get_root()) != 0, end=" ")
        dialog.force_close()                   # nobody looks at Broadway: the end of its movement does not come
        dialog.emit("closed")
        print("half written, and closed:", repr(talk.config["persona"]))


def desk():
    """A pretend GNOME for `asked`: it takes screenshots (or does not), and has notices that are clicked or closed by what they say."""
    bus, answer = Gio.bus_get_sync(Gio.BusType.SESSION), sys.argv[2]
    loop, notes = GLib.MainLoop(), HOME / "desk.txt"

    def given(name, path, interface, method, takes, gives, called):
        """One thing that it does."""
        arguments = "".join(f'<arg type="{kind}" direction="{way}"/>' for kinds, way in ((takes, "in"), (gives, "out")) for kind in kinds)
        node = Gio.DBusNodeInfo.new_for_xml(f'<node><interface name="{interface}"><method name="{method}">{arguments}</method></interface></node>')
        bus.register_object_with_closures2(path, node.interfaces[0], lambda _bus, sender, _p, _i, _m, args, reply: called(sender, args.unpack(), reply), None, None)
        Gio.bus_own_name_on_connection(bus, name, 0, None, None)

    def picture(sender, args, reply):
        """GNOME's answer comes later, by a signal."""
        handle = f"/org/freedesktop/portal/desktop/request/{sender[1:].replace('.', '_')}/{args[1]['handle_token']}"
        reply.return_value(GLib.Variant("(o)", (handle,)))
        shot = HOME / "shot #1 ñ.png"
        shot.write_text("a picture")
        result = (0, {"uri": GLib.Variant("s", shot.as_uri())}) if answer == "yes" else (1, {})
        GLib.timeout_add(20, lambda: bus.emit_signal(sender, handle, "org.freedesktop.portal.Request", "Response", GLib.Variant("(ua{sv})", result)) and False)

    def note(sender, args, reply):
        """Clicked or closed, after one that is of somebody else."""
        reply.return_value(GLib.Variant("(u)", (7,)))
        with notes.open("a") as file:
            print("notice:", *args[:5], file=file)

        def told(signal, kinds, *what):
            """To who gave it."""
            bus.emit_signal(None, "/org/freedesktop/Notifications", "org.freedesktop.Notifications", signal, GLib.Variant(kinds, what))

        def answered():
            """What the person does."""
            told("ActionInvoked", "(us)", 3, "default")
            if "click" in args[3]:
                told("ActivationToken", "(us)", 7, "a-token")
                told("ActionInvoked", "(us)", 7, "default")
            else:
                told("NotificationClosed", "(uu)", 7, 2)
        GLib.timeout_add(20, lambda: answered() or False)

    def activated(_sender, args, reply):
        """The terminal comes, with leave to take the keyboard."""
        with notes.open("a") as file:
            print("terminal:", args[0], file=file)
        reply.return_value(None)
    given("org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop", "org.freedesktop.portal.Screenshot", "Screenshot", ("s", "a{sv}"), ("o",), picture)
    given("org.freedesktop.Notifications", "/org/freedesktop/Notifications", "org.freedesktop.Notifications", "Notify",
          ("s", "u", "s", "s", "s", "as", "a{sv}", "i"), ("u",), note)
    given("org.gnome.Ptyxis", "/org/gnome/Ptyxis", "org.freedesktop.Application", "Activate", ("a{sv}",), (), activated)
    print("ready", flush=True)
    loop.run()


def asked():
    """What is asked of GNOME: a screenshot, with its yes and its no; and a notice, clicked and closed."""
    def run(*argv):
        """One of Kinobu's programs: how it ended, and what it said."""
        done = subprocess.run(["python3", "-X", "utf8", str(ROOT / "src/kinobu/run.py"), *argv], capture_output=True, text=True, check=False, timeout=15)
        return done.returncode, (done.stdout + done.stderr).strip().replace(str(HOME), "~")
    for answer in ("yes", "no"):
        gnome = subprocess.Popen([sys.executable, __file__, "desk", answer], stdout=subprocess.PIPE, text=True)
        gnome.stdout.readline()
        there = HOME / answer / "x.png"
        print(f"asked, {answer}:", run("screenshot", str(there)), there.is_file(), "left in its place:", (HOME / "shot #1 ñ.png").exists() and answer == "yes")
        if answer == "no":
            for summary, terminal in (("a click", "org.gnome.Ptyxis"), ("a click", "nothing.like.this"), ("closed", "org.gnome.Ptyxis"), ("nobody", "")):
                print("asked, a notice:", summary, run("notice", f"--summary={summary}", "--body=<b>a</b> & b", f"--terminal={terminal}", f"--id-file={HOME}/id"),
                      (HOME / "id").read_text().split()[0], end=" ")
            print("|", (HOME / "desk.txt").read_text().replace("\n", " | "))
        gnome.terminate()
        gnome.wait()
        gnome.stdout.close()


def half():
    """A window that fails while it is made: its app ends and it is told, for a key that does nothing explains nothing."""
    from kinobu import run as launcher
    from kinobu.apps import choices, iris, repair, shellext
    launcher.HALF, told, apps, run = 50, [], [], Adw.Application.run
    sys.__excepthook__ = lambda _kind, fault, _where: print("half,", fault)
    broken = mock.Mock(side_effect=ValueError("no more"))
    with mock.patch.object(launcher, "tell", told.append), mock.patch.object(choices.Choices, "finish", broken), \
            mock.patch.object(iris.FacePage, "face_page", broken), mock.patch.object(repair.Window, "show_state", broken), \
            mock.patch.object(shellext, "problem", return_value=""), mock.patch.object(repair.Gio, "bus_get_sync"), \
            mock.patch.object(Adw.Application, "run", lambda app, argv: (apps.append(app), run(app, argv))[1]), \
            mock.patch.object(Gio.Application, "get_default", lambda: apps[-1]):        # each one is a program of its own
        for name, args in (("grove", ["touchpad"]), ("grove", ["notices"]), ("grove", ["face"]), ("repair", ["sdb1"])):
            launcher.window(name, args)
            print("half,", name, args[0] + ":", told)


def trail():
    """Trail: the sheet with something odd in it; the same key again closes it."""
    from kinobu.apps import keys as app_module
    sheet = HOME / "sheet.tsv"
    sheet.write_text("Windows\tSuper + Shift + F  or  Alt + F4\tFiles & <folders>\nnothing\nApps\tSuper + Space\tVoice dictation (Handy)\n")

    def use(app, _argv):
        """What somebody does with it."""
        win = seen(app)
        draw(win, "trail")
        print("trail:", [one.replace("\u00a0", "_") for one in words(win)][-5:], "| big letters:", short(win), "| by keyboard:", by_keyboard(win))
        app.activate()
        print("trail, the key again:", app.get_windows())
    with mock.patch.object(app_module.sheet, "SHEET", sheet), mock.patch.object(app_module.sheet.shutil, "which", return_value=None):
        opened(app_module.main, [], use)


def sprout():
    """Sprout: its pages, two presses in a moment, an accent that no screen has, a pack with no logo of Ubuntu, and its end."""
    from kinobu.apps import welcome as app_module
    Gtk.Settings.get_default().props.gtk_icon_theme_name = "hicolor"
    start = Path(app_module.AUTOSTART)
    start.parent.mkdir(parents=True, exist_ok=True)
    start.write_text("")
    colour = mock.Mock(red=1.2, green=0.5, blue=-0.3)

    def use(app, _argv):
        """What somebody does with it."""
        win = seen(app)
        last = win.carousel.get_n_pages() - 1
        back, forward = (next(one for one in inside(win, Gtk.Button) if one.get_label() == app_module.t(text)) for text in ("back", "next"))

        def there(page):
            """It gets to that page, and the buttons are its own."""
            until(lambda: win.carousel.get_position() == page, f"page {page}")
            return back.get_sensitive(), forward.get_label(), "out of sight" not in str(by_keyboard(win))
        draw(win, "sprout-first")
        print("sprout, big letters:", short(win), "| by keyboard:", by_keyboard(win))
        print("sprout, the colour of its words:", app_module.colour(mock.Mock(get_color=lambda: colour)))
        print("sprout, Ubuntu's logo in a pack that has none:", inside(win, Adw.StatusPage)[2].get_paintable().get_icon_name())
        print("sprout, at first:", back.get_sensitive(), forward.get_label(), start.is_file())
        forward.emit("clicked")
        forward.emit("clicked")
        print("sprout, Next twice:", there(2))
        for _ in range(last - 1):
            forward.emit("clicked")
        print("sprout, one more than there are, before the last one is there:", there(last), win.get_visible())
        draw(win, "sprout-last")
        forward.emit("clicked")
        print("sprout, its end:", win.get_visible(), start.is_file())
    opened(app_module.main, [], use)


def in_sight(win):
    """What is under a window's breakpoints, which wait for a frame before they show it; wide again, for large letters make it narrow."""
    def shown():
        """Whether the keyboard gets there."""
        win.split.set_collapsed(False)
        one = win.split
        while one is not win:
            one.set_child_visible(True)
            one = one.get_parent()
        return win.child_focus(Gtk.DirectionType.TAB_FORWARD)
    until(shown, "what is in the window")


def startup():
    """The apps that open at the login: as others wrote them, each thing that can be done with one, and the two ways of adding another."""
    from kinobu.apps import grove, startup_page
    from kinobu.apps import startup as kept
    apps = HOME / ".local/share/applications"
    apps.mkdir(parents=True)
    for name, more in (("spotify", "Icon=spotify"), ("Ñandú", ""), ("notes", "Comment=x")):
        (apps / f"{name}.desktop").write_text(f"[Desktop Entry]\nType=Application\nName={name.capitalize()} & <co>\nExec=true --{name} %U\n{more}\n")
    folder = kept.FOLDER
    folder.mkdir(parents=True)
    (folder / "spotify.desktop").symlink_to(apps / "spotify.desktop")
    for name, rest_of_it in (("mine", "Name=Mine\nExec=sh -c \"sleep 10 && true --mine\""), ("gone", "Name=Gone\nExec=not-there"),
                             ("twice", "Name=Twice\nExec=true --spotify"), ("bad", "Name=Bad\nExec=true --bad\nthis is not a key"), ("off", "Name=Off\nExec=true --off\nHidden=true")):
        (folder / f"{name}.desktop").write_text(f"[Desktop Entry]\nType=Application\n{rest_of_it}\n")

    def use(app, argv):
        """What somebody does with it."""
        ask(argv)
        win = app.get_active_window()
        page = win.sections["startup"].page
        until(lambda: len(page.rows) == 6, "the list")

        def rows():
            """What the list says, in its order."""
            return [f"{row.get_title()}: {row.get_subtitle()}{' !' * row.warning.get_visible()}" for row in page.list if isinstance(row, startup_page.Row)]

        def row(name):
            """One of them."""
            return page.rows[folder / f"{name}.desktop"]
        in_sight(win)
        draw(win, "startup")
        print("startup:", rows())
        print("startup, big letters:", short(win), in_sight(win) or "| by keyboard:", by_keyboard(win), "| named:", Gtk.test_accessible_has_property(row("gone").switch, Gtk.AccessibleProperty.LABEL))
        print("startup, its command is shown:", {name: row(name).command.get_visible() for name in ("spotify", "mine", "twice")}, row("mine").command.get_text(),
              "| one not well written, only out:", row("bad").switch.get_sensitive(), row("bad").command.get_visible(), row("bad").out.get_sensitive())
        row("mine").set_expanded(True)
        row("mine").wait.set_value(20)
        row("mine").wait.set_value(25)
        row("off").switch.set_active(True)
        print("startup, while a wait is chosen:", kept.Entry(folder / "mine.desktop").command.wait, row("mine").wait.get_value())
        until(lambda: not row("mine").waiting, "the wait")
        print("startup, waits:", kept.Entry(folder / "mine.desktop").command, "| on:", rows()[3], "| still open:", row("mine").get_expanded())
        row("spotify").wait.set_value(5)
        row("spotify").save_wait()
        print("startup, a link:", (folder / "spotify.desktop").is_symlink(), (apps / "spotify.desktop").read_text().count("sleep"), kept.Entry(folder / "spotify.desktop").command)
        row("twice").switch.set_active(False)
        print("startup, only one of the two:", rows()[-1:], [one for one in rows() if one.startswith("Spotify")])
        command = row("mine").command
        for text in ("true 'a", "not-there", "cd /tmp && true"):
            command.set_text(text)
            command.emit("apply")
            print("startup, another command:", kept.Entry(folder / "mine.desktop").command.shown(), words(page.toasts)[-1:] if text != "cd /tmp && true" else "")
        command.set_text("half ty")
        (folder / "new.desktop").write_text("[Desktop Entry]\nType=Application\nName=New\nExec=true --new\n")
        until(lambda: len(page.rows) == 7, "one that somebody else puts")
        print("startup, half typed:", command.get_text(), "| another's:", rows()[3])
        with mock.patch.object(kept.whole, "write", side_effect=OSError(28, "no space")):
            row("new").switch.set_active(False)
            print("startup, not kept:", row("new").switch.get_active(), words(page.toasts)[-1:])
        with mock.patch.object(kept.Gio.File, "trash", lambda file, _stop: os.unlink(file.get_path())):
            row("new").out.emit("clicked")
        print("startup, taken out:", len(page.rows), (folder / "new.desktop").exists(), end=" ")
        next(one for one in inside(page.toasts, Gtk.Button) if one.get_label() == "Undo").emit("clicked")
        print("and back:", len(page.rows), kept.Entry(folder / "new.desktop").command.shown())

        dialog = startup_page.AppDialog(page)
        dialog.present(page)
        rest()
        there = [one.get_title() for one in dialog.list if "<co>" in one.get_title()]
        dialog.search.set_text("NANDU co")
        dialog.look_for()
        draw(win, "startup-add")
        print("startup, to be added:", there, "| looked for:", [one.get_title() for one in dialog.list if one.get_child_visible()], end=" ")
        dialog.search.set_text("nobody")
        dialog.look_for()
        print(dialog.stack.get_visible_child_name())
        dialog.search.set_text("nandu")
        dialog.search.emit("activate")
        until(lambda: folder / "Ñandú.desktop" in page.rows, "the app")
        print("startup, an app:", kept.Entry(folder / "Ñandú.desktop").command, row("Ñandú").get_expanded())
        dialog = startup_page.CommandDialog(page)
        dialog.present(page)
        rest()
        print("startup, a command: ready:", dialog.ready.get_sensitive(), end=" ")
        dialog.name.set_text("Copy <my> notes")
        dialog.command.set_text("cp 'a")
        dialog.ready.emit("clicked")
        print(dialog.ready.get_sensitive(), dialog.wrong.get_label(), end=" ")
        draw(win, "startup-command")
        dialog.command.set_text("cd ~ && true $HOME")
        print(dialog.wrong.get_visible())
        dialog.ready.emit("clicked")
        until(lambda: folder / "copy-my-notes.desktop" in page.rows, "the command")
        print("startup, added:", [one for one in rows() if one.startswith("Copy")], kept.Entry(folder / "copy-my-notes.desktop").command.line)
        row("mine").wait.set_value(3)
        win.close()
        print("startup, closed at once:", kept.Entry(folder / "mine.desktop").command.wait)
    opened(grove.main, ["startup"], use)


def grove():
    """Grove: a section is made when it is seen, a second call brings another one, and each page is told when it is looked at and when not."""
    from kinobu import look as engine
    from kinobu.apps import grove as app_module
    from kinobu.apps import iris, ripple
    from kinobu.apps import ripple_settings as kept
    library, state = HOME / "libkinobu-scroll.so", {"touchpad": True}
    library.write_text("")

    def use(app, argv):
        """What somebody does with it."""
        ask(argv)
        win = app.get_active_window()
        until(lambda: win.get_width() > 0, "the window")
        win.is_active = win.get_visible                             # nobody uses a window of Broadway
        print("grove:", [win.column.get_item(at).get_title() for at in range(len(app_module.SECTIONS))], "| made:", [*win.sections], "| seen:", win.split.get_content().get_tag())
        for words_of in (["touchpad"], ["look", "icons"], ["nothing"], [], ["face"], ["notices"], ["startup"]):
            ask(["grove", *words_of])
            in_sight(win)
            now = win.split.get_content()
            print("grove, asked for", *words_of, "|", now.get_tag(), now.page.tabs and now.page.tabs.get_visible_child_name(), "windows:", len(app.get_windows()),
                  "in the column:", win.column.get_selected_item().get_title(), "| in use:", [name for name, one in win.sections.items() if one.page.in_use()])
            draw(win, f"grove-{now.get_tag()}")
            print("grove, big letters:", short(win), in_sight(win) or "| by keyboard:", by_keyboard(win))
        print("grove, with the arrows:", *(win.column.set_selected(at) or win.split.get_content().get_tag() for at in range(5)))
        look, touchpad = win.sections["look"], win.sections["touchpad"].page
        win.split.set_collapsed(True)
        win.narrow(True)
        ask(["grove", "look"])
        print("grove, narrow: the tabs below:", look.tabs.get_reveal(), look.bar.get_title_widget(), "| the page over the column:", win.split.get_show_content(), end=" ")
        win.split.set_show_content(False)
        win.column.set_selected(1)
        print("| an arrow brings nothing:", win.split.get_show_content(), end=" ")
        win.column.emit("activated", 0)
        print("| a press does:", win.split.get_show_content(), win.split.get_content().get_tag())
        win.narrow(False)
        print("grove, wide again:", look.tabs.get_reveal(), look.bar.get_title_widget() is look.above)
        touchpad.scale.set_value(65)
        card = next(one for one in look.page.theme_cards if one.theme["id"] == "nord")
        card.button.emit("clicked")
        win.close()
        print("grove, closed while a theme is put:", win.get_visible(), len(app.get_windows()), "| the speed that was being moved:", kept.scroll_speed())
        until(lambda: not app.get_windows(), "the end of it")
        print("grove, and it is put:", engine.current()[0])
    with mock.patch.object(ripple, "LIBRARY", library), mock.patch.object(kept, "LIBRARY", library), mock.patch.object(ripple, "has_touchpad", lambda: state["touchpad"]), \
            mock.patch.object(iris, "infrared", lambda: ""):
        opened(app_module.main, [], use)


def turned(path, width, height):
    """A photo made with the camera on its side: it says so, and its dots are as they came."""
    GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, width, height).savev(str(path), "jpeg", [], [])
    raw = path.read_bytes()
    side = b"Exif\0\0II*\0" + struct.pack("<IHHHIHHI", 8, 1, 0x112, 3, 1, 6, 0, 0)
    path.write_bytes(raw[:2] + b"\xff\xe1" + struct.pack(">H", len(side) + 2) + side + raw[2:])
    return path


def seasons():
    """The look with things of the person's that are not right, each page, a second call, and a theme put on."""
    from kinobu import look as engine
    from kinobu.apps import seasons_drawn as drawn
    nord = Path(engine.SYSTEM_THEMES, "nord/theme.toml").read_text()
    for name, text in (("wrong", nord.replace('name = "Nord"', "name = 3")), ("ended", nord.replace('"nord"', '"nord\\u0000"')), ("rock", nord.replace('"Nord"', '"Rock & <Roll>"'))):
        folder = Path(engine.USER_THEMES, name)
        folder.mkdir(parents=True)
        (folder / "theme.toml").write_text(text)
    cursors = HOME / ".local/share/icons/Short/cursors"
    cursors.mkdir(parents=True)
    whole = Path("/usr/share/icons/Yaru/cursors/left_ptr").read_bytes()
    for name, size in (("left_ptr", len(whole) - 100), ("pointer", 30), ("text", 0)):
        (cursors / name).write_bytes(whole[:size])
    os.makedirs(HOME / ".local/share/icons/Pipe/cursors")
    for name in ("index.theme", "cursors/left_ptr", "cursors/pointer"):
        os.mkfifo(HOME / ".local/share/icons/Pipe" / name)          # who opens it waits for ever
    said = []
    toast = Adw.ToastOverlay.add_toast
    with mock.patch.object(Adw.ToastOverlay, "add_toast", lambda overlay, one: (said.append((one.get_title(), one.get_use_markup())),
                                                                              toast(overlay, one))[1]):
        def use(app, argv):
            """What somebody does with it."""
            win = on_it(app, argv)
            page = win.page
            print("said:", said)
            print("cards:", sorted(card.theme["id"] for card in page.theme_cards))
            pages = [page.stack.get_visible_child_name()]
            packs = page.pages[0].cards
            print("samples of a page that nobody sees:", sum(card.drawn_for is not None for card in packs))
            for tab in ("themes", "icons", "cursors", "fonts", "wallpapers", "sounds"):
                page.stack.set_visible_child_name(tab)
                rest()
                draw(win, f"seasons-{tab}")
            until(lambda: all(card.drawn_for for card in packs), "the icons")
            photo = turned(HOME / "photo.jpg", 3000, 1500)
            here, broken = page.pages[3].cards[:2]
            here.path, broken.path = str(photo), str(HOME / "none.jpg")
            page.stack.set_visible_child_name("wallpapers")
            for card in (here, broken):
                card.canvas.queue_draw()
            until(lambda: len(drawn.PICTURES.there) == 2, "the photo")
            read = drawn.PICTURES.there
            print("a photo that was turned:", read[str(photo)].get_width(), read[str(photo)].get_height(), "one that is gone:", read[broken.path])
            ask(["grove"])
            pages.append(page.stack.get_visible_child_name())
            ask(["grove", "look", "icons"])
            print("pages:", *pages, page.stack.get_visible_child_name(), "windows:", len(app.get_windows()))
            rock = next(card for card in page.theme_cards if card.theme["id"] == "rock")
            rock.button.emit("clicked")
            print("while it works:", rock.more.get_sensitive(), rock.button.get_sensitive())
            until(lambda: engine.current()[0] == "rock" and not page.working, "the theme")
            rest()
            print("applied:", [one for one in said if "Rock" in one[0]], engine.current(), "in use:", rock.badge.get_visible())
        opened(section("look"), ["cursors"], use)


def pressed():
    """The look: each control that is a switch or a number is pressed once, and stays as it was put; and what others change is seen."""
    from kinobu import look as engine
    from kinobu.apps import seasons as app_module
    from kinobu.apps import seasons_wallpapers as walls
    from kinobu.apps import wallhaven
    engine.apply("nord")
    bell = HOME / "bell.ogg"
    bell.write_bytes(b"OggS")
    engine.pick_sound("login", str(bell))
    asked = []

    def noted(name):
        """One of the engine's functions, that says what it is asked for."""
        real = getattr(engine, name)
        return mock.patch.object(engine, name, lambda *args, **more: (asked.append((name, *args, more)), real(*args, **more))[1])

    def use(app, argv):
        """What somebody does with it."""
        win = on_it(app, argv)
        page = win.page
        icons, _cursors, fonts, _walls, sounds = page.pages

        def press(what, act, now):
            """Once; then, how many things were asked for, and how it is."""
            asked.clear()
            act()
            until(lambda: not page.working, what)
            rest(0.02)
            print(f"{what}:", len(asked), now())
        press("icons of their own", lambda: icons.follow.row.set_active(False), lambda: (bool(engine.read_look()["icons"]), icons.follow.row.get_active()))
        press("icons of the theme", lambda: icons.follow.row.set_active(True), lambda: (bool(engine.read_look()["icons"]), icons.follow.row.get_active()))
        press("fonts of their own", lambda: fonts.follow.row.set_active(False), fonts.follow.row.get_active)
        size = fonts.groups[0].size
        press("larger letters", lambda: size.set_value(13), lambda: (engine.read_look()["interface_font"].rsplit(" ")[-1], size.get_value()))
        login = sounds.groups[0]
        press("no sound", lambda: login.switch.set_active(False), lambda: (engine.read_look()["login_sound"], login.switch.get_active()))
        press("panels", lambda: page.panels.set_active(False), lambda: (engine.read_look()["panels"], page.panels.get_active()))

        def card(name):
            """The card of a theme."""
            return next(one for one in page.theme_cards if one.theme["id"] == name)
        card("gruvbox").chips["light"].set_active(True)
        engine.apply("nord", "snow-storm")
        engine.pick(interface_font="Ubuntu Sans 15")
        until(lambda: card("nord").palette == "snow-storm" and size.get_value() == 15, "what somebody else changed")
        engine.settings("org.gnome.desktop.interface").set_string("font-name", "Ubuntu Sans 17")
        page.look()
        print("a font of GNOME's Settings:", size.get_value(), fonts.follow.row.get_active())
        print("what others did is seen: in use:", not card("nord").button.get_sensitive(), "| another palette can be chosen, and stays:", end=" ")
        card("nord").chips["polar-night"].set_active(True)
        page.refresh()
        print(card("nord").palette, card("nord").button.get_sensitive())
        engine.new_theme("nord", "Mine")
        page.reload_themes()
        print("the cards again:", card("nord").palette, card("gruvbox").palette, card("mine").palette)
        engine.settings("org.gnome.desktop.interface").set_string("color-scheme", "prefer-dark")
        engine.apply("mine", "snow-storm")
        engine.settings("org.gnome.desktop.interface").set_string("color-scheme", "prefer-dark")
        page.refresh()
        editor = app_module.ColourEditor(page, engine.load("mine"), "snow-storm")
        editor.present(win)
        editor.edits["snow-storm"]["accent"] = "#3B5B8A"
        press("a colour of the light palette, with GNOME in dark", lambda: editor.on_save(None),
              lambda: (engine.load("mine")["palettes"]["snow-storm"]["accent"], engine.current(), engine.mode_now(), card("mine").palette))

        slow, second = threading.Event(), HOME / "second.png"
        for picture in (HOME / "first.png", second):
            GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 8, 8).savev(str(picture), "png", [], [])
        there = {"id": "slow", "resolution": "1x1", "url": "", "thumb": ""}
        with mock.patch.object(wallhaven, "search", lambda *_args: ([], None)), \
                mock.patch.object(wallhaven, "download", lambda one, _to: str(second) if one["id"] == "quick" else slow.wait(20) and str(HOME / "first.png")):
            finder = walls.WallhavenWindow(page)
            finder.present()
            asked.clear()
            finder.use(there, 0)
            finder.use({**there, "id": "quick"}, 0)
            until(lambda: page.working == 1, "the second picture")
            slow.set()
            until(lambda: not page.working, "the first picture")
            print("of two pictures, the last one that was asked for:", Path(engine.read_look()["wallpapers"][0]).name, len(asked))
            slow.clear()
            finder.use(there, None)
            win.close()
            rest()
            print("closed too soon:", win.get_visible(), finder.get_visible(), len(app.get_windows()), end=" ")
            slow.set()
            until(lambda: not app.get_windows(), "the end of it")
            print("and what was asked for is done:", {Path(one).name for one in engine.read_look()["wallpapers"]})
    with noted("pick"), noted("pick_sound"), noted("change_theme"):
        opened(section("look"), [], use)


def kept():
    """The look: what was edited is not lost, a cut in the connection has a way on, and it can be used with the keyboard, with a screen
    reader and in a small screen."""
    from kinobu import look as engine
    from kinobu.apps import seasons as app_module
    from kinobu.apps import seasons_wallpapers as walls
    from kinobu.apps import wallhaven
    engine.apply("nord")
    mine = Path(engine.USER_THEMES, engine.new_theme("nord", "Mine " + "of a very long name " * 4))
    engine.settings("org.gnome.desktop.interface").set_double("text-scaling-factor", 1.5)

    def use(app, argv):
        """What somebody does with it."""
        win = on_it(app, argv)
        page = win.page
        print("its least width, with a long name and large letters:", page.measure(Gtk.Orientation.HORIZONTAL, -1)[0] <= win.props.width_request)
        named = [one for one in inside(win, Gtk.Button) if one.get_mapped() and one.get_label() == "Apply" or "palette-chip" in one.get_css_classes()]
        print("named for who does not see:", len(named) > 20, all(Gtk.test_accessible_has_property(one, Gtk.AccessibleProperty.LABEL) for one in named))

        page.stack.set_visible_child_name("icons")
        rest()
        card = next(one for one in page.pages[0].cards if not one.button.get_sensitive() or one.button.get_visible())
        page.pages[0].follow.row.set_active(False)
        until(lambda: not page.working, "icons of their own")
        rest()
        card.button.grab_focus()
        card.button.emit("clicked")
        until(lambda: not page.working, "the icons")
        rest()
        near = win.get_focus()
        print("used with the keyboard, it goes on beside it:", card.button.get_visible(), near is not None and near.get_ancestor(Gtk.FlowBox) is not None)

        theme = engine.load(mine.name)
        editor = app_module.ColourEditor(page, theme, "polar-night")
        editor.present(win)
        rest()
        print("the editor's least height:", editor.get_child().measure(Gtk.Orientation.VERTICAL, -1)[0] < 420, "to be closed:", editor.get_can_close())
        blue = Gdk.RGBA()
        blue.parse("#88AAFF")
        editor.buttons["accent"].set_rgba(blue)
        editor.close()
        rest()
        asks = inside(win, Adw.AlertDialog)[0]
        print("closed with changes, it asks:", asks.get_heading())
        asks.emit("response", "keep")
        asks.force_close()
        rest()
        mine.chmod(0o500)
        editor.save.emit("clicked")
        until(lambda: not page.working, "what cannot be saved")
        rest()
        print("not saved:", editor.status.get_label().split(":")[:2], editor.edits["polar-night"], editor.save.get_sensitive(), editor.get_can_close())
        mine.chmod(0o700)
        editor.side_buttons["left"].set_active(True)
        editor.save.emit("clicked")
        until(lambda: not page.working, "the colours")
        rest(0.4)
        made = engine.load(mine.name)
        print("saved:", made["palettes"]["polar-night"]["accent"], engine.button_side(made), len(inside(win, app_module.ColourEditor)))

        cut, one = wallhaven.WallhavenError("wh_offline", "no connection"), {"id": "one", "resolution": "3840x2160", "url": "", "thumb": "", "size": 1}
        answers = [cut, ([one], (2, "")), cut, ([one], None)]

        def search(*_args):
            """Now it is there, now it is not."""
            said = answers.pop(0)
            if isinstance(said, Exception):
                raise said
            return said
        with mock.patch.object(wallhaven, "search", search), mock.patch.object(wallhaven, "thumbnail", mock.Mock(side_effect=cut)), \
                mock.patch.object(wallhaven, "full", mock.Mock(side_effect=cut)):
            finder = walls.WallhavenWindow(page)
            finder.present()
            until(lambda: not finder.busy and len(answers) == 3, "the first answer")
            print("cut:", finder.stack.get_visible_child_name(), finder.again.get_visible(), end=" ")
            finder.again.emit("clicked")
            until(lambda: not finder.busy and len(answers) == 2, "the second")
            print("again:", finder.stack.get_visible_child_name(), len(inside(finder.grid, walls.WallhavenCard)), end=" ")
            finder.more.emit("clicked")
            until(lambda: not finder.busy and len(answers) == 1, "the third")
            print("more, cut:", finder.more.get_visible(), end=" ")
            finder.more.emit("clicked")
            until(lambda: not finder.busy and not answers, "the last")
            print("again:", len(inside(finder.grid, walls.WallhavenCard)), finder.more.get_visible())
            picture = inside(finder.grid, walls.WallhavenCard)[0].get_first_child()
            print("a picture, by the keyboard:", picture.get_focusable(), end=" ")
            picture.emit("clicked")
            large = finder.get_visible_dialog()
            until(large.failed.get_revealed, "why it does not come")
            print("large:", large.failed.get_title(), large.failed.get_button_label())
        finder.destroy()
        win.destroy()
    opened(section("look"), [], use)


def gate():
    """Gate with a short, a long and an enormous text: its size from the first moment, and what answers and what does not."""
    from kinobu.apps import gate as m
    m.Adw.ApplicationWindow.add_tick_callback = lambda win, first, *_: first(win, None)       # nobody looks at Broadway: it has no frames
    app = Adw.Application(application_id="os.kinobu.Trial")
    app.register(None)
    for lines in (1, 8, 30, 3000):
        text = "\n".join(f"rm -r ~/folder/{n}" for n in range(lines))
        win = m.build(app, m.parse(["--agent=Claude Code", "--question=needs you", "--allow=Allow", "--deny=Deny", "--terminal=In terminal", "--countdown=%s s",
                                    "--more=There is more below", "--tool=Bash", f"--detail={text}"]))
        until(lambda win=win: win.get_height() > 0, "gate")
        box, below = inside(win, Gtk.ScrolledWindow)[0], [one for one in inside(win, Gtk.Label) if "more below" in one.get_label()][0]
        first = box.get_height()
        rest(0.3)
        words = (inside(box, Gtk.TextView) or inside(box, Gtk.Label))[0]
        said = words.get_buffer().props.text if isinstance(words, Gtk.TextView) else words.get_label()
        allow = inside(win, Gtk.Button)[-3]
        allow.emit("clicked")                  # a click that was on its way
        print(f"gate, {lines} lines: whole: {said == text} its size at once: {box.get_height() == first} more below: {below.get_visible()}",
              "with the keyboard:", win.get_focus(), "too soon:", repr(win.answer))
        draw(win, f"gate-{lines}")
        win.destroy()
    m.QUIET = 100
    # What is typed for another window: Tab, Tab, a letter, Enter
    win = m.build(app, m.parse(["--agent=Claude Code", "--question=needs you", "--allow=Allow", "--deny=Deny", "--terminal=In terminal", "--countdown=%s s", "--detail=ls"]))
    until(lambda: win.get_height() > 0, "gate")
    rest(0.2)

    def key(name, state=0):
        """Pressed, as GTK does it after the window's own."""
        code = Gdk.keyval_from_name(name)
        if not win.on_key(None, code, 0, Gdk.ModifierType(state)) and name == "Tab":
            win.child_focus(Gtk.DirectionType.TAB_FORWARD)
        has = win.get_focus()
        return has.get_label() if isinstance(has, Gtk.Button) else type(has).__name__
    print("gate, by keyboard:", [key("Tab") for _ in range(5)], end=" ")
    print("a letter:", key("d"), "Ctrl+C:", key("Tab"), key("c", Gdk.ModifierType.CONTROL_MASK), "Space:", key("space"))
    allow = next(one for one in inside(win, Gtk.Button) if one.get_label() == "Allow")
    allow.grab_focus()
    key("d")
    allow.emit("clicked")
    print("gate, just after a letter:", repr(win.answer), end=" ")
    rest(0.15)
    allow.emit("clicked")
    print("a moment later:", win.answer)
    for name, text in (("tabs", "a" + "\t" * 50 + "b"), ("hexadecimal", "0123456789abcdef" * 1250), ("a carriage return", "")):
        file = HOME / "asked.txt"
        file.write_bytes(text.encode() or b"rm x\rls\r\nend")
        began = time.monotonic()
        args = m.parse(["--agent=Claude Code", "--question=needs you", "--allow=Allow", "--deny=Deny", "--countdown=%s s", f"--detail-file={file}"])
        win = m.build(app, args)
        until(lambda win=win: win.get_height() > 0, "gate")
        rest(0.1)
        print(f"gate, {name}: in time: {time.monotonic() - began < 2} its width: {win.get_width() < 700}", repr(args.detail) if not text else "")
        win.destroy()


def willow():
    """Willow's capsule over the talk of the unit tests, that has no microphone, no voice, no Claude Code and a clock of its own."""
    from kinobu.apps.willow_capsule import Capsule
    from kinobu.willow import desk
    from kinobu.willow.tools import Plan
    from tests.unit.test_willow_talk import Base
    test = Base()
    test.setUp()
    app, talk = Adw.Application(application_id="os.kinobu.Voice"), test.talk
    app.register(None)
    capsule = Capsule(app, talk, print)
    talk.connect("state", lambda _talk, state: capsule.set_visible(False) if state == "closed" else capsule.get_visible() or capsule.come())
    bar, entry, orb = capsule.bar, capsule.bar.typing.entry, capsule.bar.get_first_child()

    def named(widget):
        """What it is for whoever cannot see it."""
        return Gtk.test_accessible_has_property(widget, Gtk.AccessibleProperty.LABEL)

    def keyboard():
        """What has it."""
        rest()
        has = capsule.get_focus()
        return "nothing" if has is None else "orb" if has is orb else "entry" if has is entry.get_delegate() else has.get_tooltip_text() or type(has).__name__

    test.be("listening")
    until(lambda: capsule.get_width() > 0, "the capsule")
    draw(capsule, "willow-listening")
    print("buttons with neither a text nor a name:", [one.get_icon_name() for one in inside(capsule, Gtk.Button) if not (named(one) or inside(one, Gtk.Label))])
    bar.mic.grab_focus()
    talk.note = "a word"
    talk.refresh()
    print("a word under its line leaves the keyboard on:", keyboard())
    capsule.set_focus(None)

    capsule.on_letter(None, "D")
    entry.set_text("Dentista el lunes con la doctora Ruiz, calle")
    print("typing:", talk.state, keyboard())
    draw(capsule, "willow-typing")
    for muted in (True, False):                # the button of a headset
        test.muted["SOURCE"] = muted
        talk.sound.look()
        print("  the microphone is", "muted:" if muted else "heard again:", talk.state, repr(entry.get_text()), keyboard())
    test.clock += 600
    talk.sound.look()
    print("ten minutes looking for the address:", talk.state, repr(entry.get_text()))
    talk.happens("key")
    print("the key:", talk.state, repr(entry.get_text()), keyboard())
    capsule.on_letter(None, "D")
    entry.set_text("")
    test.clock += 61
    talk.sound.look()
    print("a minute with nothing in the entry:", talk.state)

    talk.happens("key")
    talk.order("Baja el sonido y borra las fotos")
    talk.comes(desk.Card(Plan(None, "¿Borro 40 fotos?", tuple(f"foto {n}.jpg" for n in range(40))), threading.Event()))
    test.quiet()
    question = capsule.words.question()
    capsule.on_touch()
    yes = capsule.get_focus() is question.first
    place = inside(question, Gtk.ScrolledWindow)[0].get_vadjustment()
    until(lambda: place.get_upper() > 300, "its list")
    place.set_value(200)
    draw(capsule, "willow-card")
    talk.asking.note = "a cough"
    talk.refresh()
    capsule.words.on_did(talk, desk.Deed("sound", "El sonido, al 30 %", None), "")
    rest()
    print("a card, with a cough and another tool that ends:", yes, capsule.words.question() is question, capsule.get_focus() is question.first,
          place.get_value())
    talk.choose("yes")
    print("after its yes:", capsule.words.question(), [one.get_label() for one in inside(capsule.words.card, Gtk.Label)][:1])
    talk.happens("close")
    capsule.destroy()
    test.doCleanups()


def ask(argv):
    """An app called as its wrapper calls it: the first time opens nothing, for it is open here; it is asked for what it wants."""
    call = subprocess.Popen([sys.executable, "-X", "utf8", str(ROOT / "src/kinobu/run.py"), *argv])
    until(lambda: call.poll() is not None, f"the call {argv}")
    rest()


if __name__ == "__main__":
    globals()[sys.argv[1]]()
