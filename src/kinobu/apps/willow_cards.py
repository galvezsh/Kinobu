"""Willow's cards: a thing done with its undo, and a question with its exact list. They are drawn here, and put up
from T5c on (specs/willow/tasks.md): until then each question is Gate, a window in a process apart."""

import subprocess
import sys
import threading
from collections.abc import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk, Pango  # noqa: E402

from kinobu.willow.server import RUN  # noqa: E402
from kinobu.willow.settings import t  # noqa: E402
from kinobu.willow.tools import Plan  # noqa: E402

WAIT = 120                                     # seconds; then, nobody answered
LONGEST = 300                                  # px of a list: nine lines; from the tenth on it is scrolled
ANSWERS = {"allow": "yes", "deny": "no"}


class Gate:
    """The desk's `ask`: it comes from any thread, one card at a time."""

    def __init__(self):
        """No card up."""
        self.lock, self.window, self.closed, self.refused = threading.Lock(), None, False, False

    def ask(self, plan: Plan, cancelled: threading.Event) -> str:
        """Puts it up and waits. Closed, out of time or cancelled: "nobody"."""
        texts = {"agent": t("app"), "question": t("card_asks"), "tool": plan.say, "detail": "\n".join(plan.lines),
                 "title": t("app"), "allow": t("card_yes"), "deny": t("card_no"), "countdown": t("card_countdown")}
        argv = [sys.executable, "-I", "-X", "utf8", str(RUN), "gate", f"--timeout={WAIT}",
                *(f"--{name}={text}" for name, text in texts.items())]      # "=": a text may begin with a dash
        with self.lock:
            self.refused = False
            if self.closed:
                return "nobody"
            try:
                window = self.window = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            except OSError:
                return "nobody"
        try:
            while not cancelled.is_set():
                try:
                    answer = ANSWERS.get(window.communicate(timeout=0.2)[0].strip(), "nobody")
                    return "no" if self.refused else answer
                except subprocess.TimeoutExpired:
                    continue
            return "nobody"
        finally:
            if window.poll() is None:
                window.terminate()
                window.wait()

    def refuse(self) -> None:
        """Esc, or Willow's window closed: the card that is up is a no. The next one is asked."""
        with self.lock:
            self.refused = True
            self.end()

    def end(self) -> None:
        """The card goes."""
        if self.window and self.window.poll() is None:
            self.window.terminate()

    def close(self) -> None:
        """Willow goes, and at once its card with it: what was up is a no, and so is what comes."""
        with self.lock:
            self.closed = True
            self.end()


def result(title: str, detail: str, undo: Callable[[], object], day: tuple[str, str] | None = None) -> Gtk.Widget:
    """A thing done, with its undo. `day`: the month and the day, if it is of a date."""
    card = Gtk.Box(spacing=10, css_classes=["card", "kinobu-card"])
    if day:
        date = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, width_request=34)
        date.append(Gtk.Label(label=day[0].upper(), css_classes=["kinobu-month"]))
        date.append(Gtk.Label(label=day[1], css_classes=["kinobu-day"]))
        card.append(date)
        card.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
    words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, hexpand=True)
    words.append(Gtk.Label(label=title, xalign=0, wrap=True, css_classes=["kinobu-name"]))
    if detail:
        words.append(Gtk.Label(label=detail, xalign=0, wrap=True, css_classes=["dim-label", "kinobu-detail"]))
    card.append(words)
    back = Gtk.Button(child=Adw.ButtonContent(icon_name="edit-undo-symbolic", label=t("undo_it")), valign=Gtk.Align.CENTER)
    back.connect("clicked", lambda *_: undo())
    card.append(back)
    return card


def line(text: str) -> Gtk.Widget:
    """One line of a list. Its parts come between tabs: the name, what it has, how many."""
    name, _tab, rest = text.partition("\t")
    what, _tab, many = rest.partition("\t")
    row = Gtk.Box(spacing=10, css_classes=["kinobu-line"])
    row.append(Gtk.Image(icon_name="folder-symbolic" if what else "text-x-generic-symbolic", css_classes=["accent"]))
    label = Gtk.Label(label=name, xalign=0, hexpand=not what, ellipsize=Pango.EllipsizeMode.MIDDLE, tooltip_text=name)
    row.append(label)
    if what:
        label.add_css_class("kinobu-name")
        label.set_width_chars(10)
        row.append(Gtk.Label(label=what, xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END, css_classes=["dim-label"]))
    if many:
        row.append(Gtk.Label(label=many))
    return row


def question(title: str, lines: tuple[str, ...], yes: str, answer: Callable[[str], object], undone: bool = True,
             by_voice: bool = True) -> Gtk.Widget:
    """What is about to be done, whole, and its yes and no. `undone`: it can be put back."""
    top = Gtk.Box(spacing=10, css_classes=["kinobu-top"])
    top.append(Gtk.Image(icon_name="security-high-symbolic", pixel_size=18, css_classes=["warning"]))
    top.append(Gtk.Label(label=title, xalign=0, hexpand=True, wrap=True, css_classes=["kinobu-name"]))
    if undone:
        top.append(Gtk.Label(label=t("can_undo"), css_classes=["dim-label", "kinobu-sub"]))
    rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    for one in lines:
        rows.append(line(one))
    card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["card"], overflow=Gtk.Overflow.HIDDEN)
    card.append(top)
    card.append(Gtk.ScrolledWindow(child=rows, hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True,
                                   max_content_height=LONGEST, visible=bool(lines)))
    go = Gtk.Button(child=Adw.ButtonContent(icon_name="object-select-symbolic", label=yes), css_classes=["suggested-action"])
    no = Gtk.Button(label=t("card_no"))
    go.connect("clicked", lambda *_: answer("yes"))
    no.connect("clicked", lambda *_: answer("no"))
    buttons = Gtk.Box(spacing=10)
    buttons.append(go)
    buttons.append(no)
    if by_voice:
        buttons.append(Gtk.Label(label=t("say_it"), xalign=1, hexpand=True, css_classes=["dim-label", "kinobu-sub"]))
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
    box.append(card)
    box.append(buttons)
    return box
