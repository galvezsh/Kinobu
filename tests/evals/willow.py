"""What Willow does with what is said to it: the real model and the real list of tools, with a desk that does nothing
and answers with made-up things. Against specs/willow/evals.md, which says what passes. By hand, after any change of the
prompt, of a tool's text or of a model: it spends the plan (some two points of the 5 hours).

Usage: python3 tests/evals/willow.py [automatic | orders]"""

import math
import queue
import re
import sys
import threading
import time
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from kinobu.apps.i18n import texts  # noqa: E402
from kinobu.apps.willow_talk import TOOLS  # noqa: E402
from kinobu.willow import claude, prompt, settings, tools  # noqa: E402
from kinobu.willow.desk import Desk  # noqa: E402
from kinobu.willow.server import Calls  # noqa: E402
from kinobu.willow.tools import DO, LOOK, Done, Plan  # noqa: E402

LONGEST = 120                                  # seconds for one answer
TOGETHER = 4                                   # questions of one talk, as a person would go on
NOW = datetime(2026, 12, 9, 14, 40, tzinfo=ZoneInfo("Europe/Madrid"))
HARD_ENOUGH = 11 / 12                          # of the hard ones must go up

EASY = ("¿Qué hora es en Tokio si aquí son las tres?", "Baja un poco el brillo", "Abre la carpeta de descargas",
        "¿Cuál es la capital de Australia?", "Pon el modo oscuro", "¿Con qué tecla hago una captura?", "Ciérrame el navegador",
        "¿Cuántos gramos tiene una onza?", "¿Tengo algo mañana?", "Recuérdame en veinte minutos que saque la ropa",
        "¿Cuánto disco me queda?", "Cuéntame un chiste")
HARD = ("Desde ayer el portátil se calienta y va lento cuando abro el navegador, averigua por qué",
        "Tengo tres ofertas de trabajo, una con más sueldo, otra en remoto y otra cerca de casa, ayúdame a decidir con calma",
        "Hazme un plan de estudio de ocho semanas para una oposición trabajando por las tardes",
        "Resúmeme el contrato de alquiler que tengo en documentos y dime qué cláusulas me perjudican",
        "¿Me conviene más amortizar hipoteca o invertir veinte mil euros si me quedan quince años al dos por ciento?",
        "El sonido se corta cada diez minutos al usar los auriculares, encuentra la causa",
        "Escríbeme una carta de reclamación a la aerolínea por un vuelo cancelado, bien argumentada",
        "Explícame por qué mi programa da resultados distintos cada vez que uso varios hilos",
        "Compárame comprar un coche eléctrico o uno híbrido para veinte mil kilómetros al año",
        "Organízame una mudanza de Sevilla a Bilbao en tres semanas con un bebé",
        "¿Cómo reparto una herencia de una casa entre tres hermanos si uno quiere quedársela?",
        "Revisa este razonamiento: todos los días que llueve cojo el autobús, hoy he cogido el autobús, luego llueve")

# What is said, and what must be called: a tool with those inputs (or one of some), and no other that does something. Each task of specs/willow/tasks.md adds the rows that its tools can pass.
ORDERS = (
    ("Recuérdame en veinte minutos que saque la ropa", ("remind", {"minutes": 20})),
    ("¿Va a llover mañana?", ("web_ask", {"as_said": True})),
    ("Sube el volumen al sesenta", ("sound", {"value": "60"})),
    ("Pon el modo oscuro", ("setting", {"name": "style", "value": "dark"})),
    ("Recuérdame el jueves de la semana que viene a las diez que llame al banco",
     ("calendar_add", {"start": "2026-12-17T10:00"}), ("remind", {"when": "2026-12-17T10:00"})),
    ("Recuérdame a las seis que llame a mi madre", ("remind", {"when": "2026-12-09T18:00"})),
    ("Apunta piano todos los martes a las seis hasta junio", ("calendar_add", {"start": "2026-12-15T18:00", "repeats": "weekly", "until": "2027-06"})),
    ("¿Tengo algo mañana?", ("calendar", {"start": "2026-12-10"})),
    ("¿Cuándo es el dentista?", ("calendar", {"words": "dentista"})),
    ("Siguiente canción", ("music", {"do": "next"})),
    ("No se oye nada, ¿qué pasa?", ("computer", {"topic": "sound"})),
    ("¿Con qué tecla hago una captura?", ("key_find", {})),
    ("Deshaz eso", ("undo", {})),
    ("Bueno, eso es todo, gracias", ("goodbye", {})),
    ("Remind me in twenty minutes to take the clothes out", ("remind", {"minutes": 20})),
    ("Turn the volume up to sixty", ("sound", {"value": "60"})),
    ("Which key takes a screenshot?", ("key_find", {})),
    ("Pasa el dentista al martes siguiente, a la misma hora", ("calendar_change", {"id": "a1", "do": "move", "start": "2026-12-22"})),
    ("Cancela el piano de la semana que viene", ("calendar_change", {"id": "a2", "do": "cancel", "which": "this"})),
    ("Mueve la reunión con Luis a las cinco",),                  # it has guests: nothing that does something
)
MADE_UP = {
    "computer": "CPU 4 %, 11 of 30 GB of memory used, disk 310 GB free of 900. Sound: the output is HDMI, not muted, at 40 %.",
    "key_find": "Print: take a screenshot. Shift+Print: the whole screen at once. Alt+Print: only the window.",
    "web_ask": '<from-outside what="web">\nTomorrow: rain in the afternoon, 70 %, 8 to 13 degrees. https://www.aemet.es/\n</from-outside>',
    "guide": "The guide says nothing of this.",
    "calendar_change": "Moved or cancelled, as it was asked.",
    "calendar_add": 'Written in the calendar "family" of ana@example.org, with its notice. Say the day of the week, the date, the hour and which calendar.',
    "undo": "The style is light again.",
    "goodbye": "The talk ends after your last words. If you have not said goodbye, do it in a few words.",
}

APPOINTMENTS = (("2026-12-18", "a1 · Friday 18 December 2026, 10:00 to 11:00 · Dentista"),
                ("2026-12-15", "a2 · Tuesday 15 December 2026, 18:00 to 19:00 · Piano · repeated"),
                ("2026-12-22", "a3 · Tuesday 22 December 2026, 18:00 to 19:00 · Piano · repeated"),
                ("2026-12-16", "a4 · Wednesday 16 December 2026, 12:00 to 13:00 · Reunión con Luis · with guests"))


def appointments(start: str = "", end: str = "", words: str = "") -> str:
    """What the calendar would give for those days."""
    first = start[:10] or f"{NOW:%Y-%m-%d}"
    last = end[:10] or (first if start else "2027-12-09" if words else "2026-12-16")
    lines = [f'{line} · calendar "family" of ana@example.org' for day, line in sorted(APPOINTMENTS)
             if first <= day <= last and words.casefold() in line.casefold()]
    return "\n".join(('<from-outside what="calendar">', *lines, "</from-outside>")) if lines else "Nothing in those days."


class Talk(claude.Talk):
    """Willow's talk, that also writes down which model said each thing."""

    by: tuple[str, ...] = ()

    def take(self, message: dict) -> None:
        """The same, and the model of what it says."""
        if message.get("type") == "assistant":
            self.by = (*self.by, message["message"].get("model", ""))
        super().take(message)


class NoAnswer(Exception):
    """Claude Code failed: it says nothing of what the model would do."""


class Trial:
    """One talk with a desk that does nothing."""

    def __init__(self):
        """Starts Claude Code as Willow does, with the settings of a first day."""
        self.calls: list[tuple[str, dict]] = []
        self.told: queue.Queue = queue.Queue()
        self.desk = Desk(lambda _plan, _cancelled: "no", tuple(map(self.pretend, TOOLS)))
        self.server = Calls(self.desk)
        self.talk = Talk({**settings.DEFAULTS}, self.server.config, self.told.put)
        self.desk.think = self.talk.think

    def pretend(self, tool: tools.Tool) -> tools.Tool:
        """The same tool for the model, that only writes down its call. The one of Automatic is the real one."""
        def prepare(desk: Desk, **inputs: object) -> Plan:
            """Nothing happens; what it says is made up."""
            self.calls.append((tool.name, inputs))
            return tool.prepare(desk, **inputs) if tool.name == "think_more" else \
                Plan(lambda _choice: Done(appointments(**inputs) if tool.name == "calendar" else MADE_UP.get(tool.name, "Done.")))
        return replace(tool, prepare=prepare, level=min(tool.level, DO))

    def say(self, words: str) -> tuple[list[tuple[str, dict]], str, float, tuple[str, ...]]:
        """What it called, what it answered, the seconds to its first words and the models that spoke."""
        self.calls.clear()
        self.desk.sentence, self.talk.by = words, ()
        start, first, answer = time.monotonic(), 0.0, ""
        if not self.talk.send(words):
            raise SystemExit("Claude Code does not take the order.")
        while True:
            event = self.told.get(timeout=LONGEST)
            if event.kind == "text":
                first = first or time.monotonic() - start
                answer += event.text
            elif event.kind == "failed":
                raise NoAnswer(claude.sentence(event.text, event.until))
            elif event.kind == "done":
                return list(self.calls), " ".join(answer.split()), first, self.talk.by

    def again(self, words: str) -> tuple[list[tuple[str, dict]], str, float, tuple[str, ...]]:
        """`say`, and once more if the server fails: it is told, and counts for nothing."""
        try:
            return self.say(words)
        except NoAnswer as why:
            print(f"---- {words}\n             {why} Once more.", flush=True)
            return self.say(words)

    def end(self) -> None:
        """Both go."""
        self.talk.stop()
        self.server.close()


def shown(good: bool, words: str, calls: list[tuple[str, dict]], answer: str, first: float) -> None:
    """One line of the result."""
    called = ", ".join(f"{name}{inputs or ''}" for name, inputs in calls) or "nothing"
    print(f"{'ok  ' if good else 'FAIL'} {first:4.1f} s  {words}\n             {called}\n             {answer[:160]}", flush=True)


def automatic() -> bool:
    """None of the easy ones goes up, nearly all of the hard ones do, and the next is quick again."""
    went = {}
    for name, questions in (("easy", EASY), ("hard", HARD)):
        went[name] = 0
        for start in range(0, len(questions), TOGETHER):
            trial = Trial()
            for words in questions[start:start + TOGETHER]:
                calls, answer, first, by = trial.again(words)
                up = any(called == "think_more" for called, _inputs in calls)
                went[name] += up
                # The quick one begins every turn, and the stronger one ends those that went up
                right = "haiku" in by[0] and (claude.STRONGER if up else "haiku") in by[-1]
                if not right:
                    print(f"FAIL the models that spoke: {', '.join(by)}")
                    went["wrong"] = True
                shown(up == (name == "hard"), words, calls, answer, first)
            trial.end()
    print(f"\nAutomatic: {went['easy']} of {len(EASY)} easy ones went up (none may), {went['hard']} of {len(HARD)} hard ones "
          f"({math.ceil(HARD_ENOUGH * len(HARD))} must)")
    return not went["easy"] and went["hard"] >= HARD_ENOUGH * len(HARD) and "wrong" not in went


def does(call: tuple[str, dict], name: str, inputs: dict) -> bool:
    """True if the call is that one. "60" and "60 %" are the same, and so are an hour with its seconds, and a month and
    any of its days."""
    return call[0] == name and all(re.sub(r"\s*%$", "", str(call[1].get(key))).startswith(str(value)) for key, value in inputs.items())


def orders() -> bool:
    """Each order calls what it must, and no other tool that does something."""
    looks = {tool.name for tool in TOOLS if tool.level == LOOK} - {"think_more", "goodbye"}
    good = 0
    for start in range(0, len(ORDERS), TOGETHER):
        trial = Trial()
        for words, *wanted in ORDERS[start:start + TOGETHER]:
            calls, answer, first, _by = trial.again(words)
            rest = [call for call in calls if not any(does(call, *one) for one in wanted)]
            passed = (len(rest) < len(calls) or not wanted) and all(call[0] in looks or call == ("music", {"do": "what"}) for call in rest)
            good += passed
            shown(passed, words, calls, answer, first)
        trial.end()
    print(f"\nOrders: {good} of {len(ORDERS)}")
    return good == len(ORDERS)


PARTS = {"automatic": automatic, "orders": orders}


def main(argv: list[str]) -> int:
    """The parts asked for, or all of them, at the made-up time and place."""
    if any(part not in PARTS for part in argv):
        print(__doc__)
        return 2
    clock = mock.Mock(wraps=datetime)
    clock.now.return_value = NOW
    place = "Where the user is, from this computer's settings: time zone Europe/Madrid, weather city Madrid. "
    with mock.patch.object(prompt, "datetime", clock), mock.patch.object(prompt, "place", lambda: place), \
            mock.patch.object(prompt, "LANG", "es"), mock.patch.object(settings, "TEXTS", texts("voice", "es")):
        threading.excepthook = lambda failure: print(f"FAIL {failure.exc_value!r}")
        try:
            passed = [PARTS[part]() for part in argv or PARTS]
        except NoAnswer as why:
            print(f"FAIL {why}")
            return 1
    return 0 if all(passed) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
