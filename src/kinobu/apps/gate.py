# Kinobu approval window. Written by Kinobu: rewritten on every run.
# kinobu-notify opens it when Claude Code asks for a permission, and Willow for its questions while its own window is not
# in sight. It prints "allow" (or the number of one of its choices) or "deny"; closing it, Esc, "In terminal" or the countdown print nothing, so the agent's own
# prompt in the terminal decides. "In terminal" also brings that terminal to the front. Every text comes translated from kinobu-notify.
import argparse
import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango

from kinobu.tools.notify import given, seen

CSS = """
window.kinobu-approve { border: 2px solid var(--accent-bg-color); border-radius: 15px; }
.kinobu-approve .kinobu-icon { color: var(--accent-color); }
.kinobu-approve .kinobu-agent { color: var(--accent-color); }
.kinobu-approve .kinobu-project { padding: 3px 12px; border-radius: 999px;
  background-color: color-mix(in srgb, var(--accent-bg-color) 15%, transparent); }
.kinobu-approve .kinobu-card { padding: 12px 14px; border-left: 3px solid var(--accent-bg-color); }
.kinobu-approve .kinobu-detail, .kinobu-approve .kinobu-detail text { background: none; font-size: 95%; }
.kinobu-approve button.kinobu-choice { font-weight: bold; padding: 8px 14px; }
.kinobu-approve button.kinobu-terminal { background-color: var(--warning-bg-color); color: var(--warning-fg-color); }
.kinobu-approve button.kinobu-allow { background-color: var(--success-bg-color); color: var(--success-fg-color); }
.kinobu-approve button.kinobu-deny { background-color: var(--destructive-bg-color); color: var(--destructive-fg-color); }
"""


def parse(argv=None):
    p, texts = argparse.ArgumentParser(prog="gate"), given()
    for name in ("agent", "project", "tool", "detail", "question", "allow", "deny", "terminal",
                 "countdown", "title", "more"):
        p.add_argument("--" + name, default=texts.get(name, ""))
    p.add_argument("--timeout", type=int, default=45)
    p.add_argument("--terminal-app", default="")   # the agent's terminal (app id), for "In terminal"
    p.add_argument("--detail-file", default="")    # a long detail
    p.add_argument("--choice", action="append", default=[])    # in place of "allow", a button each: it prints which, from 1
    args = p.parse_args(argv)
    if args.detail_file:                           # if it cannot be read, no window: a yes must be to the whole of it
        args.detail = Path(args.detail_file).read_text(encoding="utf-8")
    for name in ("project", "tool", "detail"):     # what others write: what cannot be seen in it is seen here
        setattr(args, name, seen(getattr(args, name)))
    return args


def line(text, css, **kwargs):
    """A text that never makes the window wider: it goes on below."""
    return Gtk.Label(label=text, css_classes=css, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, max_width_chars=1, hexpand=True, **kwargs)


def whole(text, more):
    """All of it, with its bar always in sight when it does not fit, and a line below until its end is reached."""
    view = Gtk.TextView(editable=False, cursor_visible=False, accepts_tab=False, wrap_mode=Gtk.WrapMode.WORD_CHAR,
                        css_classes=["monospace", "kinobu-detail"])
    view.get_buffer().set_text(text)
    scroll = Gtk.ScrolledWindow(child=view, propagate_natural_height=True, max_content_height=220, hscrollbar_policy=Gtk.PolicyType.NEVER)
    below = Gtk.Label(label=f"↓ {more}", css_classes=["warning", "caption-heading"], visible=False)
    place = scroll.get_vadjustment()

    def look(*_):
        if place.get_upper() > place.get_page_size() + 2 and scroll.get_overlay_scrolling():
            GLib.idle_add(lambda: scroll.set_overlay_scrolling(False))       # not while its size is being given
        below.set_visible(bool(more) and place.get_value() + place.get_page_size() < place.get_upper() - 2)

    place.connect("changed", look)
    place.connect("value-changed", look)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    box.append(scroll)
    box.append(below)
    return box


# Terminals that are GApplications: activated over D-Bus (as Echo's notices do)
GAPPS = {"org.gnome.Ptyxis": "/org/gnome/Ptyxis", "org.gnome.Terminal": "/org/gnome/Terminal"}


def go_to_terminal(app_id):
    """Brings the agent's terminal to the front, on whatever workspace it is. The activation
    token comes from this click, so GNOME lets the terminal take the focus."""
    if not app_id:
        return
    try:
        token = Gdk.Display.get_default().get_app_launch_context().get_startup_notify_id(None, []) or ""
    except (GLib.Error, TypeError):
        token = ""
    data = {"activation-token": GLib.Variant("s", token), "desktop-startup-id": GLib.Variant("s", token)}
    try:
        if app_id in GAPPS:
            Gio.bus_get_sync(Gio.BusType.SESSION).call_sync(
                app_id, GAPPS[app_id], "org.freedesktop.Application", "Activate",
                GLib.Variant("(a{sv})", (data,)), None, Gio.DBusCallFlags.NONE, 5000, None)
        else:
            info = Gio.DesktopAppInfo.new(f"{app_id}.desktop")
            if info:
                ctx = Gio.AppLaunchContext()
                ctx.setenv("XDG_ACTIVATION_TOKEN", token)
                ctx.setenv("DESKTOP_STARTUP_ID", token)
                info.launch([], ctx)
    except GLib.Error:
        pass



def build(app, args):
    provider = Gtk.CssProvider()
    provider.load_from_string(CSS)
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider,
                                              Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    win = Adw.ApplicationWindow(application=app, title=f"Gate · {args.title}",
                                default_width=540, resizable=False)
    win.add_css_class("kinobu-approve")    # added: css_classes= would drop "background"
    win.answer = ""

    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=8,
                  margin_bottom=20, margin_start=24, margin_end=24)
    box.append(Gtk.Image(icon_name="security-high-symbolic", pixel_size=48,
                         css_classes=["kinobu-icon"]))
    heading = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER)
    heading.append(Gtk.Label(label=args.agent, css_classes=["title-2", "kinobu-agent"]))
    heading.append(Gtk.Label(label=args.question, css_classes=["title-2"]))
    box.append(heading)
    if args.project:
        project = Gtk.Box(spacing=6, halign=Gtk.Align.CENTER, css_classes=["kinobu-project"])
        project.append(Gtk.Image(icon_name="folder-symbolic"))
        project.append(Gtk.Label(label=args.project, ellipsize=Pango.EllipsizeMode.MIDDLE, max_width_chars=48))
        box.append(project)

    card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=6,
                   css_classes=["card", "kinobu-card"])
    card.append(line(args.tool or "Tool", ["heading"], xalign=0))
    if args.detail:
        card.append(whole(args.detail, args.more))
    box.append(card)

    countdown = Gtk.Label(css_classes=["dim-label", "caption"], margin_top=4)
    box.append(countdown)

    buttons = Gtk.Box(spacing=10, homogeneous=True, margin_top=4)
    yeses = [(label, str(number), "kinobu-allow") for number, label in enumerate(args.choice, 1)]
    for label, answer, css in (*(yeses or [(args.allow, "allow", "kinobu-allow")]),
                               (args.terminal, "", "kinobu-terminal"),
                               (args.deny, "deny", "kinobu-deny")):
        if not label:                          # Willow has no terminal to go to
            continue
        button = Gtk.Button(label=label, css_classes=["pill", "kinobu-choice", css])
        button.connect("clicked", lambda _b, a=answer, c=css: finish(a, c == "kinobu-terminal"))
        buttons.append(button)
    box.append(buttons)

    view = Adw.ToolbarView()
    view.add_top_bar(Adw.HeaderBar(title_widget=Adw.WindowTitle(title="Gate",
                                                               subtitle=args.title)))
    view.set_content(box)
    win.set_content(view)

    # The window takes the keyboard from whatever the user was doing. Two guards so a key or a
    # click already on its way never answers: no button starts with the focus (Space and Enter
    # do nothing until Tab chooses one), and nothing counts during the first moment on screen,
    # that begins when it is drawn: with the computer busy, later than when it is asked for.
    ready = [False]

    def finish(answer, to_terminal=False):
        if not ready[0]:
            return
        win.answer = answer
        if to_terminal:
            go_to_terminal(args.terminal_app)
        win.close()

    left = [max(args.timeout, 1)]

    def tick():
        countdown.set_label(args.countdown.replace("%s", str(left[0])))
        left[0] -= 1
        if left[0] < 0:
            win.close()
            return False
        return True

    tick()
    GLib.timeout_add_seconds(1, tick)
    esc = Gtk.ShortcutController()
    esc.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string("Escape"),
                                      Gtk.CallbackAction.new(lambda *_: win.close() or True)))
    win.add_controller(esc)
    win.present()
    win.set_focus(None)
    GLib.idle_add(lambda: win.set_focus(None) and False)
    win.add_tick_callback(lambda *_: GLib.timeout_add(800, lambda: ready.__setitem__(0, True) and False) and GLib.SOURCE_REMOVE)
    return win


def main(argv=None):
    args = parse(argv)
    app = Adw.Application(application_id="os.kinobu.Approve",
                          flags=Gio.ApplicationFlags.NON_UNIQUE)
    state = {}
    app.connect("activate", lambda a: state.setdefault("win", build(a, args)))
    app.run([])
    answer = getattr(state.get("win"), "answer", "")
    if answer:
        print(answer)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
