# Willow, the voice assistant of Kinobu. It listens (PipeWire + Handy), answers with a small headless
# agent (Haiku at low effort by default, or more power from its settings: read-only commands, the
# web, kinobu-do's safe actions, a look at the screen, Kinobu's skill read on demand) and speaks the answer
# sentence by sentence (tts_worker.py: Kokoro or Piper). Quick checks that need more care run in the background on a stronger
# model; real work goes to the full agent in a terminal. Esc closes it and the talk is forgotten.
# The microphone follows the system's mute (Super+Alt+K); with the sound muted it answers in text.
# Settings (engine, voice, listening mode, power, an optional manner) live in ~/.config/kinobu/voice.json.
# kinobu-launch voice opens it (Super+Shift+Space); --demo plays a scripted show.
# What has no window (settings, prompt, Claude Code, hearing, speaking) is in kinobu/willow/.
import argparse
import math
import os
import random
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Gtk  # noqa: E402

from kinobu.apps.willow_orb import Sphere  # noqa: E402
from kinobu.willow import settings  # noqa: E402
from kinobu.willow.claude import Background, Talk  # noqa: E402
from kinobu.willow.hear import Listener, muted, transcribe  # noqa: E402
from kinobu.willow.prompt import gender_note  # noqa: E402
from kinobu.willow.settings import ENGINES, agent_name, agent_path, t, voices_for  # noqa: E402
from kinobu.willow.speak import URL, Speaker, envelope, prepare, sample, unspoken  # noqa: E402

APP_ID = "os.kinobu.Voice"
BACKGROUND = re.compile(r"\[\[\s*background:\s*(.+?)\]\]", re.S | re.I)
SENTENCE = re.compile(r"(.+?[.!?…:;])(\s+|$)", re.S)
CLOSE = re.compile(r"\[\[\s*close\s*\]\]", re.I)
DELEGATE = re.compile(r"\[\[\s*delegate:\s*(.+?)\]\]", re.S | re.I)

CSS = """
.kinobu-voice .kinobu-status { font-weight: 600; letter-spacing: 0.02em; }
.kinobu-voice .kinobu-dot { color: var(--accent-color); font-size: 70%; }
.kinobu-voice .kinobu-dot.off { color: var(--destructive-color); }
.kinobu-voice .kinobu-bubble { padding: 9px 13px; border-radius: 14px; }
.kinobu-voice .kinobu-bubble.them { border-bottom-left-radius: 4px;
  border-left: 3px solid var(--accent-bg-color);
  background-color: color-mix(in srgb, var(--accent-bg-color) 12%, transparent); }
.kinobu-voice .kinobu-bubble.me { border-bottom-right-radius: 4px;
  background-color: color-mix(in srgb, currentColor 8%, transparent); }
.kinobu-voice .kinobu-who { font-weight: 800; font-size: 75%; letter-spacing: 0.06em; opacity: 0.6; }
.kinobu-voice .them .kinobu-who { color: var(--accent-color); opacity: 1; }
.kinobu-voice .kinobu-card { padding: 12px 14px; border-left: 3px solid var(--accent-bg-color); }
.kinobu-voice .kinobu-chip { padding: 2px 10px; border-radius: 999px; font-size: 90%;
  background-color: color-mix(in srgb, var(--accent-bg-color) 15%, transparent); }
.kinobu-voice entry.kinobu-entry { border-radius: 999px; min-height: 40px; padding: 0 16px; }
.kinobu-voice button.kinobu-mic, .kinobu-voice button.kinobu-hush { min-width: 44px; min-height: 44px;
  padding: 0; }
.kinobu-voice button.kinobu-mic:not(:checked) { background-color: var(--destructive-bg-color);
  color: var(--destructive-fg-color); }
"""


def linked(text):
    """Pango markup of a text with its web addresses as links (the window's answer)."""
    parts, last = [], 0
    for m in URL.finditer(text):
        href = m.group(0) if m.group(0).lower().startswith("http") else "https://" + m.group(0)
        parts += [GLib.markup_escape_text(text[last:m.start()]),
                  f'<a href="{GLib.markup_escape_text(href)}">{GLib.markup_escape_text(m.group(0))}</a>']
        last = m.end()
    return "".join(parts + [GLib.markup_escape_text(text[last:])])


def power_shown(config):
    """The line of the settings for the mode chosen: they still have the three of Kinobu 0.5."""
    return "smart" if config["mode"] == "custom" else settings.power(config)


class VoiceWindow(Adw.ApplicationWindow):
    def __init__(self, app, args):
        super().__init__(application=app, title=t("app"), default_width=520, default_height=620)
        self.add_css_class("kinobu-voice")      # added: css_classes= would drop "background"
        self.args, self.timers, self.player = args, [], None
        self.config = settings.load()
        self.continuous = bool(self.config["continuous"])
        self.real, self.busy, self.mic_muted, self.sound_muted, self.syncing = False, False, False, False, False
        self.hushed = False                     # the user cut the voice: the rest of the turn is not spoken

        header = Adw.HeaderBar(title_widget=Adw.WindowTitle(title=t("app")), css_classes=["flat"],
                               decoration_layout=":close")
        gear = Gtk.Button(icon_name="emblem-system-symbolic", tooltip_text=t("settings").rstrip("…"))
        gear.connect("clicked", lambda *_: self.show_settings())
        header.pack_start(gear)

        self.sphere = Sphere()
        self.dot = Gtk.Label(label="●", css_classes=["kinobu-dot"])
        self.status = Gtk.Label(css_classes=["title-4", "kinobu-status"])
        status = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER)
        status.append(self.dot)
        status.append(self.status)
        self.hint = Gtk.Label(css_classes=["dim-label", "caption"], visible=False, margin_top=2)

        self.talk = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10,
                            margin_start=18, margin_end=18, margin_top=10, margin_bottom=8)
        self.scroll = Gtk.ScrolledWindow(child=self.talk, vexpand=True, margin_top=10,
                                         hscrollbar_policy=Gtk.PolicyType.NEVER)

        self.entry = Gtk.Entry(placeholder_text=t("type"), hexpand=True, css_classes=["kinobu-entry"])
        self.entry.connect("activate", self.on_typed)
        self.mic = Gtk.ToggleButton(icon_name="audio-input-microphone-symbolic", active=True,
                                    valign=Gtk.Align.CENTER,
                                    css_classes=["circular", "suggested-action", "kinobu-mic"])
        self.mic.connect("toggled", self.on_mic)
        # Stop: cuts the voice at once (also Esc and Super+Shift+Space again); only while it speaks
        self.hush = Gtk.Button(icon_name="media-playback-stop-symbolic", tooltip_text=t("stop_talking"),
                               valign=Gtk.Align.CENTER, visible=False,
                               css_classes=["circular", "destructive-action", "kinobu-hush"])
        self.hush.connect("clicked", lambda *_: self.interrupt())
        bottom = Gtk.Box(spacing=10, margin_start=16, margin_end=16, margin_bottom=16, margin_top=6)
        bottom.append(self.entry)
        bottom.append(self.hush)
        bottom.append(self.mic)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        for part in (self.sphere, status, self.hint, self.scroll, bottom):
            box.append(part)
        view = Adw.ToolbarView(content=box)
        view.add_top_bar(header)
        self.set_content(view)

        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.on_key)
        self.add_controller(keys)
        self.connect("close-request", self.on_close)
        touch = Gtk.GestureClick()
        touch.connect("released", lambda *_: self.listen_now())
        self.sphere.add_controller(touch)
        self.set_state("listening")

    # ---- states -------------------------------------------------------------------------
    def set_state(self, state):
        self.sphere.state, self.sphere.level = state, 0.0
        self.status.set_label(t(state))
        if state in ("paused", "muted"):
            self.dot.add_css_class("off")
        else:
            self.dot.remove_css_class("off")
        self.hint.set_label(t("hint_muted" if state == "muted" else "hint_paused"))
        self.hint.set_visible(state in ("paused", "muted"))
        self.hush.set_visible(state == "speaking" and not self.sound_muted)
        if self.real:
            self.listener.enabled = state == "listening" and not self.mic_muted

    def after_answer(self):
        if self.real and self.read_background():
            return
        if self.real and self.mic_muted:
            self.set_state("muted")
        else:
            self.set_state("listening" if self.continuous and self.mic.get_active() else "paused")
        self.last_activity = time.monotonic()

    def later(self, seconds, func):
        self.timers.append(GLib.timeout_add(int(seconds * 1000), lambda: func() and False))

    def cancel(self):
        for timer in self.timers:
            GLib.source_remove(timer)
        self.timers.clear()
        self.stop_audio()

    # ---- conversation -------------------------------------------------------------------
    def bubble(self, who, text, mine):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3,
                      css_classes=["kinobu-bubble", "me" if mine else "them"],
                      halign=Gtk.Align.END if mine else Gtk.Align.START)
        box.append(Gtk.Label(label=who.upper(), xalign=0, css_classes=["kinobu-who"]))
        label = Gtk.Label(label=text, xalign=0, wrap=True, max_width_chars=40, selectable=True)
        box.append(label)
        self.talk.append(box)
        self.later(0.05, self.scroll_down)
        return label

    def card(self, agent, folder, task, on_open=None):
        row = Gtk.Box(spacing=12, css_classes=["card", "kinobu-card"])
        row.append(Gtk.Image(icon_name="utilities-terminal-symbolic", pixel_size=28,
                             css_classes=["accent"], valign=Gtk.Align.CENTER))
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, hexpand=True)
        text.append(Gtk.Label(label=agent, xalign=0, css_classes=["heading"]))
        chip = Gtk.Box(spacing=6, halign=Gtk.Align.START, css_classes=["kinobu-chip"])
        chip.append(Gtk.Image(icon_name="folder-symbolic"))
        chip.append(Gtk.Label(label=folder))
        text.append(chip)
        text.append(Gtk.Label(label=task, xalign=0, wrap=True, css_classes=["dim-label"]))
        row.append(text)
        button = Gtk.Button(label=t("open_agent" if on_open else "open"), valign=Gtk.Align.CENTER,
                            css_classes=["pill", "suggested-action"])
        if on_open:
            button.connect("clicked", lambda *_: on_open(task))
        row.append(button)
        self.talk.append(row)
        self.later(0.05, self.scroll_down)

    def scroll_down(self):
        adj = self.scroll.get_vadjustment()
        adj.set_value(adj.get_upper() - adj.get_page_size())

    def say(self, text, audio=None, done=None):
        """Shows the answer word by word while the orb follows the voice (or a fake one)."""
        self.set_state("speaking")
        label, words = self.bubble(t("app"), "", False), text.split()
        if audio:
            env, length = envelope(audio)
            self.player = subprocess.Popen(["pw-play", audio])
        else:
            length = len(words) * 0.32
            env = [abs(math.sin(i / 3)) * random.uniform(0.5, 1) for i in range(int(length / 0.02))]
        start = time.monotonic()

        def step():
            if self.sphere.state not in ("speaking", "delegating"):
                return False
            pos = time.monotonic() - start
            if pos >= length:
                label.set_label(text)
                self.player = None
                (done or self.after_answer)()
                return False
            self.sphere.level = env[min(int(pos / 0.02), len(env) - 1)]
            label.set_label(" ".join(words[:max(1, int(len(words) * pos / length) + 1)]))
            return True
        self.timers.append(GLib.timeout_add(20, step))

    def speaking(self):
        return self.sphere.state == "speaking" or (self.real and self.speaker.busy())

    def interrupt(self):
        """Cuts the voice at once: what was left to say is dropped, the whole answer stays in the
        window and Willow listens again. If the answer is still being written, it ends in silence."""
        if not self.speaking():
            return False
        self.hushed = True
        self.hush.set_visible(False)
        self.stop_audio()
        if not self.real:                                   # the demo: end the fake answer
            self.cancel()
            self.after_answer()
            return True
        self.speaker.stop()
        self.env = []
        if self.answer_label is not None:
            self.answer_label.set_label(self.visible())
        if not self.busy or self.turn_done:
            self.finish_turn()
        return True

    def stop_audio(self):
        if self.player and self.player.poll() is None:
            self.player.terminate()
        self.player = None

    # ---- real mode ----------------------------------------------------------------------
    def start_engine(self):
        self.real, self.tmp = True, tempfile.mkdtemp(prefix="kinobu-voice-")
        self.env, self.env_start, self.answer, self.spoken = [], 0.0, "", 0
        self.answer_label, self.turn_done, self.last_activity = None, True, time.monotonic()
        self.to_read = []                       # background answers waiting for their turn to be read
        self.listener = Listener(self.on_utterance, self.tmp)
        self.agent = Talk(self.config, self.on_delta, self.on_done, self.on_tool)
        self.agent_voice = self.config["voice"]
        self.speaker = Speaker(self.tmp, self.on_play, self.on_spoken)
        self.speaker.warm(self.config["engine"], self.config["voice"])
        self.listener.start()
        GLib.timeout_add(20, self.animate)
        GLib.timeout_add(500, self.poll_system)
        self.poll_system()
        if not self.agent.ready():
            self.bubble(t("app"), t("no_agent"), False)
        self.after_answer()

    def animate(self):
        if self.sphere.state == "listening":
            self.sphere.level = self.listener.level
        elif self.sphere.state == "speaking" and self.env:
            i = int((time.monotonic() - self.env_start) / 0.02)
            self.sphere.level = self.env[i] if i < len(self.env) else 0.0
        return True

    def poll_system(self):
        mic, self.sound_muted = muted("@DEFAULT_AUDIO_SOURCE@"), muted("@DEFAULT_AUDIO_SINK@")
        if mic != self.mic_muted or self.mic.get_active() == mic:
            self.mic_muted, self.syncing = mic, True
            self.mic.set_active(not mic)
            self.syncing = False
            if not self.busy:
                self.after_answer()
        self.read_background()
        idle = time.monotonic() - self.last_activity
        if self.sphere.state == "listening" and idle > float(self.config["idle_close"]):
            self.close()
            return False
        return True

    def listen_now(self):
        if self.real and not self.busy and not self.mic_muted:
            self.set_state("listening")
            self.last_activity = time.monotonic()

    def on_utterance(self, path):
        self.listener.talking = False
        if self.busy:
            return
        self.busy, self.last_activity = True, time.monotonic()
        self.set_state("transcribing")

        def work():
            text = transcribe(path)
            try:
                os.remove(path)
            except OSError:
                pass
            GLib.idle_add(self.on_heard, text)
        threading.Thread(target=work, daemon=True).start()

    def on_heard(self, text):
        if not text:
            self.busy = False
            self.after_answer()
            return
        self.busy = False
        self.ask(text)

    def ask(self, text):
        self.speaker.stop()
        self.hushed = False
        self.bubble(t("you"), text, True)
        message = text
        if gender_note(self.config["voice"]) != gender_note(self.agent_voice):
            message = (f"(Note from the app: the voice changed; from now on speak of yourself in the "
                       f"{gender_note(self.config['voice'])} form.)\n{text}")
            self.agent_voice = self.config["voice"]
        if not self.agent.ready() or not self.agent.send(message):
            self.bubble(t("app"), t("no_agent"), False)
            self.after_answer()
            return
        self.busy, self.answer, self.spoken, self.answer_label, self.turn_done = True, "", 0, None, False
        self.set_state("thinking")

    def visible(self):
        """The answer without the [[delegate: …]] or [[background: …]] line, which is for the app."""
        cut = self.answer.find("[[")
        return (self.answer if cut < 0 else self.answer[:cut]).strip()

    def speak_ready(self, final):
        text = self.visible()
        rest = text[self.spoken:]
        while True:
            m = SENTENCE.match(rest)
            if not m or (not final and not m.group(2)):          # the last one may still grow
                break
            self.queue_sentence(m.group(1))
            self.spoken += m.end()
            rest = text[self.spoken:]
        if final and rest.strip():
            self.queue_sentence(rest)
            self.spoken = len(text)

    def queue_sentence(self, sentence):
        sentence = unspoken(sentence)
        if sentence and not self.sound_muted and not self.hushed and self.config["engine"] in ENGINES:
            self.speaker.say(sentence, self.config["engine"], self.config["voice"])

    def on_delta(self, piece):
        if not self.busy or self.turn_done:
            return
        if self.answer_label is None:
            self.answer_label = self.bubble(t("app"), "", False)
            self.set_state("speaking")
        self.answer += piece
        self.answer_label.set_label(self.visible())
        self.speak_ready(final=False)
        self.later(0.02, self.scroll_down)

    def on_done(self, error):
        if not self.busy or self.turn_done:
            return
        self.turn_done = True
        if error and not self.answer:
            self.bubble(t("app"), t("agent_error"), False)
        self.speak_ready(final=True)
        if self.answer_label is not None:
            self.answer_label.set_markup(linked(self.visible()))
        self.closing = bool(CLOSE.search(self.answer))
        task = DELEGATE.search(self.answer)
        if task:
            self.card(agent_name(), "~", task.group(1).strip(), self.launch_agent)
        job = BACKGROUND.search(self.answer)
        if job and not getattr(self, "background_busy", False):
            self.background_busy = True
            Background(self.config, job.group(1).strip(), self.on_background)
        if self.sound_muted and self.answer:
            self.hint.set_label(t("sound_off"))
            self.hint.set_visible(True)
        elif self.speaker.failed:
            self.hint.set_label(t("no_voice"))
            self.hint.set_visible(True)
        if not self.speaker.busy():
            self.finish_turn()

    def on_tool(self, name):
        if self.busy and not self.turn_done:
            self.status.set_label(t("using_web" if name.startswith("Web") else
                                    "using_read" if name == "Read" else "using_bash"))

    def on_background(self, answer):
        """A background check finished: a notice (the window may be closed by now), and if the
        window is still open, the answer in the talk, read aloud when its turn comes."""
        self.background_busy = False
        title = t("background_done") if answer else t("background_failed")
        try:
            subprocess.Popen(["notify-send", "-a", t("app"), "-i", APP_ID, title, (answer or "")[:400]])
        except OSError:
            pass
        if answer and self.get_visible():
            self.to_read.append(answer)
            self.read_background()

    def read_background(self):
        """Read the next background answer as a turn of its own, with the microphone off. It waits
        while the person speaks or another turn goes on (poll_system and after_answer ask again).
        True when a turn was started."""
        if not self.to_read or self.busy or self.listener.talking or self.speaker.busy():
            return False
        answer = self.to_read.pop(0)
        self.busy, self.turn_done, self.hushed = True, True, False
        self.answer_label, self.answer = None, ""
        self.set_state("speaking")
        self.bubble(t("app"), answer, False).set_markup(linked(answer))
        for sentence in re.split(r"(?<=[.!?])\s+", answer):
            self.queue_sentence(sentence)
        if not self.speaker.busy():                         # no sound: it is only shown
            self.finish_turn()
        return True

    def try_voice(self):
        """The settings' sample of the chosen voice: a turn too, so the microphone does not hear it."""
        if self.busy and not self.turn_done:                # an answer is being written: not now
            return
        self.speaker.stop()
        self.busy, self.turn_done, self.answer_label, self.answer = True, True, None, ""
        self.set_state("speaking")
        self.speaker.say(t("sample"), self.config["engine"], self.config["voice"])

    def on_play(self, env):
        self.env, self.env_start = env, time.monotonic()

    def on_spoken(self):
        if self.busy and self.turn_done and not self.speaker.busy():   # more may have been queued since
            self.finish_turn()

    def finish_turn(self):
        self.busy, self.env, self.hushed = False, [], False
        if getattr(self, "restart_pending", False):
            self.restart_agent()
        if getattr(self, "closing", False):                 # "goodbye": close once it has spoken
            self.later(0.8, self.close)
            return
        self.after_answer()

    def launch_agent(self, task):
        """Opens your agent in a terminal, in your home folder, with the task already typed."""
        path = agent_path()
        if not path:
            return
        command = f"{shlex.quote(path)} {shlex.quote(task)}"
        home = os.path.expanduser("~")
        try:
            subprocess.Popen(["ptyxis", "--new-window", "-x", command], cwd=home)
        except OSError:
            subprocess.Popen(["gnome-terminal", "--", "bash", "-lc", command], cwd=home)

    def on_close(self, *_):
        self.stop_audio()
        if self.real:
            self.listener.stop()
            self.agent.stop()
            self.speaker.close()
            shutil.rmtree(self.tmp, ignore_errors=True)       # only this window's own temp folder
        return False

    # ---- demo ---------------------------------------------------------------------------
    def fake_voice(self, seconds):
        """The user 'speaks' for a while: the orb beats as a microphone would make it."""
        end = time.monotonic() + seconds

        def step():
            if time.monotonic() >= end or self.sphere.state != "listening":
                self.sphere.level = 0
                return False
            self.sphere.level = random.uniform(0.3, 1)
            return True
        self.timers.append(GLib.timeout_add(90, step))

    def start_demo(self):
        self.cancel()
        child = self.talk.get_first_child()
        while child:
            self.talk.remove(child)
            child = self.talk.get_first_child()
        self.mic.set_active(True)
        self.set_state("listening")
        self.later(0.8, lambda: self.fake_voice(2.0))
        self.later(3.6, lambda: self.set_state("transcribing"))
        self.later(4.3, lambda: self.bubble(t("you"), t("q1"), True))
        self.later(4.4, lambda: self.set_state("thinking"))
        self.later(6.2, lambda: self.say(t("a1"), sample(self.config["engine"], self.config["voice"]),
                                         self.demo_second))

    def demo_second(self):
        self.after_answer()
        if self.sphere.state != "listening":
            return
        self.later(0.6, lambda: self.fake_voice(1.4))
        self.later(2.8, lambda: self.set_state("transcribing"))
        self.later(3.4, lambda: self.bubble(t("you"), t("q2"), True))
        self.later(3.5, lambda: self.set_state("thinking"))
        self.later(4.8, lambda: self.set_state("delegating"))
        self.later(4.9, lambda: self.card(t("agent"), t("folder"), t("task")))
        self.later(5.4, lambda: self.say(t("a2")))

    # ---- input --------------------------------------------------------------------------
    def on_typed(self, entry):
        text = entry.get_text().strip()
        if not text:
            return
        if self.real:
            if not self.busy:
                entry.set_text("")
                self.ask(text)
            return
        entry.set_text("")
        self.cancel()
        self.bubble(t("you"), text, True)
        self.set_state("thinking")
        self.later(1.0, lambda: self.say(t("typed")))

    def on_mic(self, button):
        button.set_icon_name("audio-input-microphone-symbolic" if button.get_active()
                             else "microphone-disabled-symbolic")
        if self.real:
            if not self.syncing:                       # the button mutes the system's microphone
                self.mic_muted = not button.get_active()
                subprocess.run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "1" if self.mic_muted else "0"])
                if not self.busy:
                    self.after_answer()
            return
        if button.get_active():
            self.set_state("listening")
        else:
            self.cancel()
            self.set_state("paused")

    def on_key(self, _ctl, keyval, _code, mods):
        if keyval == Gdk.KEY_Escape:                   # first it stops talking, then it closes
            if not self.interrupt():
                self.close()
            return True
        if keyval in (Gdk.KEY_m, Gdk.KEY_M) and mods & Gdk.ModifierType.CONTROL_MASK:
            self.mic.set_active(not self.mic.get_active())
            return True
        return False

    def restart_agent(self):
        """A new power or manner: a new agent from the next question on (the talk starts afresh)."""
        if not self.real:
            return
        if self.busy:                                   # after the answer in progress
            self.restart_pending = True
            return
        self.restart_pending = False
        self.agent.stop()
        self.agent = Talk(self.config, self.on_delta, self.on_done, self.on_tool)
        self.hint.set_label(t("restarted"))
        self.hint.set_visible(True)

    # ---- settings -----------------------------------------------------------------------
    def show_settings(self):
        page = Adw.PreferencesPage()
        voices = Adw.PreferencesGroup(title=t("voice_group"))
        engine_ids = list(ENGINES)
        engine_row = Adw.ComboRow(title=t("engine"),
                                  model=Gtk.StringList.new([ENGINES[e][0] for e in engine_ids]))
        voice_row = Adw.ComboRow(title=t("voice"))
        listen = Gtk.Button(icon_name="media-playback-start-symbolic", valign=Gtk.Align.CENTER,
                            tooltip_text=t("try"), css_classes=["flat", "circular"])
        voice_row.add_suffix(listen)
        voices.add(engine_row)
        voices.add(voice_row)
        talk = Adw.PreferencesGroup(title=t("talk_group"))
        keep = Adw.SwitchRow(title=t("continuous"), active=self.continuous)
        talk.add(keep)
        power_ids = list(settings.POWERS)
        power_row = Adw.ComboRow(title=t("power"), model=Gtk.StringList.new([t(f"power_{p}") for p in power_ids]))
        power_row.set_selected(power_ids.index(power_shown(self.config)))
        power_row.set_subtitle(t(f"power_{power_shown(self.config)}_note"))
        talk.add(power_row)
        manner = Adw.EntryRow(title=t("manner"), text=self.config.get("persona", ""), show_apply_button=True)
        talk.add(manner)
        page.add(voices)
        page.add(talk)

        def power_changed(*_):
            power = power_ids[power_row.get_selected()]
            power_row.set_subtitle(t(f"power_{power}_note"))
            if power != power_shown(self.config):
                self.config["mode"] = settings.POWERS[power]
                if power == "smart":
                    self.config["custom"] = dict(settings.CUSTOM)
                settings.save(self.config)
                self.restart_agent()

        def manner_changed(*_):
            self.config["persona"] = manner.get_text().strip()[:500]
            settings.save(self.config)
            self.restart_agent()

        def fill_voices(*_):
            engine = engine_ids[engine_row.get_selected()]
            engine_row.set_subtitle(t(ENGINES[engine][1]))
            options = voices_for(engine)
            voice_row.set_model(Gtk.StringList.new([label for _v, label in options]))
            ids = [v for v, _label in options]
            voice_row.set_selected(ids.index(self.config["voice"]) if self.config["voice"] in ids else 0)

        def changed(*_):
            engine = engine_ids[engine_row.get_selected()]
            options = voices_for(engine)
            self.config["engine"] = engine
            self.config["voice"] = options[min(voice_row.get_selected(), len(options) - 1)][0]
            listen.set_sensitive(self.real or bool(sample(engine, self.config["voice"])))
            settings.save(self.config)
            if self.real:
                self.speaker.warm(engine, self.config["voice"])

        def play(*_):
            if self.real:                    # said live, in the desktop language, with this voice
                self.try_voice()
                return
            path = sample(self.config["engine"], self.config["voice"])
            if path:
                self.stop_audio()
                self.player = subprocess.Popen(["pw-play", path])

        def keep_listening(*_):
            self.continuous = self.config["continuous"] = keep.get_active()
            settings.save(self.config)

        engine_row.set_selected(engine_ids.index(self.config["engine"]) if self.config["engine"] in ENGINES else 0)
        fill_voices()
        changed()
        engine_row.connect("notify::selected", lambda *_: (fill_voices(), changed()))
        voice_row.connect("notify::selected", changed)
        listen.connect("clicked", play)
        keep.connect("notify::active", keep_listening)
        power_row.connect("notify::selected", power_changed)
        manner.connect("apply", manner_changed)
        dialog = Adw.PreferencesDialog(title=t("settings").rstrip("…"), content_width=540)
        dialog.add(page)
        dialog.present(self)


def main(argv=None):
    p = argparse.ArgumentParser(prog="willow")
    p.add_argument("--demo", action="store_true", help="play the states with sample texts")
    p.add_argument("--prepare", action="store_true", help="set up the voice worker (Kinobu's voice block)")
    args = p.parse_args(argv)
    if args.prepare:
        return prepare()
    app = Adw.Application(application_id=APP_ID)

    def activate(app):
        provider = Gtk.CssProvider()
        provider.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        win = app.get_active_window()
        if win is None:
            win = VoiceWindow(app, args)
            win.present()
            win.set_focus(None)
            if args.demo:
                win.start_demo()
            else:
                win.start_engine()
        else:                                       # Super+Shift+Space again: back, and quiet
            win.present()
            win.interrupt()
    app.connect("activate", activate)
    return app.run([])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
