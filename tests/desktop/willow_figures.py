"""How quick and how light Willow is (specs/willow-inside/spec.md, AC8): the real app, with everything that it starts made up (the
microphone, Handy, Claude Code, the voice, the speakers), so that what is measured is Willow's own and comes out alike each time.
Run it by `bash tests/desktop/shots.sh tests/desktop/scenes/willow-figures.sh OUT_DIR`: the figures are in OUT_DIR/figures.txt.
KINOBU_LEAKS=100 opens and closes it that many times, and says what is left."""

import json
import os
import re
import signal
import statistics
import subprocess
import sys
import time
from pathlib import Path

from gi.repository import Gio, GLib

REPO = Path(__file__).resolve().parents[2]
APP, TICKS = "os.kinobu.Voice", os.sysconf("SC_CLK_TCK")
SHELL = ("org.gnome.Shell", "/org/gnome/Shell", "org.gnome.Shell")

# --- What is made up. Each one is a program of its own, in $FAKES, before the others in PATH ---
SPEECH = """#!/usr/bin/python3 -I
import os, sys, time
at, folder = time.monotonic(), os.environ["FAKES"]
quiet, loud = b"\\x10\\x00\\xf0\\xff" * 240, b"\\x00\\x10\\x00\\xf0" * 240
left = 0
while True:
    if not left and os.path.exists(folder + "/speak"):
        os.remove(folder + "/speak")
        left = 50
    try:
        sys.stdout.buffer.write(loud if left else quiet)
        sys.stdout.buffer.flush()
    except OSError:
        break
    if left == 1:
        open(folder + "/spoke", "a").write(f"{time.monotonic()}\\n")
    left = max(0, left - 1)
    at += 0.03
    time.sleep(max(0, at - time.monotonic()))
"""
CLAUDE = """#!/usr/bin/python3 -I
import json, sys
def say(**what): print(json.dumps(what), flush=True)
if "-p" not in sys.argv:
    print("[]")
    raise SystemExit
for line in sys.stdin:
    asked = json.loads(line)
    if asked["type"] == "control_request":
        say(type="control_response", response={"subtype": "success", "request_id": asked["request_id"], "response": {
            "account": {"subscriptionType": "pro", "tokenSource": "oauth"}, "models": []}})
    elif asked["type"] == "user":
        say(type="system", subtype="init", mcp_servers=[{"name": "willow", "status": "connected"}])
        for piece in ("Son las ", "diez y ", "media de la mañana. ", "Que tengas un buen día."):
            say(type="stream_event", event={"type": "content_block_delta", "delta": {"type": "text_delta", "text": piece}})
        say(type="result", subtype="success", is_error=False, result="", total_cost_usd=0)
"""
VOICE = """#!/usr/bin/python3 -I
import json, sys, wave
for line in sys.stdin:
    asked = json.loads(line)
    if "out" in asked:
        with wave.open(asked["out"], "wb") as file:
            file.setnchannels(1); file.setsampwidth(2); file.setframerate(24000)
            file.writeframes(b"\\x00\\x10\\x00\\xf0" * 24000)
    print(json.dumps({key: asked[key] for key in ("out", "warm") if key in asked}), flush=True)
"""
FAKES = {
    "pw-record": SPEECH, "claude": CLAUDE, "uv": VOICE,
    "handy": "#!/bin/sh\necho '{\"text\": \"¿Qué hora es?\"}'\n",
    "pw-play": "#!/bin/sh\nread -r now _ </proc/uptime\npython3 -Ic 'import time; print(time.monotonic())' >>\"$FAKES/sounded\"\nexec sleep 0.3\n",
    "pw-dump": "#!/bin/sh\necho '\"type\": \"PipeWire:Interface:Node\"'\nexec sleep 3600\n",
    "wpctl": "#!/bin/sh\necho x >>\"$FAKES/asked\"\n[ \"$1\" = inspect ] && echo 'media.class = \"Audio/Source\"' || echo 'Volume: 0.50'\n",
}


def made_up(folder: Path) -> None:
    """Writes them."""
    for name, text in FAKES.items():
        (folder / name).write_text(text)
        (folder / name).chmod(0o755)


# --- What is looked at ---
bus = Gio.bus_get_sync(Gio.BusType.SESSION)


def js(code: str) -> str:
    """Runs it in GNOME Shell, and what it gives."""
    done, text = bus.call_sync(*SHELL, "Eval", GLib.Variant("(s)", (code,)), None, 0, 20000).unpack()
    if not done:
        raise RuntimeError(text)
    return text


def key() -> float:
    """Willow's key, with Willow there already: when it was pressed."""
    at = time.monotonic()
    bus.call_sync(APP, f"/{APP.replace('.', '/')}", "org.freedesktop.Application", "Activate", GLib.Variant("(a{sv})", ({},)), None, 0, 20000)
    return at


def close() -> None:
    """Closes the capsule, as Alt+F4."""
    js("global.get_window_actors().map(a => a.meta_window).filter(w => w.get_title() === 'Willow').forEach(w => w.delete(global.get_current_time())); 1")
    until(lambda: js("global.get_window_actors().filter(a => a.meta_window.get_title() === 'Willow').length") == "0")


def until(true, seconds: float = 20.0) -> None:
    """Waits for it."""
    end = time.monotonic() + seconds
    while not true():
        if time.monotonic() > end:
            raise TimeoutError("it did not come")
        time.sleep(0.01)


def seen() -> list[float]:
    """When each capsule was drawn for the first time."""
    return [at / 1e6 for at in json.loads(json.loads(js("JSON.stringify(globalThis.capsules)")))]


def marks(name: str) -> list[float]:
    """The moments that a made-up program wrote down."""
    try:
        return [float(line) for line in (Path(os.environ["FAKES"]) / name).read_text().split()]
    except FileNotFoundError:
        return []


def used(pid: int) -> tuple[float, float]:
    """Seconds of processor of a program, and of those that it started and are over."""
    parts = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    return (int(parts[11]) + int(parts[12])) / TICKS, (int(parts[13]) + int(parts[14])) / TICKS


def memory(pid: int) -> float:
    """MB that are its own, with its part of the shared ones."""
    return int(re.search(r"^Pss:\s+(\d+)", Path(f"/proc/{pid}/smaps_rollup").read_text(), re.M)[1]) / 1024


def left(pid: int) -> str:
    """What it has open."""
    children = Path(f"/proc/{pid}/task/{pid}/children")
    tasks = list(Path(f"/proc/{pid}/task").iterdir())
    started = [one for task in tasks for one in (task / "children").read_text().split()] if children.exists() else []
    return f"{len(tasks)} threads, {len(list(Path(f'/proc/{pid}/fd').iterdir()))} files, {len(started)} programs, {memory(pid):.0f} MB"


def spends(pid: int, seconds: float) -> str:
    """The part of one processor that it takes, and what it starts; and in cycles, for a processor with little to do goes slower and the
    part looks larger. All of it on one core, for they are not alike."""
    core = min(os.sched_getaffinity(0))
    for task in Path(f"/proc/{pid}/task").iterdir():
        os.sched_setaffinity(int(task.name), {core})
    speeds, pace = [], Path(f"/sys/devices/system/cpu/cpu{core}/cpufreq/scaling_cur_freq")
    before, at = used(pid), time.monotonic()
    while time.monotonic() - at < seconds:
        speeds.append(int(pace.read_text()) / 1000 if pace.exists() else 0)
        time.sleep(0.02)
    own, others = ((b - a) / (time.monotonic() - at) for a, b in zip(before, used(pid), strict=True))
    return f"{own * statistics.mean(speeds):.0f} million cycles in a second ({100 * own:.1f} %); what it starts, {100 * others:.1f} %"


def ask(turn: int) -> float:
    """Says a sentence, and hears the whole answer: the milliseconds between the two."""
    (Path(os.environ["FAKES"]) / "speak").touch()
    until(lambda: len(marks("spoke")) > turn)
    until(lambda: len(marks("sounded")) >= 2 * turn + 2)       # it answers with two
    time.sleep(1.2)
    return 1000 * (marks("sounded")[2 * turn] - marks("spoke")[turn])


def start() -> tuple[subprocess.Popen, float]:
    """Willow from nothing: its program, and the milliseconds until its capsule is drawn."""
    shown, at = len(seen()), time.monotonic()
    app = subprocess.Popen((sys.executable, "-I", "-X", "utf8", str(REPO / "src/kinobu/run.py"), "willow"))
    until(lambda: len(seen()) > shown)
    return app, 1000 * (seen()[-1] - at)


def stop(app: subprocess.Popen) -> None:
    """The session tells it to end."""
    app.send_signal(signal.SIGTERM)
    app.wait(20)


def main() -> None:
    """All of it, about a minute and a half."""
    folder = Path(os.environ["FAKES"])
    js("globalThis.capsules = []; global.display.connect('window-created', (_d, w) => { const a = w.get_compositor_private(); "
       "a.connect('first-frame', () => w.get_title() === 'Willow' && capsules.push(imports.gi.GLib.get_monotonic_time())); }); 1")
    say = lambda name, text: print(f"{name:34} {text}", flush=True)  # noqa: E731
    shell = int(js("new imports.gi.Gio.Credentials().get_unix_pid()"))
    app, _took = start()                       # once, so that the graphics driver has its shaders made: it keeps them on the disk
    time.sleep(1)
    ask(0)
    stop(app)
    colds = []
    for _ in range(5):
        app, took = start()
        colds.append(took)
        time.sleep(1)
        stop(app)
    say("key → capsule, cold", f"{statistics.median(colds):.0f} ms   {[round(one) for one in colds]}")
    app, _took = start()
    warms = []
    for _ in range(10):
        time.sleep(0.7)
        close()
        shown, at = len(seen()), key()
        until(lambda shown=shown: len(seen()) > shown)
        warms.append(1000 * (seen()[-1] - at))
    say("key → capsule, warm", f"{statistics.median(warms):.0f} ms   {[round(one) for one in warms]}")
    time.sleep(3)
    say("at rest", left(app.pid))
    asked = folder / "asked"
    asked.unlink(missing_ok=True)
    before = used(shell)[0]
    say("processor, listening", spends(app.pid, 10))
    say("GNOME meanwhile", f"{10 * (used(shell)[0] - before):.1f} %")
    say("wpctl, in a second", f"{len(asked.read_text().split()) / 10 if asked.exists() else 0:.1f} times")
    waits = [ask(turn) for turn in range(1, 11)]
    say("end of the sentence → voice", f"{statistics.median(waits):.0f} ms   {[round(one) for one in waits]}")
    say("after ten questions", left(app.pid))
    for _ in range(int(os.environ.get("KINOBU_LEAKS", "0"))):
        close()
        shown = len(seen())
        key()
        until(lambda shown=shown: len(seen()) > shown)
    close()
    time.sleep(3)
    say("closed", left(app.pid))
    say("processor, closed", spends(app.pid, 10))
    stop(app)


if __name__ == "__main__":
    made_up(Path(sys.argv[2])) if sys.argv[1:2] == ["fakes"] else main()
