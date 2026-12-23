"""The windows of Kinobu's apps, opened and used in the session of windows.sh. Each case is a function here; it prints what it saw,
and tests/unit/test_windows.py says what it has to be. Usage: windows.py CASE [FOLDER FOR PICTURES]"""

import os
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
from gi.repository import Adw, GLib, Gsk, Gtk  # noqa: E402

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


def seasons():
    """Seasons with things of the person's that are not right, each page, a second call, and a theme put on."""
    from kinobu.apps import seasons as app_module
    from kinobu.apps import theme as engine
    nord = Path(engine.SYSTEM_THEMES, "nord/theme.toml").read_text()
    for name, text in (("wrong", nord.replace('name = "Nord"', "name = 3")), ("rock", nord.replace('"Nord"', '"Rock & <Roll>"'))):
        folder = Path(engine.USER_THEMES, name)
        folder.mkdir(parents=True)
        (folder / "theme.toml").write_text(text)
    cursors = HOME / ".local/share/icons/Short/cursors"
    cursors.mkdir(parents=True)
    whole = Path("/usr/share/icons/Yaru/cursors/left_ptr").read_bytes()
    for name, size in (("left_ptr", len(whole) - 100), ("pointer", 30), ("text", 0)):
        (cursors / name).write_bytes(whole[:size])
    said = []
    toast = Adw.ToastOverlay.add_toast
    with mock.patch.object(Adw.ToastOverlay, "add_toast", lambda overlay, one: (said.append((one.get_title(), one.get_use_markup())),
                                                                              toast(overlay, one))[1]):
        def use(app, argv):
            """What somebody does with it."""
            ask(argv)
            win = app.get_active_window()
            until(lambda: win.get_width() > 0, "the window")
            print("said:", said)
            print("cards:", sorted(card.theme["id"] for card in win.theme_cards))
            pages = [win.stack.get_visible_child_name()]
            for page in ("themes", "icons", "cursors", "fonts", "wallpapers", "sounds"):
                win.stack.set_visible_child_name(page)
                rest()
                draw(win, f"seasons-{page}")
            ask(["seasons"])
            pages.append(win.stack.get_visible_child_name())
            ask(["seasons", "--page", "icons"])
            print("pages:", *pages, win.stack.get_visible_child_name(), "windows:", len(app.get_windows()))
            rock = next(card for card in win.theme_cards if card.theme["id"] == "rock")
            rock.button.emit("clicked")
            print("while it works:", rock.more.get_sensitive(), rock.button.get_sensitive())
            until(lambda: engine.current()[0] == "rock" and not win.working, "the theme")
            rest()
            print("applied:", [one for one in said if "Rock" in one[0]], engine.current(), "in use:", rock.badge.get_visible())
        opened(app_module.main, ["--page", "cursors"], use)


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
