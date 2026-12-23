"""Willow's menu, what opens from it and is not a setting: what it remembers, and what it can be asked."""

from collections.abc import Callable
from typing import TYPE_CHECKING

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # noqa: E402

from kinobu.apps import willow_settings  # noqa: E402
from kinobu.willow import memory  # noqa: E402
from kinobu.willow.settings import t  # noqa: E402
from kinobu.willow.tools import Refused  # noqa: E402

if TYPE_CHECKING:
    from kinobu.willow.talk import Conversation

# What it can be asked, by kinds: a drawing, and the examples (texts "example_…"). A click says it, so none of them
# does something that the person would have to look for afterwards
EXAMPLES = (
    ("time", "x-office-calendar-symbolic", ("week", "minutes", "thursday")),
    ("windows", "video-display-symbolic", ("sides", "formal", "copied", "mail")),
    ("files", "folder-symbolic", ("bill", "photos", "note")),
    ("computer", "computer-symbolic", ("sound", "key", "work", "project")),
    ("talk", "user-available-symbolic", ("weather", "think", "remember", "undo")),
)


def row(icon: str, text: str, end: Gtk.Widget | None = None) -> Gtk.Box:
    """A line of the menu."""
    line = Gtk.Box(spacing=12)
    line.append(Gtk.Image(icon_name=icon))
    line.append(Gtk.Label(label=text, xalign=0, hexpand=True))
    if end:
        line.append(end)
    return line


def menu(talk: "Conversation", aside: Callable[[Callable], None]) -> Gtk.Popover:
    """What the three dots open. While it is open, Willow does not close by itself, and Esc is the menu's. `aside`: opens
    a window of Willow's in the capsule's place."""
    popover = Gtk.Popover(has_arrow=False, position=Gtk.PositionType.TOP, css_classes=["menu", "kinobu-menu"])
    items = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    aloud = Gtk.Switch(active=bool(talk.config["aloud"]), valign=Gtk.Align.CENTER, margin_start=18)
    aloud.update_property([Gtk.AccessibleProperty.LABEL], [t("menu_aloud")])
    aloud.connect("notify::active", lambda switch, _active: talk.speak_aloud(switch.get_active()))
    items.append(row("audio-volume-high-symbolic", t("menu_aloud"), aloud))
    items.get_first_child().add_css_class("kinobu-item")

    def item(icon: str, text: str, do: Callable[[], object]) -> None:
        """One that opens something: the menu goes first."""
        button = Gtk.Button(child=row(icon, text), css_classes=["flat", "kinobu-item"])
        button.connect("clicked", lambda *_: (popover.popdown(), do()))
        items.append(button)
    items.append(Gtk.Separator())
    item("user-bookmarks-symbolic", t("menu_memory"), lambda: open_memory(talk))
    item("dialog-question-symbolic", t("menu_examples"), lambda: aside(show_examples))
    item("emblem-system-symbolic", t("settings"), lambda: aside(willow_settings.show))
    popover.set_child(items)
    popover.connect("show", lambda *_: (aloud.set_active(bool(talk.config["aloud"])), talk.hold("menu", True)))
    popover.connect("closed", lambda *_: talk.hold("menu", False))
    return popover


def open_memory(talk: "Conversation") -> None:
    """Its file, in the person's text editor; made empty the first time. Willow closes, out of its way."""
    try:
        memory.show()
    except (Refused, OSError):
        talk.fail("memory", answers=False)
        talk.refresh()
    else:
        talk.happens("close")


def show_examples(talk: "Conversation") -> Adw.Dialog:
    """A window of their own with an example of each kind of thing. A click says it."""
    page = Adw.PreferencesPage(description=t("examples_note"))
    dialog = Adw.PreferencesDialog(title=t("menu_examples"), content_width=540, content_height=640, search_enabled=False)

    def say(one: Adw.ActionRow) -> None:
        """As if it had been said, once the capsule is back: of those that are told that this closed, it is the last."""
        text = one.get_title()
        dialog.connect("closed", lambda *_: talk.on_heard(text))
        dialog.close()
    for kind, icon, examples in EXAMPLES:
        group = Adw.PreferencesGroup(title=t(f"examples_{kind}"))
        for name in examples:
            one = Adw.ActionRow(title=t(f"example_{name}"), activatable=True, use_markup=False)
            one.add_prefix(Gtk.Image(icon_name=icon, css_classes=["accent"]))
            one.connect("activated", say)
            group.add(one)
        page.add(group)
    dialog.add(page)
    dialog.present(None)
    return dialog
