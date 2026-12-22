"""The text of the screen (Super+Shift+T; specs/from-omarchy, AC1 to AC5 and AC19), marked in the test VM as a person would, with
Kinobu installed in it and its GNOME in --unsafe-mode (lock.sh prepare). In its session: python3 ~/kinobu/tests/vm/screen_text.py PART:
1 | 1.25 | leaving | missing: the texts at that scale, the ways out, and what is said with Tesseract or its model taken out before."""

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from shortcuts import clear, js, keys, notices, soon

SENTENCES = {
    "es": "El pingüino comió piñones en el jardín, ¿verdad? ¡Qué ilusión!",
    "en": "The quick brown fox jumps over the lazy dog on Thursday.",
    "de": "Größere Übungen fördern die schöne Ausdauer der Läufer.",
    "fr": "Où êtes-vous allés, là-bas, après la fête de Noël ?",
    "it": "Perché la città è più bella così, però c'è troppo caldo.",
    "pt": "A manhã não começou bem: três irmãos à procura de pão.",
}
BEFORE = "lo que estaba copiado antes"
QR = "WIFI:T:WPA;S:Casa de prueba;P:una-clave-inventada;;"
MARKER = "Main.extensionManager.lookup('shell@kinobu.os').stateObj?._parts?.find(p => p.constructor.name === 'Marker')"
WINDOW = """import json, sys, gi
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk
app = Gtk.Application(application_id="os.kinobu.trial")
def start(_app):
    window = Gtk.ApplicationWindow(application=app)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_top=50, margin_start=60, halign=Gtk.Align.START)
    rows = {name: Gtk.Label(label=text, xalign=0) for name, text in json.loads(sys.argv[1]).items()}
    rows["qr"] = Gtk.Picture.new_for_filename(sys.argv[2]); rows["qr"].set_can_shrink(False)
    rows["empty"] = Gtk.Box(width_request=300, height_request=40)
    for row in rows.values(): row.set_halign(Gtk.Align.START); box.append(row)
    window.set_child(box); window.fullscreen(); window.present()
    def say():
        places = {}
        for name, row in rows.items():
            _, r = row.compute_bounds(window)
            places[name] = [r.get_x(), r.get_y(), r.get_x() + r.get_width(), r.get_y() + r.get_height()]
        print(json.dumps(places), flush=True)
    GLib.timeout_add(1500, say)
app.connect("activate", start); app.run()"""
failed = 0


def check(what: str, well: object, more: object = "") -> None:
    """A line of the trial."""
    global failed
    failed += not well
    print(f"{'ok  ' if well else 'FAIL'} {what}" + (f"  {more}" if more != "" else ""), flush=True)


def is_open() -> bool:
    """The screen is still, waiting for an area."""
    return js(f"Boolean({MARKER}?._all?.mapped)") == "true"


def mark() -> float:
    """The key, and how long it takes to be open, in ms."""
    began = time.monotonic()
    keys("Super_L", "Shift_L", "t")
    if not soon(is_open, 5):
        raise SystemExit("FAIL it does not open: is the key there, and the extension on?")
    return (time.monotonic() - began) * 1000


def copied(text: str | None = None) -> str:
    """What is copied; with a text, that is copied first."""
    board, kind = "imports.gi.St.Clipboard.get_default()", "imports.gi.St.ClipboardType.CLIPBOARD"
    if text is not None:
        js(f"{board}.set_text({kind}, {json.dumps(text)}); 1")
        return text
    js(f"globalThis.said = null; {board}.get_text({kind}, (_b, t) => globalThis.said = [...(t ?? '')].map(c => c.codePointAt(0)).join(' ')); 1")
    soon(lambda: js("globalThis.said === null") == "false", 3)
    return "".join(chr(int(n)) for n in js("globalThis.said").split())


def drag(area: list[float], finger: bool = False) -> None:
    """From one corner to the other, with the mouse or a finger, as a hand does: in ten steps."""
    kind = "TOUCHSCREEN" if finger else "POINTER"
    down, move, up = (("hand.notify_touch_down(0, 0, a, b)", "hand.notify_touch_motion(0, 0, x, y)", "hand.notify_touch_up(0, 0)") if finger else
                      ("hand.notify_absolute_motion(0, a, b); hand.notify_button(0, C.BUTTON_PRIMARY, 1)", "hand.notify_absolute_motion(0, x, y)",
                       "hand.notify_button(0, C.BUTTON_PRIMARY, 0)"))
    js(f"""const C = imports.gi.Clutter, G = imports.gi.GLib, [a, b, c, d] = {json.dumps(area)};
        const hand = globalThis['hand{kind}'] ??= global.stage.context.get_backend().get_default_seat().create_virtual_device(C.InputDeviceType.{kind}_DEVICE);
        let i = 0; {down}; G.timeout_add(0, 20, () => {{ i++; const x = a + (c - a) * i / 10, y = b + (d - b) * i / 10; {move};
        if (i < 10) return true; {up}; return false; }}); 1""")
    time.sleep(0.35)


def told() -> tuple[str, str]:
    """The last notice of the marking: its title and what it says. It is taken away."""
    find = f"{MARKER}?._source?.notifications[0]"
    soon(lambda: js(f"Boolean({find})") == "true", 10)
    said = [js(f"[...({find}?.{part} ?? '')].map(c => c.codePointAt(0)).join(' ')") for part in ("title", "body")]
    js(f"{MARKER}?._source?.destroy(); 1")
    return tuple("".join(chr(int(n)) for n in one.split()) for one in said)  # type: ignore[return-value]


def around(place: list[float]) -> list[float]:
    """An area a little larger than what it marks."""
    return [place[0] - 12, place[1] - 8, place[2] + 12, place[3] + 8]


def files() -> set[str]:
    """Every file of the home folder and of /tmp."""
    return {str(Path(folder) / name) for top in (Path.home(), Path("/tmp")) for folder, _, names in os.walk(top) for name in names}


def wrong(got: str, want: str) -> int:
    """How many letters are wrong (Levenshtein)."""
    row = list(range(len(want) + 1))
    for i, a in enumerate(got, 1):
        now = [i]
        for j, b in enumerate(want, 1):
            now.append(min(row[j] + 1, now[-1] + 1, row[j - 1] + (a != b)))
        row = now
    return row[-1]


def open_window() -> tuple[subprocess.Popen, dict[str, list[float]]]:
    """The window with the sentences, and where each one is."""
    window = subprocess.Popen([sys.executable, "-c", WINDOW, json.dumps(SENTENCES), str(Path(__file__).with_name("qr.png"))],
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    places = json.loads(window.stdout.readline())
    time.sleep(1)
    return window, places


def reading(scale: str) -> None:
    """Each sentence, with the mouse and the finger; the QR code; an area without text."""
    window, places = open_window()
    try:
        times, letters = [], 0
        for name, text in SENTENCES.items():
            copied(BEFORE)
            times.append(mark())
            drag(around(places[name]), finger=name in ("en", "pt"))
            title, body = told()
            got = copied()
            letters += wrong(got, text)
            check(f"{scale}: {name}", got == text and title == "Texto copiado" and body == text, "" if got == text else repr((got, title, body)))
        check(f"{scale}: letters wrong, of {sum(map(len, SENTENCES.values()))}", letters <= 3, letters)
        check(f"{scale}: open in less than 300 ms", max(times) < 300, [round(t) for t in times])
        mark()
        drag([places["es"][0] - 12, places["es"][1] - 8, places["es"][2] + 12, places["pt"][3] + 8])
        told()
        check(f"{scale}: all of them, line by line", copied().splitlines() == list(SENTENCES.values()), "")
        copied(BEFORE)
        mark()
        drag(around(places["qr"]))
        said = told()
        check(f"{scale}: the QR code, which is not shown", copied() == QR and said == ("Código QR copiado", "Pégalo con Ctrl+V"), said)
        copied(BEFORE)
        mark()
        drag(around(places["empty"]))
        said = told()
        check(f"{scale}: no text, and what was copied stays", copied() == BEFORE and said[0] == "No he encontrado texto ahí", said)
    finally:
        window.terminate()


def leaving() -> None:
    """Esc, the other button, an area that is too small, the key twice, a lock."""
    for area in ([20, 60, 700, 300], [300, 100, 900, 500]):
        mark()
        drag(area)
        soon(lambda: js(f"{MARKER}._busy") == "false", 8)
    check("a notice takes the place of the one before", js("Main.messageTray.getSources().filter(s => s.title === 'Kinobu').length") == "1")
    js(f"{MARKER}._source.destroy(); 1")
    copied(BEFORE)
    mark()
    keys("Escape")
    check("Esc closes it", soon(lambda: not is_open(), 1))
    mark()
    js("""const C = imports.gi.Clutter; const hand = globalThis.handPOINTER; hand.notify_button(0, C.BUTTON_SECONDARY, 1);
        hand.notify_button(0, C.BUTTON_SECONDARY, 0); 1""")
    check("so does the right button", soon(lambda: not is_open(), 1))
    mark()
    drag([400, 400, 405, 480])
    check("too small: it goes on waiting, with its line", is_open() and js(f"{MARKER}._hint.visible") == "true")
    subprocess.run(["/usr/local/bin/kinobu-launch", "text"], check=False)
    check("asked for twice: one", js(f"Main.uiGroup.get_children().filter(a => a === {MARKER}._all).length") == "1" and is_open())
    now = copied()
    check("nothing was said nor copied", now == BEFORE and not notices(), (now, notices()))
    js("Main.screenShield.lock(true); 1")                     # from here on Clipboard Indicator may bring back one of before
    time.sleep(1.5)
    state = [js(what) for what in ("Main.sessionMode.isLocked", "Main.modalCount", f"Boolean({MARKER})")]
    check("a lock closes it", state[0] == "true" and state[2] == "false", state)
    js("Main.screenShield.deactivate(true); 1")
    soon(lambda: js("Main.sessionMode.isLocked") == "false", 6)
    time.sleep(1.5)
    check("after the lock nothing is left, and the key opens it again", js("Main.modalCount") == "0" and not is_open() and mark())
    keys("Escape")
    subprocess.run(["gnome-extensions", "disable", "shell@kinobu.os"], check=False)
    time.sleep(1)
    keys("Super_L", "Shift_L", "t")
    check("without the extension it says what to do", soon(lambda: "log out and in again" in notices(), 6))
    subprocess.run(["gnome-extensions", "enable", "shell@kinobu.os"], check=False)


def scale_to(scale: str) -> None:
    """The size of things on the screen."""
    subprocess.run(["gdctl", "set", "--logical-monitor", "--primary", "--scale", scale, "--monitor", "Virtual-1"], check=False,
                   capture_output=True)
    time.sleep(2)


def missing() -> None:
    """Without its pieces, what to do is said."""
    copied(BEFORE)
    mark()
    drag([100, 100, 500, 300])
    said = told()
    check("a piece is missing", said == ("Falta una pieza", "Ejecuta kinobu update en una terminal") and copied() == BEFORE, said)


def main(part: str) -> int:
    """One part of the trial, and what it must not leave behind."""
    clear()
    began, before = time.strftime("%H:%M:%S"), files()
    if part in ("1", "1.25"):
        scale_to(part)
        try:
            reading(part)
        finally:
            scale_to("1")
    else:
        {"leaving": leaving, "missing": missing}[part]()
    new = {f for f in files() - before if not re.search(r"/(\.cache/(clipboard-indicator@tudmotu\.com|fontconfig|mesa_shader_cache|gstreamer|gtk)|__pycache__|\.local/share/(nautilus|gvfs-metadata))", f)}
    check("no new file", not new, sorted(new) or "")
    log = subprocess.run(["journalctl", "-b", "--no-pager", "-o", "cat", f"--since={began}", "_COMM=gnome-shell"], capture_output=True, text=True,
                         check=False).stdout.splitlines()
    bad = [line for at, line in enumerate(log) if re.search(r"Kinobu: |JS ERROR|CRITICAL|shell@kinobu|not in the stage", line)
           and "ubuntu-dock@" not in log[min(at + 1, len(log) - 1)]]            # the dock's own labels, when the scale changes
    check("no error of GNOME's", not bad, bad or "")
    check("nothing of it in the log", not any(text[:20] in line for line in log for text in (*SENTENCES.values(), QR)))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
