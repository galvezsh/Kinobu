"""Willow, the voice assistant of Kinobu. It listens (PipeWire + Handy), answers with a headless Claude Code (Haiku at
low effort by default, or more from its settings) whose only tools are Willow's own (kinobu/willow/: the desk asks
before what cannot be undone or goes out) and speaks the answer sentence by sentence (tts_worker.py: Kokoro or Piper).
Here is the application; the talk is in willow/talk.py, and its window, willow_capsule.py, only draws it. Closed, what was under way ends by
itself and is told in a notice, as with the screen locked; the talk is forgotten five minutes later, and with it this
process.
The microphone follows the system's mute (Super+Alt+K); with the sound muted it answers in text.
Settings (engine, voice, listening mode, power, an optional manner) live in ~/.config/kinobu/voice.json.
kinobu-launch voice opens it (Super+Shift+Space).
What has no window (settings, prompt, Claude Code, hearing, speaking, the tools) is in kinobu/willow/."""
import argparse
import signal
import sys
import textwrap
import threading
from collections.abc import Callable
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from kinobu.apps.willow_capsule import Capsule  # noqa: E402
from kinobu.tools import notify  # noqa: E402
from kinobu.willow import process, server, shell, states  # noqa: E402
from kinobu.willow.settings import t  # noqa: E402
from kinobu.willow.speak import prepare  # noqa: E402
from kinobu.willow.talk import Conversation  # noqa: E402

APP_ID = "os.kinobu.Voice"
NOTICES = ("org.freedesktop.Notifications", "/org/freedesktop/Notifications", "org.freedesktop.Notifications")
TOLD = 400                                     # characters of a notice


def told() -> Path:
    """Where the number of its last notice is kept."""
    return notify.marks() / "willow.id"


class Willow(Adw.Application):
    """The process: one talk and its window."""

    def __init__(self):
        """Nothing open."""
        super().__init__(application_id=APP_ID)
        GLib.set_prgname(APP_ID)               # its settings are not one of its windows for GTK: "python3" in the dock
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, self.quit)
        self.talk, self.capsule, self.door, self.presence, self.awake = None, None, None, None, 0
        self.other = None                      # its settings or its examples, while they are open in the capsule's place

    def do_activate(self) -> None:
        """The key: the first time, and each time after."""
        begins = self.talk is None
        try:
            self.pressed()
        except Exception:
            if begins:                         # half made, it would stay with its name, and its key would do nothing (run.py tells it)
                self.quit()
            raise

    def pressed(self) -> None:
        """The window comes, or Willow listens."""
        if self.other:
            self.other.close()                 # which brings the capsule back
            return
        if self.talk is None:
            server.sweep()
            self.talk = Conversation(self.notice)
            self.hold()                        # closed, it stays a while
            self.capsule = Capsule(self, self.talk, self.aside)
            self.door = shell.Door(self.get_dbus_connection(), lambda: self.talk.happens("esc"), lambda: self.talk.happens("erase"))
            self.talk.mind.meet(self.door)
            self.presence = shell.Presence(self.get_dbus_connection(), self.talk.leave_alone)
            self.talk.connect("state", self.on_state)
            self.talk.connect("over", lambda _talk: self.quit())
        if self.talk.open_now:
            self.capsule.come()             # it may be behind
        self.seen()
        self.talk.happens("key")

    def aside(self, show: Callable[[Conversation], Adw.Dialog]) -> None:
        """A window of its own in the capsule's place. Willow closes, and is back with the same talk when that one is
        closed, however long it was open."""
        self.talk.hold("window", True)
        self.talk.happens("close")
        self.other = show(self.talk)
        self.other.connect("closed", self.back)

    def back(self, _other: Adw.Dialog) -> None:
        """As if the key had been pressed; only then is the talk let go."""
        self.other = None
        self.seen()
        self.talk.happens("key")
        self.talk.hold("window", False)

    def do_shutdown(self) -> None:
        """The session ends, or it is told to."""
        if self.talk:
            self.talk.end()
            for part in (self.door, self.presence):
                if part:                       # it may not have begun whole
                    part.close()
            process.last()
        Adw.Application.do_shutdown(self)

    def on_state(self, talk: Conversation, state: str) -> None:
        """Its window comes and goes with it, and the screen does not go off while they talk."""
        if state == "closed":
            self.capsule.set_visible(False)
        elif not self.capsule.get_visible():
            self.capsule.come()
        self.door.esc(state in states.TAKES_ESC and not talk.held)
        self.door.erase(talk.can_erase() and not talk.held)
        awake = state not in ("closed", "paused", "muted")
        if awake and not self.awake:
            self.awake = self.inhibit(self.capsule, Gtk.ApplicationInhibitFlags.IDLE, t("app"))
        elif self.awake and not awake:
            self.uninhibit(self.awake)
            self.awake = 0

    def notice(self, event: str, text: str) -> None:
        """What happened with Willow out of sight: the agents' sound for it and, if it has words, a notice like
        theirs. A click on it brings Willow, also when this process has ended."""
        threading.Thread(target=notify.chime, args=(event,), daemon=True).start()    # it asks GNOME first
        if text:
            notify.notice(t("app"), "normal", f"{'❌' if event == 'failed' else '✅'} {t('app')}",
                          textwrap.shorten(text, TOLD, placeholder="…"), told(), APP_ID, APP_ID)

    def seen(self) -> None:
        """Willow is in front of the person: its notice goes."""
        if number := notify.take_away(told()):
            self.get_dbus_connection().call(*NOTICES, "CloseNotification", GLib.Variant("(u)", (number,)), None,
                                            Gio.DBusCallFlags.NONE, -1, None, None)
        told().unlink(missing_ok=True)


def main(argv=None):
    """Open Willow, or set its voice up."""
    p = argparse.ArgumentParser(prog="willow")
    p.add_argument("--prepare", action="store_true", help="set up the voice worker (Kinobu's voice block)")
    args = p.parse_args(argv)
    if args.prepare:
        return prepare()
    return Willow().run([])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
