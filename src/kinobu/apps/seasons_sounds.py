"""The look's sounds: those of the login and the logout."""

import os

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from kinobu import look as engine  # noqa: E402
from kinobu.apps.seasons_parts import t, whereabouts  # noqa: E402


class SoundGroup:
    """One session sound (login or logout): on or off, Kinobu's or one of your own, and Listen."""

    def __init__(self, win, which):
        """The switch of a sound, and the ones to choose from."""
        self.win, self.which = win, which
        self.group = Adw.PreferencesGroup(title=t(f"sound_{which}"))
        self.switch = Adw.SwitchRow(title=t(f"sound_{which}_on"), subtitle=t(f"sound_{which}_desc"))
        self.switch.connect("notify::active", self.on_switch)
        self.group.add(self.switch)
        self.kinobu = self.choice_row(t("sound_kinobu"), t(f"sound_kinobu_{which}"), "kinobu")
        self.own = self.choice_row(t("sound_own"), "", "own", group=self.kinobu.check)
        choose = Gtk.Button(label=t("sound_choose"), valign=Gtk.Align.CENTER)
        choose.connect("clicked", lambda _b: self.choose())
        self.own.add_suffix(choose)
        self.choose_button = choose
        self.quiet = False

    def choice_row(self, title, subtitle, choice, group=None):
        """One of them, with a button to hear it."""
        row = Adw.ActionRow(title=title, subtitle=subtitle, activatable=True, use_markup=False)      # the name of their file
        row.check = Gtk.CheckButton(group=group, valign=Gtk.Align.CENTER)
        row.check.connect("toggled", self.on_choice, choice)
        row.add_prefix(row.check)
        row.set_activatable_widget(row.check)
        row.listen = Gtk.Button(icon_name="media-playback-start-symbolic", tooltip_text=t("listen"),
                                valign=Gtk.Align.CENTER, css_classes=["flat"])
        row.listen.connect("clicked", lambda _b: self.win.listen(
            engine.kinobu_sound(self.which) if choice == "kinobu" else engine.own_sound(self.which)))
        row.add_suffix(row.listen)
        self.group.add(row)
        return row

    def pick(self, value, message):
        """Use this one, and say so."""
        self.win.run(lambda: engine.pick_sound(self.which, value), message)

    def on_switch(self, row, _pspec):
        """Kinobu's, or none."""
        if not self.quiet:
            self.pick("kinobu" if row.get_active() else "off",
                      t(f"sound_{self.which}_now_on") if row.get_active() else t(f"sound_{self.which}_now_off"))

    def on_choice(self, check, choice):
        """One of the list; without a file of the person's, it is asked for."""
        if self.quiet or not check.get_active():
            return
        if choice == "own" and not engine.own_sound(self.which):
            self.choose()   # nothing of your own yet: pick a file first
        else:
            self.pick(choice, t("sound_now_kinobu") if choice == "kinobu" else t("sound_now_own"))

    def choose(self):
        """Ask for a file of the person's."""
        dialog = Gtk.FileDialog(title=t("sound_choose_title"), modal=True)
        audio = Gtk.FileFilter(name=t("sound_files"))
        for suffix in engine.SOUND_TYPES:
            audio.add_suffix(suffix.lstrip("."))
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(audio)
        dialog.set_filters(filters)
        music = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_MUSIC)
        if music and os.path.isdir(music):
            dialog.set_initial_folder(Gio.File.new_for_path(music))

        def chosen(dlg, result):
            """The file, or none."""
            try:
                path = whereabouts(dlg.open_finish(result))
            except GLib.Error:   # cancelled: the radio goes back to what is in use
                self.refresh(self.win.state)
                return
            self.pick(path, t("sound_now_own"))
        dialog.open(self.win.get_root(), None, chosen)

    def refresh(self, state, busy=False):
        """The sound that is chosen. While something is being changed the controls stay as they were put."""
        choice = engine.sound_choice(self.which, state["look"])
        own = engine.own_sound(self.which)
        if not busy:
            self.quiet = True
            self.switch.set_active(choice != "off")
            if choice != "off":
                (self.own if choice == "own" else self.kinobu).check.set_active(True)
            self.quiet = False
        self.own.set_subtitle(os.path.basename(own) if own else t("sound_own_none"))
        self.own.listen.set_sensitive(bool(own))
        for row in (self.kinobu, self.own):
            row.set_sensitive(not busy and choice != "off")
        self.switch.set_sensitive(not busy)
        self.choose_button.set_sensitive(not busy and choice != "off")


class SoundsPage:
    """The page of the two sounds of the session."""
    def __init__(self, win):
        """Both, and a word when GNOME's own switch silences them."""
        page = Adw.PreferencesPage(description=t("sounds_intro"))
        # GNOME's alert sounds off silence both: said here, with the way to Settings
        self.muted = Adw.PreferencesGroup()
        row = Adw.ActionRow(title=t("sounds_muted"), subtitle=t("sounds_muted_desc"))
        row.add_prefix(Gtk.Image(icon_name="audio-volume-muted-symbolic"))
        settings = Gtk.Button(label=t("sounds_settings"), valign=Gtk.Align.CENTER)
        settings.connect("clicked", lambda _b: Gio.AppInfo.create_from_commandline(
            "gnome-control-center sound", None, Gio.AppInfoCreateFlags.NONE).launch([], None))
        row.add_suffix(settings)
        self.muted.add(row)
        page.add(self.muted)
        self.groups = [SoundGroup(win, "login"), SoundGroup(win, "logout")]
        for g in self.groups:
            page.add(g.group)
        hint = Adw.PreferencesGroup(description=t("sounds_hint"))
        page.add(hint)
        self.widget = page

    def refresh(self, state, busy=False):
        """What is in use now."""
        sound = engine.settings("org.gnome.desktop.sound")
        self.muted.set_visible(bool(sound) and not sound.get_boolean("event-sounds"))
        for g in self.groups:
            g.refresh(state, busy)
