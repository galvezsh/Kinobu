"""Willow's settings: how it thinks, its voice, the microphone that opens by itself, the calendar, its manner, and what is
spent of the plan or with a key. Each change counts at once, and the talk goes on (specs/willow/spec.md, AC26, AC27, AC41)."""

import threading
from collections.abc import Callable
from functools import cache
from typing import TYPE_CHECKING

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk  # noqa: E402

from kinobu.willow import agenda, claude, settings  # noqa: E402
from kinobu.willow.calendars import Calendar  # noqa: E402
from kinobu.willow.settings import ENGINES, t, voices_for  # noqa: E402

if TYPE_CHECKING:
    from kinobu.willow.talk import Conversation

WAYS = (*settings.MODES, "custom")
STEPS = {"quick": 1, "balanced": 2, "deep": 3}   # of intelligence, as dots
TALL, SHORT, AROUND = 760, 480, 130              # the page's height, and what it leaves free: the top bar and some air
CSS = """
.kinobu-dot { min-width: 7px; min-height: 7px; border-radius: 7px; background: color-mix(in srgb, currentColor 22%, transparent); }
.kinobu-dot.on { background: var(--accent-color); }
"""


# --- Rows ----------------------------------------------------------------------------------------------
def combo(title: str, names: list[str], at: int, chosen: Callable[[int], object], note: str = "") -> Adw.ComboRow:
    """A row to choose one of several. `chosen` is told which, only when the person changes it."""
    row = Adw.ComboRow(title=title, subtitle=note, model=Gtk.StringList.new(names), selected=at)
    row.told = row.connect("notify::selected", lambda *_: row.get_selected() < row.get_model().get_n_items() and chosen(row.get_selected()))
    return row


def fill(row: Adw.ComboRow, model: Gio.ListModel, at: int) -> None:
    """Other things to choose from, without anybody having chosen."""
    row.handler_block(row.told)
    row.set_model(model)
    row.set_selected(at)
    row.handler_unblock(row.told)


def star() -> Gtk.Image:
    """That of Custom."""
    return Gtk.Image(icon_name="starred-symbolic", css_classes=["accent"])


def dots(steps: int) -> Gtk.Box:
    """One, two or three steps of intelligence."""
    box = Gtk.Box(spacing=4, valign=Gtk.Align.CENTER, accessible_role=Gtk.AccessibleRole.PRESENTATION)
    for step in range(3):
        box.append(Gtk.Box(valign=Gtk.Align.CENTER, css_classes=["kinobu-dot", "on"] if step < steps else ["kinobu-dot"]))
    return box


def factory(draw: Callable[[Gtk.ListItem], Gtk.Widget]) -> Gtk.SignalListItemFactory:
    """What draws each thing of a list."""
    made = Gtk.SignalListItemFactory()
    made.connect("bind", lambda _made, item: item.set_child(draw(item)))
    return made


def shut_way(item: Gtk.ListItem) -> Gtk.Widget:
    """A way of thinking in its row: its name, and the star of Custom."""
    box = Gtk.Box(spacing=7)
    if item.get_item().get_string() == t("mode_custom"):       # here its place is always the first
        box.append(star())
    box.append(Gtk.Label(label=item.get_item().get_string()))
    return box


def open_way(row: Adw.ComboRow, item: Gtk.ListItem) -> Gtk.Widget:
    """The same in the list: with its steps, what it is for, and a mark if it is the one chosen."""
    place = item.get_position()
    way = WAYS[place]
    name = Gtk.Box(spacing=10)
    name.append(Gtk.Label(label=item.get_item().get_string(), xalign=0))
    if way in STEPS:
        name.append(dots(STEPS[way]))
    elif way == "custom":
        name.append(star())
    text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True, margin_top=4, margin_bottom=4)
    text.append(name)
    text.append(Gtk.Label(label=t(f"mode_{way}_note"), xalign=0, css_classes=["dim-label", "caption"]))
    mark = Gtk.Image(icon_name="object-select-symbolic", css_classes=["accent"])
    row.bind_property("selected", mark, "opacity", GObject.BindingFlags.SYNC_CREATE, lambda _bound, at: float(at == place))
    box = Gtk.Box(spacing=18)
    box.append(text)
    box.append(mark)
    return box


# --- How it thinks (F1) --------------------------------------------------------------------------------
def nearest(effort: str, efforts: tuple[str, ...]) -> str:
    """That effort, or the most that this model has under it."""
    under = [one for one in efforts if settings.EFFORTS.index(one) <= settings.EFFORTS.index(effort)]
    return under[-1] if under else effort


class Thinking:
    """The way chosen and, only in Custom, the model and the effort."""

    def __init__(self, talk: "Conversation"):
        """Its rows."""
        self.talk, self.models = talk, []
        config = talk.config
        self.group = Adw.PreferencesGroup(title=t("think_group"), description=t("think_note"))
        self.way = combo(t("intelligence"), [t(f"mode_{way}") for way in WAYS], WAYS.index(config["mode"]), self.way_chosen)
        self.way.set_factory(factory(shut_way))
        self.way.set_list_factory(factory(lambda item: open_way(self.way, item)))
        self.model = combo(t("model"), [], 0, self.model_chosen)
        self.model.set_header_factory(self.headers())
        self.effort = combo(t("effort"), [], 0, self.effort_chosen)
        for row in (self.way, self.model, self.effort):
            self.group.add(row)
        self.offer([])

    def headers(self) -> Gtk.SignalListItemFactory:
        """"Older", over those that Claude Code keeps apart."""
        made = Gtk.SignalListItemFactory()

        def bind(_made: object, header: Gtk.ListHeader) -> None:
            """The first part needs no name."""
            first = header.get_start() == 0
            header.set_child(None if first else Gtk.Label(label=t("models_old"), xalign=0, css_classes=["heading", "dim-label"]))
        made.connect("bind", bind)
        return made

    def offer(self, models: list[claude.Model]) -> None:
        """The models that Claude Code has; the one chosen before is there, even if it no longer says it."""
        chosen = self.talk.config["custom"]["model"]
        if chosen not in [one.id for one in models]:
            models = [claude.Model(chosen, chosen.capitalize(), settings.EFFORTS), *models]
        self.models = sorted(models, key=lambda one: one.old)
        parts = Gio.ListStore.new(Gio.ListModel)
        for old in (False, True):
            if names := [one.name for one in self.models if one.old == old]:
                parts.append(Gtk.StringList.new(names))
        fill(self.model, Gtk.FlattenListModel(model=parts), [one.id for one in self.models].index(chosen))
        self.show()

    def show(self) -> None:
        """What goes with the way and the model chosen."""
        config = self.talk.config
        custom, efforts = config["mode"] == "custom", self.models[self.model.get_selected()].efforts
        self.way.set_subtitle(t(f"mode_{config['mode']}_note"))
        self.model.set_visible(custom)
        self.effort.set_visible(custom and bool(efforts))
        if efforts:
            fill(self.effort, Gtk.StringList.new([t(f"effort_{one}") for one in efforts]),
                 efforts.index(nearest(config["custom"]["effort"], efforts)))

    def way_chosen(self, at: int) -> None:
        """Another way, from the next order on."""
        self.talk.change(mode=WAYS[at])
        self.show()

    def model_chosen(self, at: int) -> None:
        """Another model, with an effort that it has."""
        one = self.models[at]
        self.talk.change(custom={"model": one.id, "effort": nearest(self.talk.config["custom"]["effort"], one.efforts)})
        self.show()

    def effort_chosen(self, at: int) -> None:
        """Another effort."""
        efforts = self.models[self.model.get_selected()].efforts
        self.talk.change(custom={**self.talk.config["custom"], "effort": efforts[at]})


# --- Its voice, the talk and its manner ----------------------------------------------------------------
def voice_group(talk: "Conversation") -> Adw.PreferencesGroup:
    """The engine and the voice, from the next sentence on."""
    engines = list(ENGINES)

    def voices() -> tuple[list[str], list[str]]:
        """Those of the engine chosen: what they are called in voice.json, and here."""
        return tuple(map(list, zip(*voices_for(talk.config["engine"]), strict=True)))

    def engine_chosen(at: int) -> None:
        """Another engine, with its first voice."""
        talk.change(engine=engines[at], voice=voices_for(engines[at])[0][0])
        engine.set_subtitle(t(ENGINES[engines[at]][1]))
        fill(voice, Gtk.StringList.new(voices()[1]), 0)
        talk.voice.warm()

    def voice_chosen(at: int) -> None:
        """Another voice."""
        talk.change(voice=voices()[0][at])
        talk.voice.warm()
    ids, names = voices()
    engine = combo(t("engine"), [ENGINES[one][0] for one in engines], engines.index(talk.config["engine"]), engine_chosen,
                   t(ENGINES[talk.config["engine"]][1]))
    voice = combo(t("voice"), names, ids.index(talk.config["voice"]) if talk.config["voice"] in ids else 0, voice_chosen)
    listen = Gtk.Button(icon_name="media-playback-start-symbolic", valign=Gtk.Align.CENTER, tooltip_text=t("try"),
                        css_classes=["flat", "circular"])
    listen.connect("clicked", lambda *_: voice.set_subtitle(talk.try_voice()))
    voice.add_suffix(listen)
    group = Adw.PreferencesGroup(title=t("voice_group"))
    group.add(engine)
    group.add(voice)
    return group


class Where:
    """The calendar where what is asked is written (D22, D31)."""

    def __init__(self, talk: "Conversation"):
        """Its row, which is not there until GNOME says which calendars there are."""
        self.talk, self.ids = talk, [""]
        self.row = combo(t("calendar"), [""], 0, lambda at: talk.change(calendar=self.ids[at]), t("calendar_note"))
        self.row.set_visible(False)

    def offer(self, calendars: list[Calendar]) -> None:
        """Those that can be written, after the one that Willow takes by itself. With only one, there is nothing to choose."""
        if len(calendars) < 2:
            return
        self.ids = ["", *(one.uid for one in calendars)]
        names = [t("calendar_theirs" if calendars[0].account else "calendar_here")]
        for one in calendars:
            of = t("this_computer") if one.here else one.account
            names.append(one.name if of in ("", one.name) else f"{one.name} · {of}")
        chosen = self.talk.config["calendar"]
        fill(self.row, Gtk.StringList.new(names), self.ids.index(chosen) if chosen in self.ids else 0)
        self.row.set_visible(True)


def manner_group(talk: "Conversation") -> tuple[Adw.PreferencesGroup, Callable[[], None]]:
    """How the person wants it to talk, and what keeps what was written."""
    entry = Adw.EntryRow(title=t("manner_example"), text=talk.config["persona"], show_apply_button=True)

    def keep() -> None:
        """If it is another."""
        persona = entry.get_text().strip()[:500]
        if persona != talk.config["persona"]:
            talk.change(persona=persona)
    entry.connect("apply", lambda *_: keep())
    group = Adw.PreferencesGroup(title=t("manner"), description=t("manner_note"))
    group.add(entry)
    return group, keep


# --- What is spent (F7, D21) ---------------------------------------------------------------------------
def money(dollars: float) -> str:
    """As it is written in the desktop's language."""
    amount = f"{dollars:.2f}"
    return t("money").format(amount=amount if settings.LANG == "en" else amount.replace(".", ","))


class Paying:
    """What is left of the plan, or the money of the month with a key. What is not known has no line."""

    def __init__(self, talk: "Conversation"):
        """Its rows; all of them hidden."""
        self.talk = talk
        self.group = Adw.PreferencesGroup(visible=False)
        self.who = combo(t("pays"), [t("pays_plan"), t("pays_key")], int(talk.config["pay"] == "key"),
                         lambda at: (talk.change(pay=("plan", "key")[at]), self.show()))
        self.who.set_visible(False)            # until it is known that there are both
        self.group.add(self.who)
        self.bars = {}
        for name, text in claude.WINDOWS.items():
            row = Adw.ActionRow(title=t(f"plan_{text}"), visible=False)
            bar = Gtk.ProgressBar(valign=Gtk.Align.CENTER, width_request=150)
            part = Gtk.Label(width_chars=5, xalign=1, css_classes=["heading", "numeric"])
            row.add_suffix(bar)
            row.add_suffix(part)
            self.bars[name] = (row, bar, part)
            self.group.add(row)
        self.month = Adw.ActionRow(title=t("month"), subtitle=t("month_note"), visible=False)
        self.gone = Gtk.Label(css_classes=["heading", "numeric"])
        self.month.add_suffix(self.gone)
        self.group.add(self.month)

    def offer(self, both: bool) -> None:
        """With a plan and a key, the person says which."""
        self.who.set_visible(both)
        self.show()

    def show(self) -> None:
        """As it is now."""
        payer, left = self.talk.mind.agent.account.payer(), self.talk.left()
        self.group.set_title(t("key_group" if payer == "key" else "plan_group"))
        later = payer and payer != self.talk.config["pay"]
        self.who.set_subtitle(t("pays_later" if later else "pays_note"))
        for name, (row, bar, part) in self.bars.items():
            row.set_visible(name in left)
            if name in left:
                gone, until = left[name]
                row.set_subtitle(claude.starts("plan_again", until))
                bar.set_fraction(min(gone, 1))
                part.set_label(f"{round(gone * 100)} %")
        self.month.set_visible(payer == "key")
        if payer == "key":
            self.gone.set_label(money(claude.spent.month()))
        self.group.set_visible(self.who.get_visible() or bool(left) or payer == "key")


# --- The page ------------------------------------------------------------------------------------------
@cache
def dress() -> None:
    """Its own style, once: it stays with the screen, and they are opened many times."""
    style = Gtk.CssProvider()
    style.load_from_string(CSS)
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def show(talk: "Conversation") -> Adw.Dialog:
    """A window of their own: the capsule is too small for them, and is not there meanwhile (Willow.aside)."""
    dress()
    thinking, where, paying = Thinking(talk), Where(talk), Paying(talk)
    going = Adw.PreferencesGroup(title=t("talk_group"))
    listening = Adw.SwitchRow(title=t("continuous"), subtitle=t("continuous_note"), active=bool(talk.config["continuous"]))
    listening.connect("notify::active", lambda *_: talk.change(continuous=listening.get_active()))
    going.add(listening)
    going.add(where.row)
    manner, keep = manner_group(talk)
    page = Adw.PreferencesPage()
    for group in (thinking.group, voice_group(talk), going, manner, paying.group):
        page.add(group)
    room = min((monitor.get_geometry().height for monitor in Gdk.Display.get_default().get_monitors()), default=0) - AROUND
    dialog = Adw.PreferencesDialog(title=t("settings_title"), content_width=600, content_height=max(SHORT, min(TALL, room)), search_enabled=False)
    dialog.add(page)
    known: list[claude.Model] = []

    def look() -> bool:
        """What Claude Code says comes when it comes: its models a moment after it starts, the plan with each answer."""
        if talk.mind.agent.account.models and talk.mind.agent.account.models != known:
            known[:] = talk.mind.agent.account.models
            thinking.offer(known)
        paying.show()
        return GLib.SOURCE_CONTINUE

    def ask() -> None:
        """What has to be waited for, on a thread of its own."""
        both = claude.has_both()
        GLib.idle_add(lambda: paying.offer(both) and False)
        calendars = agenda.places()
        GLib.idle_add(lambda: where.offer(calendars) and False)
    look()
    looking = GLib.timeout_add_seconds(1, look)
    threading.Thread(target=ask, daemon=True).start()
    dialog.connect("closed", lambda *_: (GLib.source_remove(looking), keep()))
    dialog.present(None)
    return dialog
