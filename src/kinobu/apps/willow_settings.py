"""Willow's settings: the voice, the microphone that opens by itself, the power and the manner. Those of Kinobu 0.5
until they have their own page (specs/willow/tasks.md, T18b)."""

from typing import TYPE_CHECKING

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # noqa: E402

from kinobu.willow import settings  # noqa: E402
from kinobu.willow.settings import ENGINES, t, voices_for  # noqa: E402

if TYPE_CHECKING:
    from kinobu.apps.willow import Conversation


def power_shown(config: dict) -> str:
    """The line of the settings for the mode chosen: they still have the three of Kinobu 0.5."""
    return "smart" if config["mode"] == "custom" else settings.power(config)


def show(talk: "Conversation") -> None:
    """A window of their own: the capsule is too small for them. While it is open, Willow does not close by itself."""
    page = Adw.PreferencesPage()
    voices = Adw.PreferencesGroup(title=t("voice_group"))
    engine_ids = list(ENGINES)
    engine_row = Adw.ComboRow(title=t("engine"), model=Gtk.StringList.new([ENGINES[e][0] for e in engine_ids]))
    voice_row = Adw.ComboRow(title=t("voice"))
    listen = Gtk.Button(icon_name="media-playback-start-symbolic", valign=Gtk.Align.CENTER, tooltip_text=t("try"),
                        css_classes=["flat", "circular"])
    voice_row.add_suffix(listen)
    voices.add(engine_row)
    voices.add(voice_row)
    group = Adw.PreferencesGroup(title=t("talk_group"))
    keep = Adw.SwitchRow(title=t("continuous"), active=bool(talk.config["continuous"]))
    group.add(keep)
    power_ids = list(settings.POWERS)
    power_row = Adw.ComboRow(title=t("power"), model=Gtk.StringList.new([t(f"power_{p}") for p in power_ids]))
    power_row.set_selected(power_ids.index(power_shown(talk.config)))
    power_row.set_subtitle(t(f"power_{power_shown(talk.config)}_note"))
    group.add(power_row)
    manner = Adw.EntryRow(title=t("manner"), text=talk.config.get("persona", ""), show_apply_button=True)
    group.add(manner)
    page.add(voices)
    page.add(group)

    def power_changed(*_):
        """Another power: another talk."""
        power = power_ids[power_row.get_selected()]
        power_row.set_subtitle(t(f"power_{power}_note"))
        if power != power_shown(talk.config):
            talk.config["mode"] = settings.POWERS[power]
            if power == "smart":
                talk.config["custom"] = dict(settings.CUSTOM)
            settings.save(talk.config)
            talk.renew()

    def manner_changed(*_):
        """Another manner: another talk."""
        talk.config["persona"] = manner.get_text().strip()[:500]
        settings.save(talk.config)
        talk.renew()

    def fill_voices(*_):
        """The voices of the engine chosen."""
        engine = engine_ids[engine_row.get_selected()]
        engine_row.set_subtitle(t(ENGINES[engine][1]))
        options = voices_for(engine)
        voice_row.set_model(Gtk.StringList.new([label for _v, label in options]))
        ids = [v for v, _label in options]
        voice_row.set_selected(ids.index(talk.config["voice"]) if talk.config["voice"] in ids else 0)

    def voice_changed(*_):
        """From the next sentence on."""
        engine = engine_ids[engine_row.get_selected()]
        options = voices_for(engine)
        talk.config["engine"] = engine
        talk.config["voice"] = options[min(voice_row.get_selected(), len(options) - 1)][0]
        settings.save(talk.config)
        talk.speaker.warm(engine, talk.config["voice"])

    def keep_changed(*_):
        """Whether the microphone opens by itself after an answer."""
        talk.config["continuous"] = keep.get_active()
        settings.save(talk.config)

    engine_row.set_selected(engine_ids.index(talk.config["engine"]))
    fill_voices()
    engine_row.connect("notify::selected", lambda *_: (fill_voices(), voice_changed()))
    voice_row.connect("notify::selected", voice_changed)
    listen.connect("clicked", lambda *_: talk.try_voice())
    keep.connect("notify::active", keep_changed)
    power_row.connect("notify::selected", power_changed)
    manner.connect("apply", manner_changed)
    dialog = Adw.PreferencesDialog(title=t("settings").rstrip("…"), content_width=540)
    dialog.add(page)
    dialog.connect("closed", lambda *_: setattr(talk, "held", False))
    talk.held = True
    dialog.present(None)
