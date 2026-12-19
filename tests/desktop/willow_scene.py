"""Willow's capsule as in its pictures (drafts/willow-ui of the author), to look at it: with no microphone, no voice and
no Claude Code. Usage: python3 tests/desktop/willow_scene.py SCENE   (see SCENES; Esc closes it)"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "src"))

import gi

gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, GObject  # noqa: E402

from kinobu.apps import willow_cards, willow_menu  # noqa: E402
from kinobu.apps.willow_capsule import Capsule  # noqa: E402
from kinobu.willow.settings import DEFAULTS, t  # noqa: E402

PHOTOS = ("2026-10\tIMG_2041.jpg, IMG_2042.jpg, IMG_2050.jpg…\t19 fotos", "2026-11\tIMG_2107.jpg, captura-mapa.png…\t22 fotos",
          "2026-12\tIMG_2188.jpg, IMG_2190.jpg…\t7 fotos")
LONG = " ".join(["Ubuntu 26.04 trae GNOME 50, y con él las ventanas se mueven mejor entre pantallas."] * 9) + " https://ubuntu.com/desktop"
# name → the moment, what was heard, what it says, its card
SCENES = {
    "event": ("listening", "Apúntame una revisión con Marta el jueves a las diez", "Apuntado para este jueves a las diez.",
              lambda: willow_cards.result("Revisión con Marta", "Jueves, de 10:00 a 10:30 · te aviso 15 minutos antes", print, ("dic", "17"))),
    "question": ("asking", "Ordena las fotos de Descargas por fecha", "Son 48 fotos en tres carpetas, por mes. ¿Las muevo?",
                 lambda: willow_cards.Question("Mover 48 fotos dentro de Descargas", PHOTOS, "Sí, muévelas", print)),
    "list": ("asking", "Tira las fotos movidas", "Son 14. ¿Las tiro?",
             lambda: willow_cards.Question("Tirar 14 fotos a la papelera", tuple(f"IMG_{n}.jpg" for n in range(14)), "Sí", print)),
    "page": ("asking", "Busca esa empresa de la factura", "¿Busco esto en internet?",
             lambda: willow_cards.Question("Buscar en internet", ("qué opinan los clientes de Suministros Eléctricos del Sur de la subida de la "
                                           "tarifa nocturna de octubre", "https://ejemplo.com/" + "0123456789abcdef" * 8), "Sí", print, False, False)),
    "undone": ("listening", "Baja el brillo a la mitad", "Hecho, al cincuenta por ciento.",
               lambda: willow_cards.result("Brillo: 50 %", t("undone"), None)),
    "muted": ("muted", "Baja el brillo a la mitad", "Hecho, al cincuenta por ciento.", None),
    "first": ("listening", "", "", None),
    "saying": ("listening", "Mañana tengo que llevar el coche al taller antes de las nueve, y luego pasar por el banco a firmar los "
               "papeles de la casa, así que recuérdame que salga con tiempo, que lleve el carné y la "
               "escritura, y que llame antes a mi hermana por si quiere venir", "", None),
    "thinking": ("thinking", "¿Qué tiempo hará mañana en la sierra si salgo temprano?", "", None),
    "speaking": ("speaking", "¿Qué trae Ubuntu de nuevo?", LONG, None),
    "menu": ("listening", "Apúntame una revisión con Marta el jueves a las diez", "Apuntado para este jueves a las diez.", None),
    "examples": ("listening", "", "", None),
    "paused": ("paused", "Gracias", "De nada.", None),
}


class Pretend(GObject.Object):
    """A talk that stays in one moment."""

    __gsignals__ = {name: (GObject.SignalFlags.RUN_FIRST, None, kinds) for name, kinds in (
        ("heard", (str,)), ("said", (str,)), ("state", (str,)), ("card", (object,)), ("did", (object, str)))}

    def __init__(self, app, state, fresh):
        """In this moment."""
        super().__init__()
        self.app, self.state, self.fresh, self.mic_muted, self.frame = app, state, fresh, state == "muted", 0
        self.config = dict(DEFAULTS)
        self.deaf, self.words = "", state == "listening" and app.saying

    def told(self):
        """As the real one, with nothing of its own."""
        return t(self.state), t("sub_talking" if self.words else "sub_first" if self.fresh else f"sub_{self.state}")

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

    def hold(self, on):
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
    app.saying = name == "saying"
    talk = Pretend(app, state, not heard)
    capsule = Capsule(app, talk, lambda: None)
    talk.emit("heard", heard)
    talk.emit("said", said)
    capsule.show_card(card() if card else None)
    talk.emit("state", state)
    capsule.present()
    if name == "menu":
        GLib.timeout_add(700, lambda: capsule.menu.popup() and False)
    if name == "examples":
        willow_menu.show_examples(talk)


if __name__ == "__main__":
    scene = sys.argv[1] if sys.argv[1:] else "event"
    program = Adw.Application(application_id="os.kinobu.Voice", flags=Gio.ApplicationFlags.NON_UNIQUE)   # its place, by the extension
    program.connect("activate", show, scene)
    program.run([])
