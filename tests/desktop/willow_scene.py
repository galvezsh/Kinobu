"""Willow's capsule as in its pictures (drafts/willow-ui of the author), to look at it: with no microphone, no voice and
no Claude Code. Usage: python3 tests/desktop/willow_scene.py SCENE   (see SCENES; Esc closes it)"""

import math
import sys
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parents[2] / "src"))

import gi

gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, GObject, Gtk  # noqa: E402

from kinobu.apps import willow_cards, willow_menu, willow_settings  # noqa: E402
from kinobu.apps.willow_capsule import Capsule  # noqa: E402
from kinobu.willow.calendars import Calendar  # noqa: E402
from kinobu.willow.claude import Model  # noqa: E402
from kinobu.willow.settings import DEFAULTS, EFFORTS, t  # noqa: E402
from kinobu.willow.talk import with_esc  # noqa: E402

PHOTOS = (("2026-10", "IMG_2041.jpg, IMG_2042.jpg, IMG_2050.jpg…", "19 fotos"), ("2026-11", "IMG_2107.jpg, captura-mapa.png…", "22 fotos"),
          ("2026-12", "IMG_2188.jpg, IMG_2190.jpg…", "7 fotos"))
TEXT = "Hola, Ana:\n\nMañana no puedo ir.\tLo siento.\n\nConcepto\tImporte\tFecha\nLuz\t61,40 €\t1 de octubre\n" + "\n" * 12 + "Un abrazo,\nLuis"
LONG = " ".join(["Ubuntu 26.04 trae GNOME 50, y con él las ventanas se mueven mejor entre pantallas."] * 9) + " https://ubuntu.com/desktop"
ASKED = ("Tengo que preparar una reunión con el equipo el jueves por la mañana, y antes de eso quiero repasar los gastos del mes, hablar con Marta de "
         "lo del presupuesto y dejar enviada la propuesta al cliente de Sevilla. ¿Cómo me organizo el miércoles para que me dé tiempo a todo?")
MORE = " Y por la tarde tengo que recoger a los niños a las cinco, que el coche está en el taller y me han cambiado la cita del médico."
# name → the moment, what was heard, what it says, its card
SCENES = {
    "event": ("listening", "Apúntame una revisión con Marta el jueves a las diez", "Apuntado para este jueves a las diez.",
              lambda: willow_cards.result("Revisión con Marta", "Jueves, de 10:00 a 10:30 · te aviso 15 minutos antes", print, ("dic", "17"))),
    "repeated": ("listening", "Apúntame la rehabilitación cada semana hasta junio, los jueves a las diez, en el centro de salud", "Apuntado.",
                 lambda: willow_cards.result("Rehabilitación", "Jueves, de 10:00 a 11:00 · te aviso a su hora\n"
                                             "Cada semana (hasta el 29 de junio de 2027) · Centro de Salud Sur · ana@example.org", print, ("dic", "17"))),
    "question": ("asking", "Ordena las fotos de Descargas por fecha", "Son 48 fotos en tres carpetas, por mes. ¿Las muevo?",
                 lambda: willow_cards.Question("Mover 48 fotos dentro de Descargas", PHOTOS, "Sí, muévelas", print)),
    "list": ("asking", "Tira las fotos movidas", "Son 14. ¿Las tiro?",
             lambda: willow_cards.Question("Tirar 14 fotos a la papelera", tuple(f"IMG_{n}.jpg" for n in range(14)), "Sí", print)),
    "page": ("asking", "Busca esa empresa de la factura", "¿Busco esto en internet?",
             lambda: willow_cards.Question("Buscar en internet", ("qué opinan los clientes de Suministros Eléctricos del Sur de la subida de la "
                                           "tarifa nocturna de octubre", "https://ejemplo.com/" + "0123456789abcdef" * 8), "Sí", print, False, False)),
    "text": ("asking", "Escríbelo aquí", "¿Lo escribo en Editor de texto?",
             lambda: willow_cards.Question("Escribir en Editor de texto", (TEXT,), "Sí", print)),
    "undone": ("listening", "Baja el brillo a la mitad", "Hecho, al cincuenta por ciento.",
               lambda: willow_cards.result("Brillo: 50 %", t("undone"), None)),
    "muted": ("muted", "Baja el brillo a la mitad", "Hecho, al cincuenta por ciento.", None),
    "first": ("listening", "", "", None),
    "saying": ("listening", "Mañana tengo que llevar el coche al taller antes de las nueve, y luego pasar por el banco a firmar los "
               "papeles de la casa, así que recuérdame que salga con tiempo, que lleve el carné y la "
               "escritura, y que llame antes a mi hermana por si quiere venir", "", None),
    "thinking": ("thinking", "¿Qué tiempo hará mañana en la sierra si salgo temprano?", "", None),
    "long": ("thinking", ASKED, "", None),
    "longest": ("thinking", ASKED + MORE * 4, "", None),
    "longest-saying": ("listening", ASKED + MORE * 4, "", None),
    "speaking": ("speaking", "¿Qué trae Ubuntu de nuevo?", LONG, None),
    "menu": ("listening", "Apúntame una revisión con Marta el jueves a las diez", "Apuntado para este jueves a las diez.", None),
    "examples": ("listening", "", "", None),
    "settings": ("paused", "", "", None),
    "settings-plan": ("paused", "", "", None),     # its end, with a plan
    "settings-key": ("paused", "", "", None),      # its end, with a key
    "settings-both": ("paused", "", "", None),     # Custom, with a plan and a key
    "settings-ways": ("paused", "", "", None),     # the list of the first row
    "paused": ("paused", "Gracias", "De nada.", None),
    "writing": ("writing", "¿Qué trae Ubuntu de nuevo?", "", None),
    "looking": ("looking", "¿Qué trae Ubuntu de nuevo?", "", None),
    "doing": ("doing", "Baja el brillo a la mitad", "", None),
    "erased": ("listening", "", "", None),
    "card-saying": ("asking", "Ordena las fotos de Descargas por fecha", "Son 48 fotos en tres carpetas, por mes. ¿Las muevo?",
                    lambda: willow_cards.Question("Mover 48 fotos dentro de Descargas", PHOTOS, "Sí, muévelas", print)),
    "fault": ("asking", "Ordena las fotos de Descargas por fecha", "Son 48 fotos en tres carpetas, por mes. ¿Las muevo?",
              lambda: willow_cards.Question("Mover 48 fotos dentro de Descargas", PHOTOS, "Sí, muévelas", print)),
    "typing": ("paused", "", "", None),
}


MODELS = [Model("opus", "Opus 5.5", EFFORTS), Model("sonnet", "Sonnet 5.5", EFFORTS), Model("haiku", "Haiku 5.5", EFFORTS),
          Model("claude-opus-5", "Opus 5", EFFORTS, True)]
CALENDARS = [Calendar("a", "ana@ejemplo.com", "ana@ejemplo.com", False), Calendar("b", "Familia", "ana@ejemplo.com", False),
             Calendar("system-calendar", "Personal", "", True)]


class Account:
    """What Claude Code says of who pays."""

    models = MODELS

    def __init__(self, who):
        """Who pays."""
        self.who = who

    def payer(self):
        """The plan or a key."""
        return self.who


class Pretend(GObject.Object):
    """A talk that stays in one moment."""

    __gsignals__ = {name: (GObject.SignalFlags.RUN_FIRST, None, kinds) for name, kinds in (
        ("heard", (str,)), ("said", (str,)), ("state", (str,)), ("card", (object,)), ("did", (object, str)))}

    def __init__(self, app, state, fresh):
        """In this moment."""
        super().__init__()
        self.app, self.state, self.fresh, self.mic_muted, self.frame = app, state, fresh, state == "muted", 0
        self.config = dict(DEFAULTS)
        self.words = app.saying
        self.ears, self.mind = SimpleNamespace(words=app.saying, deaf=""), SimpleNamespace(agent=None)

    def change(self, **chosen):
        """Only here: nothing is kept."""
        self.config.update(chosen)

    def left(self):
        """Of the plan."""
        now = time.time()
        return {"five_hour": (.34, now + 2 * 3600), "seven_day": (.21, now + 4 * 86400)} if self.mind.agent.account.who == "plan" else {}

    def told(self):
        """As the real one, with nothing of its own but the longest fault that a card can have under it."""
        if self.app.scene == "fault":
            return t(self.state), with_esc(t("fail_handy"))
        return t(self.state), t("sub_talking" if self.words else "sub_erased" if self.app.scene == "erased" else "sub_first" if self.fresh
                                else f"sub_{self.state}")

    def can_erase(self):
        """While something is being said."""
        return bool(self.words)

    def level(self):
        """The wave of the pictures."""
        self.frame += 1
        i = self.frame / 3
        return abs(math.sin(i * .9) * math.sin(i * .23 + .6)) if self.state in ("listening", "asking", "speaking") else 0

    def happens(self, event):
        """Any of them closes it but the key."""
        if event != "key":
            self.app.quit()

    def typing(self):
        """It can always be typed."""
        return True

    def touched(self):
        """Nothing to count."""

    def order(self, text):
        """What was typed is shown."""
        self.emit("heard", text)
        return True

    def hold(self, name, on):
        """Nothing closes it by itself."""

    def speak_aloud(self, on):
        """Only here: nothing is kept."""
        self.config["aloud"] = on

    def mute(self, off):
        """Only here: the system's microphone is not touched."""
        self.mic_muted, self.state = off, "muted" if off else "listening"
        self.emit("state", self.state)


def show(app, name):
    """The capsule in that scene."""
    state, heard, said, card = SCENES[name]
    app.saying, app.scene = name.endswith("saying"), name
    talk = Pretend(app, state, not heard)
    capsule = Capsule(app, talk, lambda _show: None)
    talk.emit("heard", heard)
    talk.emit("said", said)
    capsule.words.show_card(card() if card else None)
    talk.emit("state", state)
    if name == "examples" or name.startswith("settings"):
        app.hold()                             # they are in the capsule's place
    else:
        capsule.present()
    if name == "typing":
        GLib.timeout_add(500, lambda: capsule.on_letter(None, "¿Qué trae Ubuntu de nuevo?") and False)
    if name == "menu":
        GLib.timeout_add(700, lambda: capsule.bar.menu.popup() and False)
    if name == "examples":
        willow_menu.show_examples(talk)
    if name.startswith("settings"):
        settings(talk, name)


def settings(talk, name):
    """Its page, with what the person would have."""
    talk.mind.agent = SimpleNamespace(account=Account("key" if name == "settings-key" else "plan"))
    if name == "settings-both":
        talk.config.update(mode="custom", custom={"model": "sonnet", "effort": "high"})
    willow_settings.claude.has_both = lambda: name == "settings-both"
    willow_settings.claude.spent.month = lambda: 3.2
    willow_settings.agenda.places = lambda: CALENDARS
    dialog = willow_settings.show(talk)

    def find(kind, widget=dialog):
        """The first of these in the page."""
        child = None if isinstance(widget, kind) else widget.get_first_child()
        while child:
            if found := find(kind, child):
                return found
            child = child.get_next_sibling()
        return widget if isinstance(widget, kind) else None

    def then():
        """Once it is on the screen."""
        if name == "settings-ways":
            find(Adw.ComboRow).activate()
        elif name in ("settings-plan", "settings-key"):
            place = find(Gtk.ScrolledWindow).get_vadjustment()
            place.set_value(place.get_upper())
    GLib.timeout_add(900, lambda: then() and False)


if __name__ == "__main__":
    scene = sys.argv[1] if sys.argv[1:] else "event"
    program = Adw.Application(application_id="os.kinobu.Voice", flags=Gio.ApplicationFlags.NON_UNIQUE)   # its place, by the extension
    program.connect("activate", show, scene)
    program.run([])
