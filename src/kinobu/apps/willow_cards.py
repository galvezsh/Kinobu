"""Willow's cards: a thing done with its undo, and a question with its exact list. While Willow's window is not in
sight, the question is Gate, a window in a process apart (specs/willow/states.md, "Cards")."""

import subprocess
import sys
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk, Pango  # noqa: E402

from kinobu.tools.notify import private  # noqa: E402
from kinobu.willow.server import RUN, folder  # noqa: E402
from kinobu.willow.settings import t  # noqa: E402
from kinobu.willow.tools import Plan  # noqa: E402

WAIT = 120                                     # seconds from when it is in sight; then, nobody answered
READY = 800                                    # ms before a button of a question answers
LONGEST = 300                                  # px of a list: nine lines; from the tenth on it is scrolled


def listed(lines: tuple[str, ...]) -> str:
    """A file with the whole list, one per line, that only the person can read: a command line has a limit, and
    everybody on the computer sees it."""
    number, path = tempfile.mkstemp(dir=folder(), suffix=".list")      # 0600
    with open(number, "w", encoding="utf-8", errors="replace") as file:
        # a name with a line break would pass for two
        file.write("\n".join("  ".join(" ".join(part.splitlines()) for part in one.split("\t")) for one in lines))
    return path


class Gate:
    """The question in a window of its own: it comes from any thread, one at a time."""

    def __init__(self):
        """No card up."""
        self.lock, self.window, self.closed = threading.Lock(), None, False

    def ask(self, plan: Plan, gone: Callable[[], bool]) -> str:
        """Puts it up and waits. Out of time, or with no window: "nobody". "" when `gone` says that it is not asked here any more."""
        try:
            whole = listed(plan.lines)
        except OSError:
            return "nobody"
        try:
            return self.show(plan.say, whole, gone, plan.choices)
        finally:
            Path(whole).unlink(missing_ok=True)

    def show(self, question: str, whole: str, gone: Callable[[], bool], choices: tuple[str, ...] = ()) -> str:
        """The window, with the list that is in the file `whole`."""
        answers = {"deny": "no", **({str(n): one for n, one in enumerate(choices, 1)} or {"allow": "yes"})}
        texts = {"agent": t("app"), "question": t("card_asks"), "detail-file": whole, "title": t("app"),
                 "allow": t("card_yes"), "deny": t("card_no"), "countdown": t("card_countdown")}
        argv = [sys.executable, "-I", "-X", "utf8", str(RUN), "gate", f"--timeout={WAIT}",
                *(f"--{name}={text}" for name, text in texts.items()), *(f"--choice={t(one)}" for one in choices)]      # "=": a text may begin with a dash
        with self.lock:
            if self.closed:
                return "nobody"
            try:
                window = self.window = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                                                        env=private(tool=question))
            except OSError:
                return "nobody"
        try:
            while not gone():
                try:
                    return answers.get(window.communicate(timeout=0.2)[0].strip(), "nobody")
                except subprocess.TimeoutExpired:
                    continue
            return ""
        finally:
            if window.poll() is None:
                window.terminate()
                window.wait()

    def close(self) -> None:
        """Willow goes, and at once its card with it."""
        with self.lock:
            self.closed = True
            if self.window and self.window.poll() is None:
                self.window.terminate()


def result(title: str, detail: str, undo: Callable[[], object] | None, day: tuple[str, str] | None = None) -> Gtk.Widget:
    """A thing done, with its undo if it still has one. `day`: the month and the day, if it is of a date."""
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
    if undo:
        back = Gtk.Button(child=Adw.ButtonContent(icon_name="edit-undo-symbolic", label=t("undo_it")), valign=Gtk.Align.CENTER)
        back.connect("clicked", lambda button: (button.set_sensitive(False), undo()))   # once
        card.append(back)
    return card


def line(text: str) -> Gtk.Widget:
    """One line of a list. Its parts come between tabs: the name, what it has, how many."""
    name, _tab, rest = text.partition("\t")
    what, _tab, many = rest.partition("\t")
    row = Gtk.Box(spacing=10, css_classes=["kinobu-line"])
    row.append(Gtk.Image(icon_name="folder-symbolic" if what else "text-x-generic-symbolic", css_classes=["accent"]))
    label = Gtk.Label(label=name, xalign=0, hexpand=not what, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR)
    row.append(label)                          # whole: an address or a question that goes out is what the yes is for
    if what:
        label.add_css_class("kinobu-name")
        label.set_width_chars(10)
        row.append(Gtk.Label(label=what, xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END, css_classes=["dim-label"]))
    if many:
        row.append(Gtk.Label(label=many))
    return row


class Question(Gtk.Box):
    """What is about to be done, whole, and its yes and no."""

    def __init__(self, title: str, lines: tuple[str, ...], yes: str, answer: Callable[[str], object], undone: bool = True,
                 by_voice: bool = True, choices: tuple[str, ...] = ()):
        """`undone`: it can be put back. `choices`: a button each, in place of the yes."""
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self.answer, self.ready = answer, False
        # A click or a key that was already on its way when it came answers nothing (as in Gate)
        GLib.timeout_add(READY, self.hear)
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
        buttons = Gtk.Box(spacing=10)
        if choices:
            yeses = [Gtk.Button(label=t(choice)) for choice in choices]
        else:
            yeses = [Gtk.Button(child=Adw.ButtonContent(icon_name="object-select-symbolic", label=yes))]
            yeses[0].add_css_class("suggested-action")
        self.first = yeses[0]
        no = Gtk.Button(label=t("card_no"))
        for button, means in zip((*yeses, no), (*(choices or ("yes",)), "no"), strict=True):
            button.connect("clicked", lambda _button, means=means: self.ready and self.answer(means))
            buttons.append(button)
        if by_voice:
            buttons.append(Gtk.Label(label=t("say_it"), xalign=1, hexpand=True, css_classes=["dim-label", "kinobu-sub"]))
        self.append(card)
        self.append(buttons)

    def hear(self) -> bool:
        """From now on its buttons answer."""
        self.ready = True
        return False
