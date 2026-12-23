"""The capsule: Willow's small window. Above, what was heard, what it says and one card; below, the orb, what is
happening, the level of the voice, the microphone and the menu. It only draws the talk (willow/talk.py)."""

import time
from collections import deque
from collections.abc import Callable
from typing import TYPE_CHECKING

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Gsk, Gtk, Pango  # noqa: E402

from kinobu.apps.willow_cards import Question, result  # noqa: E402
from kinobu.apps.willow_menu import menu  # noqa: E402
from kinobu.apps.willow_orb import Sphere  # noqa: E402
from kinobu.willow import states  # noqa: E402
from kinobu.willow.settings import t  # noqa: E402
from kinobu.willow.speak import URL  # noqa: E402
from kinobu.willow.web import free, plainly  # noqa: E402

if TYPE_CHECKING:
    from kinobu.willow.desk import Deed
    from kinobu.willow.talk import Conversation
    from kinobu.willow.tools import Plan

WIDTH = 620
GRIP = 18                                      # px at the top by which it is moved: what the answer leaves free there
LINES = 4                                      # of the small one, at most: two in each moment, and more for a fault
DELETE = (Gdk.KEY_Delete, Gdk.KEY_KP_Delete)
HEARD = 108                                    # px of what was heard: some six lines; from there on it is scrolled
CSS = """
window.kinobu-capsule { border-radius: 26px; }
.kinobu-capsule .kinobu-answer { padding: 18px 20px 16px; border-bottom: 1px solid color-mix(in srgb, currentColor 9%, transparent); }
.kinobu-capsule .kinobu-heard { font-size: 96%; }
.kinobu-capsule .kinobu-said { font-size: 130%; font-weight: 600; }
.kinobu-capsule .kinobu-answer scrollbar slider { min-height: 12px; }
.kinobu-capsule .kinobu-bar { padding: 9px 14px 9px 10px; }
.kinobu-capsule .kinobu-bar.kinobu-alone { padding-top: 14px; }
.kinobu-capsule .kinobu-pill { min-width: 38px; min-height: 4px; margin-top: 7px; border-radius: 4px;
    background-color: color-mix(in srgb, currentColor 32%, transparent); }
.kinobu-capsule .kinobu-title { font-weight: 600; font-size: 102%; }
.kinobu-capsule .kinobu-sub { font-size: 82%; }
.kinobu-capsule .kinobu-wave { color: var(--accent-color); }
.kinobu-capsule .kinobu-card { padding: 12px 14px; }
.kinobu-capsule .kinobu-month { font-size: 82%; font-weight: 700; color: var(--accent-color); }
.kinobu-capsule .kinobu-day { font-size: 143%; font-weight: 700; }
.kinobu-capsule .kinobu-name { font-weight: 700; }
.kinobu-capsule .kinobu-detail { font-size: 89%; }
.kinobu-capsule .kinobu-top { padding: 11px 14px; }
.kinobu-capsule .kinobu-line { padding: 7px 14px; font-size: 89%; border-top: 1px solid color-mix(in srgb, currentColor 9%, transparent); }
.kinobu-menu .kinobu-item { padding: 9px 12px; font-weight: 400; border-radius: 9px; }
.kinobu-menu .kinobu-item image { opacity: 0.8; }
.kinobu-menu separator { margin: 5px 6px; }
.kinobu-capsule button.kinobu-orb { color: var(--accent-bg-color); padding: 0; border-radius: 999px; background: none; box-shadow: none; }
.kinobu-capsule button.kinobu-muted { background-color: color-mix(in srgb, var(--warning-color) 24%, transparent); color: var(--warning-color); }
"""


def linked(text: str) -> str:
    """Pango markup of a text with its web addresses as links: those that Willow could open itself, for what is seen is where they go."""
    parts, last = [], 0
    for m in URL.finditer(text):
        whole = m.group(0) if m.group(0).lower().startswith("http") else "https://" + m.group(0)
        if not free(whole):
            continue
        href = plainly(whole)
        parts += [GLib.markup_escape_text(text[last:m.start()]),
                  f'<a href="{GLib.markup_escape_text(href)}">{GLib.markup_escape_text(m.group(0) if href == whole else href)}</a>']
        last = m.end()
    return "".join(parts + [GLib.markup_escape_text(text[last:])])


class Wave(Gtk.Widget):
    """The level of the voice, its last moments at the right."""

    BARS, WIDE, GAP, HIGH = 26, 3, 3, 26
    EACH = 0.049                               # seconds of each bar

    def __init__(self):
        """Silent."""
        super().__init__(width_request=self.BARS * (self.WIDE + self.GAP) - self.GAP, height_request=self.HIGH,
                         valign=Gtk.Align.CENTER, css_classes=["kinobu-wave"])
        self.bars = deque([self.half(0.0)] * self.BARS, self.BARS)
        self.top, self.since = 0.0, 0.0

    def half(self, level: float) -> float:
        """How high half a bar is, in px; a point, at the least."""
        return max(0.1, (self.HIGH * min(level, 1) ** 0.8 - self.WIDE) / 2)

    def push(self, level: float) -> None:
        """One more frame: each bar is the loudest of its own. In silence they are all points, and there is nothing to draw."""
        self.top, now = max(self.top, level), time.monotonic()
        if now - self.since >= self.EACH:
            last = self.half(self.top)
            if last != self.bars[-1] or len(set(self.bars)) > 1:
                self.queue_draw()
            self.bars.append(last)
            self.top, self.since = 0.0, now

    def do_snapshot(self, snap: Gtk.Snapshot) -> None:
        """Round bars, in the accent colour."""
        path, middle = Gsk.PathBuilder.new(), self.get_height() / 2
        for i, half in enumerate(self.bars):
            x = i * (self.WIDE + self.GAP) + self.WIDE / 2
            path.move_to(x, middle - half)
            path.line_to(x, middle + half)
        stroke = Gsk.Stroke.new(self.WIDE)
        stroke.set_line_cap(Gsk.LineCap.ROUND)
        snap.append_stroke(path.to_path(), stroke, self.get_color())


def icon_button(icon: str, name: str, *css: str) -> Gtk.Button:
    """A button with only a drawing: its name is for the pointer and for who cannot see it. A click on it leaves the keyboard where it was."""
    button = Gtk.Button(icon_name=icon, tooltip_text=name, valign=Gtk.Align.CENTER, css_classes=["flat", *css], focus_on_click=False)
    button.update_property([Gtk.AccessibleProperty.LABEL], [name])
    return button


class Words(Gtk.Box):
    """Above: what was heard, what it says, and one card. It is there only when there is something of them."""

    def __init__(self, talk: "Conversation"):
        """Nothing yet."""
        super().__init__(orientation=Gtk.Orientation.VERTICAL, css_classes=["kinobu-answer"], visible=False)
        self.talk = talk
        self.heard = Gtk.Label(xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, css_classes=["dim-label", "kinobu-heard"])
        self.asked = Gtk.ScrolledWindow(child=self.heard, hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True,
                                        max_content_height=HEARD, margin_bottom=8, visible=False)
        self.asked.get_vadjustment().connect("changed", lambda place: GLib.idle_add(self.on_longer, place))     # once it is placed
        self.said = Gtk.Label(xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, selectable=True, css_classes=["kinobu-said"])
        self.long = Gtk.ScrolledWindow(child=self.said, hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True,
                                       max_content_height=270)
        self.card = Adw.Bin(margin_top=14, visible=False)
        self.plan, self.done = None, (None, "")   # what the card has: the question, or else what was done
        for part in (self.asked, self.long, self.card):
            self.append(part)
        talk.connect("heard", self.on_heard)
        talk.connect("said", self.on_said)
        talk.connect("card", self.on_card)
        talk.connect("did", self.on_did)

    def on_heard(self, _talk: "Conversation", text: str) -> None:
        """What the person said; with nothing said, only the lower part."""
        self.heard.set_label(t("quoted").format(text=text))
        self.asked.set_visible(bool(text))
        self.on_longer(self.asked.get_vadjustment())
        self.set_visible(bool(text))

    def on_longer(self, place: Gtk.Adjustment) -> bool:
        """What does not fit: while it is being said, its end is what matters; once said, it is read from the beginning."""
        place.set_value(place.get_upper() if self.talk.ears.words else 0)
        return False

    def on_said(self, _talk: "Conversation", text: str) -> None:
        """The answer so far. It may come with nothing said before: why it cannot answer."""
        self.said.set_markup(linked(text))
        self.long.set_visible(bool(text))
        self.asked.set_margin_bottom(8 if text else 0)
        if text:
            self.set_visible(True)

    def on_card(self, _talk: "Conversation", plan: "Plan | None") -> None:
        """Its question, or no longer."""
        self.plan = plan
        self.draw_card()

    def on_did(self, _talk: "Conversation", deed: "Deed | None", came: str) -> None:
        """The last thing done, with its undo; or what came of it. A question that is up stays as it is."""
        self.done = deed, came
        if not self.plan:
            self.draw_card()

    def draw_card(self) -> None:
        """The question goes before anything that was done."""
        plan, (deed, came) = self.plan, self.done
        if plan:
            self.show_card(Question(plan.what or plan.say, plan.lines, t("card_yes"), self.talk.choose, plan.can_undo,
                                    plan.voice_yes and not self.talk.ears.deaf, plan.choices))
        elif deed:
            self.show_card(result(deed.say, t(came) if came else deed.detail, None if came else self.talk.take_back, deed.day))
        else:
            self.show_card(None)

    def show_card(self, card: Gtk.Widget | None) -> None:
        """One card at a time, or none."""
        self.get_root().set_focus(None)        # no button of it has the keyboard by itself
        self.card.set_child(card)
        self.card.set_visible(card is not None)

    def question(self) -> Question | None:
        """The card, if it is one that asks."""
        card = self.card.get_child()
        return card if isinstance(card, Question) else None


class Typing(Gtk.Box):
    """The entry, for what is typed and not said."""

    def __init__(self, talk: "Conversation", over: Callable[[], None]):
        """Empty. `over`: what was typed has gone, and the entry with it."""
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=3, valign=Gtk.Align.CENTER)
        self.talk, self.over = talk, over
        self.entry = Gtk.Entry(hexpand=True, placeholder_text=t("type"))
        self.entry.connect("activate", self.on_typed)
        self.entry.connect("changed", lambda *_: talk.writes(self.entry.get_text()))
        deleted = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        deleted.connect("key-pressed", self.on_delete)
        self.entry.add_controller(deleted)
        self.append(self.entry)
        self.append(Gtk.Label(label=t("sub_typing"), xalign=0, wrap=True, margin_start=2, css_classes=["dim-label", "kinobu-sub"]))

    def begin(self, text: str) -> None:
        """With its first letter, and the keyboard after it."""
        self.entry.set_text(text)
        self.entry.get_delegate().grab_focus_without_selecting()
        self.entry.set_position(-1)

    def on_delete(self, _keys: Gtk.EventControllerKey, keyval: int, _code: int, _mods: Gdk.ModifierType) -> bool:
        """Delete at the end of what is typed, where it would do nothing: all of it goes."""
        text = self.entry.get_text()
        if keyval not in DELETE or not text or self.entry.get_selection_bounds() or self.entry.get_position() < len(text):
            return False
        self.entry.set_text("")
        return True

    def on_typed(self, _entry: Gtk.Entry) -> None:
        """Sent. What cannot be taken now stays written."""
        text = self.entry.get_text().strip()
        if not text or self.talk.order(text):
            self.over()


class Bar(Gtk.Box):
    """Below: the orb, what is happening or the entry, the level of the voice, and the buttons."""

    def __init__(self, talk: "Conversation", aside: Callable[[Callable], None]):
        """`aside`: opens a window of Willow's in the capsule's place."""
        super().__init__(spacing=12, css_classes=["kinobu-bar", "kinobu-alone"])
        self.sphere, self.wave = Sphere(52), Wave()
        orb = Gtk.Button(child=self.sphere, valign=Gtk.Align.CENTER, tooltip_text=t("orb"), css_classes=["flat", "kinobu-orb"], focus_on_click=False)
        orb.update_property([Gtk.AccessibleProperty.LABEL], [t("orb")])
        orb.connect("clicked", lambda *_: talk.happens("key"))
        self.title = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END, css_classes=["kinobu-title"])
        self.sub = Gtk.Label(xalign=0, wrap=True, lines=LINES, ellipsize=Pango.EllipsizeMode.END, css_classes=["dim-label", "kinobu-sub"])
        lines = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, hexpand=True)
        lines.append(self.title)
        lines.append(self.sub)
        self.typing = Typing(talk, self.stop_typing)
        self.middle = Gtk.Stack(hexpand=True, hhomogeneous=False, vhomogeneous=False)
        self.middle.add_named(lines, "lines")
        self.middle.add_named(self.typing, "entry")
        self.halt = icon_button("media-playback-stop-symbolic", t("halt"))
        self.halt.connect("clicked", lambda *_: talk.happens("key"))
        self.halt.set_visible(False)
        self.erase = icon_button("edit-clear-symbolic", t("erase"))
        self.erase.connect("clicked", lambda *_: talk.happens("erase"))
        self.erase.set_visible(False)
        self.mic = icon_button("audio-input-microphone-symbolic", t("mute"))
        self.mic.connect("clicked", lambda *_: talk.mute(not talk.mic_muted))
        self.menu = Gtk.MenuButton(icon_name="view-more-symbolic", tooltip_text=t("menu"), valign=Gtk.Align.CENTER, css_classes=["flat"],
                                   direction=Gtk.ArrowType.UP, popover=menu(talk, aside))
        for named in (self.menu, self.menu.get_first_child()):     # the keyboard goes to the button inside it
            named.update_property([Gtk.AccessibleProperty.LABEL], [t("menu")])
        shut = icon_button("window-close-symbolic", t("close"))
        shut.connect("clicked", lambda *_: talk.happens("close"))
        for part in (orb, self.middle, self.wave, self.halt, self.erase, self.mic, self.menu, shut):
            self.append(part)
        talk.connect("state", self.on_state)

    def alone(self, on: bool) -> None:
        """With nothing over it, it leaves its place to the line by which the capsule is moved."""
        if on:
            self.add_css_class("kinobu-alone")
        else:
            self.remove_css_class("kinobu-alone")

    def follow(self, level: float) -> None:
        """The orb and the bars go with the voice."""
        self.sphere.follow(level)
        self.wave.push(level)

    def on_state(self, talk: "Conversation", state: str) -> None:
        """What is happening."""
        if state not in ("paused", "muted"):
            self.stop_typing()
        if state == "closed":
            self.menu.popdown()                # or it would count as open for ever
            return
        self.sphere.state = state
        title, sub = talk.told()
        self.title.set_label(title)
        self.sub.set_label(sub)
        self.wave.set_visible(state not in ("paused", "muted"))
        for button, there in ((self.halt, state in states.STOPS), (self.erase, talk.can_erase())):
            if not there and self.get_root().get_focus() is button:
                self.get_root().set_focus(None)     # gone, the keyboard would pass to the one beside it
            button.set_visible(there)
        self.draw_mic(talk.mic_muted)

    def draw_mic(self, muted: bool) -> None:
        """Its button, that says what a click would do."""
        self.mic.set_icon_name("microphone-sensitivity-muted-symbolic" if muted else "audio-input-microphone-symbolic")
        name = t("unmute" if muted else "mute")
        self.mic.set_tooltip_text(name)
        self.mic.update_property([Gtk.AccessibleProperty.LABEL], [name])
        if muted:
            self.mic.add_css_class("kinobu-muted")
        else:
            self.mic.remove_css_class("kinobu-muted")

    def type(self, text: str) -> None:
        """The entry comes, with the first letter."""
        self.middle.set_visible_child(self.typing)
        self.typing.begin(text)

    def stop_typing(self) -> None:
        """The entry goes, with what was in it. Nothing else loses the keyboard."""
        if self.middle.get_visible_child() is not self.typing:
            return
        self.get_root().set_focus(None)        # before it goes, or GTK would give it to the orb
        self.typing.entry.set_text("")
        self.middle.set_visible_child_name("lines")


class Capsule(Adw.ApplicationWindow):
    """One talk, drawn: its words above, its bar below, and the keyboard and the frames of both."""

    def __init__(self, app: Gtk.Application, talk: "Conversation", aside: Callable[[Callable], None]):
        """Not shown yet. `aside`: opens a window of Willow's in its place."""
        super().__init__(application=app, title=t("app"), default_width=WIDTH, height_request=1, resizable=False)
        self.add_css_class("kinobu-capsule")   # added: css_classes= would drop "background"
        style = Gtk.CssProvider()
        style.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.talk, self.words, self.bar = talk, Words(talk), Bar(talk, aside)
        self.words.connect("notify::visible", lambda *_: self.bar.alone(not self.words.get_visible()))
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, width_request=WIDTH)
        box.append(self.words)
        box.append(Gtk.WindowHandle(child=self.bar))
        # It is moved by its lower part, and by a line at the top that shows it, over whatever is there
        pill = Gtk.Box(halign=Gtk.Align.CENTER, valign=Gtk.Align.START, css_classes=["kinobu-pill"])
        grip = Gtk.WindowHandle(child=pill, height_request=GRIP, valign=Gtk.Align.START, cursor=Gdk.Cursor.new_from_name("grab"))
        whole = Gtk.Overlay(child=box)
        whole.add_overlay(grip)
        self.set_content(whole)

        self.letters = Gtk.IMContextSimple()   # what the keys write, with their accents
        self.letters.connect("commit", self.on_letter)
        keys = Gtk.EventControllerKey()
        keys.set_im_context(self.letters)
        keys.connect("key-pressed", self.on_key)
        self.add_controller(keys)
        touch = Gtk.GestureClick(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        touch.connect("pressed", lambda *_: GLib.idle_add(self.on_touch))   # after what was clicked takes the keyboard
        self.add_controller(touch)
        self.connect("close-request", lambda *_: talk.happens("close") or True)
        self.drawing = 0                       # its frames, while it is in sight: hidden, a window goes on having them
        self.connect("map", self.on_sight)
        self.connect("unmap", self.on_sight)

    def come(self) -> None:
        """In sight, with the keyboard on nothing of it: neither a key nor a click on its way chooses anything."""
        self.present()
        self.set_focus(None)

    def on_sight(self, *_) -> None:
        """It is drawn while somebody can see it, and not a frame more."""
        if self.get_mapped() and not self.drawing:
            self.drawing = self.add_tick_callback(self.on_frame)
        elif self.drawing and not self.get_mapped():
            self.remove_tick_callback(self.drawing)
            self.drawing = 0

    def on_frame(self, *_) -> bool:
        """One more."""
        self.bar.follow(self.talk.level())
        return True

    # ---- the keyboard, when the capsule has it -----------------------------------------------
    def on_key(self, _keys: Gtk.EventControllerKey, keyval: int, _code: int, mods: Gdk.ModifierType) -> bool:
        """Esc and Delete, which come here only without Kinobu's extension, Ctrl+M for the microphone, and Tab, which goes first
        to the card's yes."""
        if keyval == Gdk.KEY_Escape:
            self.talk.happens("esc")
        elif keyval in DELETE and self.talk.can_erase():
            self.talk.happens("erase")
        elif keyval in (Gdk.KEY_m, Gdk.KEY_M) and mods & Gdk.ModifierType.CONTROL_MASK:
            self.talk.mute(not self.talk.mic_muted)
        elif keyval == Gdk.KEY_Tab and self.get_focus() is None and self.words.question():
            self.on_touch()
        else:
            return False
        return True

    def on_touch(self) -> bool:
        """Clicked with a question up: from now on Enter is its yes, and it is seen. A button keeps its own."""
        question = self.words.question()
        if question and not isinstance(self.get_focus(), Gtk.Button):
            question.first.grab_focus()
            self.set_focus_visible(True)
        return False

    def on_letter(self, _letters: Gtk.IMContext, text: str) -> None:
        """The first letter of something that is typed and not said: the entry comes with it. With a question up, it
        takes the keyboard from its yes: the space or the Enter of "no, not now" must not press it."""
        if text.strip() and self.words.question():
            self.set_focus(None)
        elif text.strip() and self.talk.typing():
            self.bar.type(text)
