"""All that is Claude Code's: the process that answers in a talk, with Willow's tools and no others, and the one
that answers a single question."""

import contextlib
import json
import os
import queue
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from gi.repository import Gio, GLib

from kinobu.willow import memory, process, prompt, settings
from kinobu.willow.server import folder, mine, packed, unpacked
from kinobu.willow.settings import agent_path, t

LONGEST_WAIT = 90                              # seconds for a question on its own
SILENCE = 20                                   # seconds without a word of Claude Code's, with no tool at work
CUT = 5                                        # seconds for it to end a turn that was cut
ANSWER = 5                                     # seconds for it to say that it has changed its model
COUNT = 1                                      # seconds for it to say what is left of the plan, the first time
LITTLE = 0.9                                   # of the 5 hours or of the week: from here Automatic goes up only if asked
STRONGER, DEEPEST = "sonnet", "opus"           # what Automatic goes up to: by itself, and when the person asks
SEARCH, FETCH = "WebSearch", "WebFetch"         # its tools for the web: all that the helper has
WINDOWS = {"five_hour": "hours", "seven_day": "week"}     # the parts of a plan, and what they are called here
KEYS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")
HELLO = {"type": "control_request", "request_id": "hello", "request": {"subtype": "initialize"}}

# Why it did not answer (each with its sentence, "fail_…"), by the word that Claude Code gives
REASONS = {"authentication_failed": "signed_out", "oauth_org_not_allowed": "account", "account_on_hold": "account",
           "billing_error": "credit", "rate_limit": "spent", "model_not_found": "model", "overloaded": "server",
           "server_error": "server"}
LOST = ("signed_out", "account", "tools")      # with these the process is of no more use: the next order starts another


# What the model is told when it passes a question on
UP = "You are the stronger model now. Think it over and answer the person yourself, short and spoken."
CHOSEN = "The person chose this model. Answer it yourself."
NOT_NOW = "Not now: little of the plan is left. Answer it yourself and say so."
NOT_UP = "It could not be passed on. Answer it yourself."


def program() -> str | None:
    """Claude Code, if it is the person's agent: others, later."""
    path = agent_path()
    return path if path and os.path.basename(path) == "claude" else None


def sessions() -> list[Path]:
    """The folders where Claude Code is open now, in a terminal or behind. If it does not say it, or says it in another
    way, none: what was asked is opened all the same."""
    path = program()
    try:
        out = subprocess.run([path, "agents", "--json"], capture_output=True, text=True, check=True, timeout=5, stdin=subprocess.DEVNULL).stdout \
            if path else "[]"
        # One with no process is not open: it is kept to be taken up again
        return [Path(one["cwd"]).resolve() for one in json.loads(out) if one.get("pid")]
    except (OSError, ValueError, subprocess.SubprocessError, TypeError, KeyError, AttributeError):
        return []


def again(path: str, first: str) -> list[str]:
    """Claude Code with its last talk of the folder where it is started, and what it is told."""
    return [path, "--continue", first] if first else [path, "--continue"]


def surroundings() -> dict[str, str]:
    """The environment of Willow's own processes. A key there would be charged without a word, plan or not: it stays
    only if the person said so, or if it is all that they have. And an "@" before a path, in the words that go, would
    put that file in front of the model with no tool at all."""
    without = keyless()
    with_key = has_key() and (settings.load()["pay"] == "key" or not signed_in(without))
    return {**(os.environ if with_key else without),
            "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "CLAUDE_CODE_DISABLE_ATTACHMENTS": "1"}


def keyless() -> dict[str, str]:
    """This environment with no key in it."""
    return {name: value for name, value in os.environ.items() if name not in KEYS}


def has_key() -> bool:
    """Whether there is one around. Then it has to be asked who pays, and it may take seconds."""
    return len(keyless()) < len(os.environ)


def login(env: dict[str, str]) -> dict:
    """What Claude Code says of its account with this environment; nothing if it does not say."""
    path = program()
    try:
        return unpacked(subprocess.run([path, "auth", "status", "--json"], env=env, stdin=subprocess.DEVNULL, timeout=10,
                                       capture_output=True, check=False).stdout) if path else {}
    except (OSError, subprocess.TimeoutExpired):
        return {}


def signed_in(env: dict[str, str]) -> bool:
    """True if Claude Code has an account with this environment. In doubt, yes: a key is never charged by mistake."""
    return login(env).get("loggedIn") is not False


def has_both() -> bool:
    """True with a plan and a key at once: only then there is something to choose. It waits for Claude Code."""
    return has_key() and bool(login(keyless()).get("subscriptionType"))


# --- Who pays (D21) -------------------------------------------------------------------------------------
def paid_by(account: dict) -> str:
    """"plan", or "key" when what is used is charged. `account`: what Claude Code says of it in its answer to HELLO."""
    return "plan" if account.get("subscriptionType") else "key"


@dataclass(frozen=True)
class Model:
    """One of those that Claude Code has."""

    id: str
    name: str
    efforts: tuple[str, ...] = ()              # none: it thinks as it thinks
    old: bool = False                          # it keeps it apart, under the others


def models_of(answer: dict) -> list[Model]:
    """The models in the answer to HELLO, but "default", which is one of the others."""
    said = (answer.get("response") or {}).get("models")
    return [Model(one["value"], str(one.get("displayName") or one["value"]),
                  tuple(effort for effort in settings.EFFORTS if effort in (one.get("supportedEffortLevels") or ())), bool(one.get("overflow")))
            for one in (said if isinstance(said, list) else ())
            if isinstance(one, dict) and isinstance(one.get("value"), str) and one["value"] not in ("", "default")]


def account_of(answer: dict) -> dict:
    """The account in the answer to HELLO."""
    return (answer.get("response") or {}).get("account") or {}


class Spent:
    """The money that went, only with a key: that of the talk, here, and that of each month, in a file."""

    def __init__(self):
        """A talk that begins."""
        self.lock, self.talk = threading.Lock(), 0.0

    def begin(self) -> None:
        """Another talk: from nothing."""
        self.talk = 0.0

    def add(self, dollars: float) -> None:
        """What an answer cost."""
        if dollars <= 0:
            return
        with self.lock:
            self.talk += dollars
            months, month = self.months(), f"{datetime.now():%Y-%m}"
            months[month] = round(months.get(month, 0) + dollars, 6)
            path = self.path()
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.parent.chmod(0o700)       # the logs of Kinobu are there too
                new = path.with_suffix(".new")
                new.write_text(json.dumps(months))
                new.replace(path)
            except OSError:                    # a count that cannot be written never stops an answer
                pass

    def month(self) -> float:
        """That of this month."""
        return self.months().get(f"{datetime.now():%Y-%m}", 0.0)

    def months(self) -> dict[str, float]:
        """All that the file has."""
        try:
            kept = unpacked(self.path().read_bytes())
        except OSError:
            return {}
        return {month: dollars for month, dollars in kept.items() if isinstance(dollars, int | float)}

    @staticmethod
    def path() -> Path:
        """Where it is kept."""
        return Path(GLib.get_user_state_dir()) / "kinobu" / "willow-spent.json"


spent = Spent()


class Account:
    """Who pays for one process of Claude Code, what is gone of their plan and the models that they have: as it says itself."""

    def __init__(self):
        """It has not said anything yet."""
        self.who: dict = {}
        self.models: list[Model] = []
        self.limits: dict[str, tuple[float, int]] = {}   # "five_hour", "seven_day": what went (0 to 1), and until when
        self.until = 0                         # when the plan starts again, if there is nothing left of it
        self.counted = threading.Event()       # it has said its limits, or a turn has ended without them
        self.cost = 0.0                        # dollars of this process, as it counts them

    def met(self, answer: dict) -> None:
        """Its answer to HELLO."""
        self.who, self.models = account_of(answer), models_of(answer)

    def payer(self) -> str:
        """"plan" or "key"; "" while it has not said who it is, or with nobody signed in."""
        somebody = self.who.get("apiKeySource") or self.who.get("tokenSource") != "none"
        return paid_by(self.who) if self.who and somebody else ""

    def limit(self, said: dict) -> None:
        """What it says of the plan."""
        self.until = int(said.get("resetsAt") or 0) if said.get("status") == "rejected" else 0
        self.limits = {**self.limits, **{                # another one: it is read from other threads
            name: (window.get("utilization") or 0.0, int(window.get("resetsAt") or 0)) for name, window in (said.get("unifiedWindows") or {}).items()}}
        self.counted.set()

    def gone(self) -> float:
        """How much of the plan is spent, 0 to 1: the fuller of the 5 hours and the week. With a key, nothing. It is waited for a moment:
        in a first order, it comes at the same time as the question."""
        if paid_by(self.who) == "plan":
            self.counted.wait(COUNT)
        return max((part for part, until in self.limits.values() if until > time.time()), default=0.0)

    def charge(self, total: float) -> None:
        """The money, if it is paid so. It says what the whole process cost, not the turn."""
        if self.who and paid_by(self.who) == "key":
            spent.add(total - self.cost)
        self.cost = total


def prompt_file(text: str) -> Any:
    """The instructions go in a file that only the person can read: they have their city and what they want of Willow,
    and every user of the computer can see a command line. It goes when it is closed."""
    file = tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=folder(), prefix=mine(), suffix=".txt")
    file.write(text)
    file.flush()
    return file


def ask_once(system: str, text: str, tools: tuple[str, ...], model: str,
             may: Callable[[str, dict], bool], saw: Callable[[object], None], stop: threading.Event | None = None) -> str | None:
    """One question to a process of its own, that has those tools and no others. `may(tool, inputs)` decides on
    each call before it is done; `saw(result)` gets what it gave. None when there is no answer. `stop`: nobody waits
    for it any more, and it must not go on spending."""
    path = program()
    if not path:
        return None
    args = [path, "-p", "--model", model, "--effort", "low", "--input-format", "stream-json",
            "--output-format", "stream-json", "--verbose", "--permission-prompt-tool", "stdio",
            "--tools", ",".join(tools), "--strict-mcp-config",
            "--disable-slash-commands", "--setting-sources", "", "--no-session-persistence"]
    try:
        with prompt_file(system) as file, process.start(
                [*args, "--system-prompt-file", file.name], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, text=True, bufsize=1, cwd=folder(), env=surroundings()) as proc:
            over, end = threading.Event(), time.monotonic() + LONGEST_WAIT

            def watch() -> None:
                """On a thread of its own."""
                while not over.wait(0.1) and time.monotonic() < end and not (stop and stop.is_set()):
                    pass
                proc.kill()
            threading.Thread(target=watch, daemon=True).start()
            try:
                return answered(proc, text, tools, may, saw)
            finally:
                over.set()
                proc.kill()
    except OSError:
        return None


def links(result: object) -> list[str]:
    """The addresses that its search found: its own list, never what is written in a text."""
    groups = (result.get("results") or ()) if isinstance(result, dict) else ()
    lists = [group.get("content") for group in groups if isinstance(group, dict)]
    return [link["url"] for some in lists if isinstance(some, list) for link in some
            if isinstance(link, dict) and isinstance(link.get("url"), str)]


def answered(proc: subprocess.Popen, text: str, tools: tuple[str, ...], may: Callable[[str, dict], bool],
             saw: Callable[[object], None]) -> str | None:
    """Sends the question and follows its messages to the answer."""
    def send(message: dict) -> None:
        """A line for it."""
        proc.stdin.write(json.dumps(message) + "\n")
        proc.stdin.flush()
    account: dict = {}
    send(HELLO)
    send({"type": "user", "message": {"role": "user", "content": text}})
    for line in proc.stdout:
        event = unpacked(line.encode())
        kind, asked = event.get("type"), event.get("request") or {}
        if kind == "control_request" and asked.get("subtype") == "can_use_tool":
            name, inputs = asked.get("tool_name"), asked.get("input") or {}
            yes = name in tools and may(name, inputs)
            send({"type": "control_response", "response": {
                "subtype": "success", "request_id": event.get("request_id"),
                "response": {"behavior": "allow", "updatedInput": inputs} if yes else
                            {"behavior": "deny", "message": "Not allowed: only what a search found, or what you were given."}}})
        elif kind == "control_response":
            account = account_of(event.get("response") or {})
        elif kind == "user":
            saw(event.get("tool_use_result"))
        elif kind == "result":
            if account and paid_by(account) == "key":
                spent.add(event.get("total_cost_usd") or 0)
            return None if event.get("is_error") else (event.get("result") or "").strip() or None
    return None


def offline() -> bool:
    """True if this computer itself says that there is no internet."""
    return Gio.NetworkMonitor.get_default().get_connectivity() != Gio.NetworkConnectivity.FULL


def starts(text: str, until: int) -> str:
    """One of the texts that say when the plan starts again, "…_today" or "…_day"."""
    now, then = GLib.DateTime.new_now_local(), GLib.DateTime.new_from_unix_local(until)
    return t(f"{text}_today" if now.get_ymd() == then.get_ymd() else f"{text}_day").format(day=then.format("%A"), hour=then.format("%H:%M"))


def sentence(reason: str, until: int = 0) -> str:
    """What the person is told when there is no answer, and what they can do. `until`: when the plan starts again."""
    return starts("fail_spent", until) if reason == "spent" and until else t(f"fail_{reason}")


@dataclass(frozen=True)
class Event:
    """What happens in a turn: "text" (a piece of the answer), "tool" (its name; it begins), and at the end "done",
    or "failed" (its reason, and until when)."""

    kind: str
    text: str = ""
    until: int = 0


class Talk:
    """One headless Claude Code for a whole talk, with the mode of the settings and Willow's tools and no others.
    Each order that `send` takes ends with one "done" or one "failed", unless `interrupt` or `stop` come before:
    then nothing more is told of it."""

    def __init__(self, config: dict, servers: Path, on_event: Callable[[Event], None]):
        """Starts it. `servers`: the file that says how to start the tools (`server.Calls.config`). `on_event` is
        called from another thread, and must not wait."""
        self.on_event, self.servers = on_event, servers
        self.proc: subprocess.Popen | None = None
        self.pending: list[dict] | None = []   # what it has to be told as soon as it is there; None from then on
        self.lock, self.over = threading.RLock(), threading.Event()
        self.open = False                      # an order waits for its end
        self.wrote = False                     # the block that it writes now has text
        self.cut = 0.0                         # since when the rest of a turn is not told, until its end comes
        self.working: set[str] = set()         # the tools that have not answered yet
        self.heard = 0.0                       # when it last gave a sign of life
        self.why = ""                          # what it said of its last failure
        self.config, self.up = config, ""      # the mode, and the model that Automatic went up to, until the turn ends
        self.asked: dict[str, queue.Queue] = {}   # the changes whose answer somebody waits for
        self.account = Account()
        self.tell(HELLO)
        if program() and has_key():            # nobody waits here to know who pays
            threading.Thread(target=self.begin, daemon=True).start()
        else:
            self.begin()

    def begin(self) -> None:
        """Its process, if somebody still wants it, and all that it has to be told."""
        path, env = program(), surroundings()
        with self.lock:
            if path and not self.over.is_set():
                self.start(path, env)
            pending, self.pending = self.pending, None
            if not self.proc:
                self.fail("failed")            # an order that was waiting
                self.over.set()
                return
            self.heard = time.monotonic()
            for message in pending:
                self.tell(message)
        for work in (self.read, self.watch):
            threading.Thread(target=work, daemon=True).start()

    def start(self, path: str, env: dict[str, str]) -> None:
        """With the mode of now. `proc` stays as it was if it cannot be."""
        model, effort = settings.model(self.config)
        args = [path, "-p", "--model", model, "--effort", effort, "--input-format", "stream-json",
                "--output-format", "stream-json", "--include-partial-messages", "--verbose",
                "--tools", "", "--mcp-config", str(self.servers),
                "--strict-mcp-config", "--allowedTools", "mcp__willow", "--disable-slash-commands",
                "--setting-sources", "", "--no-session-persistence"]
        with contextlib.suppress(OSError):
            self.prompt = prompt_file(prompt.talk(self.config, memory.lines()))
            self.proc = process.start([*args, "--system-prompt-file", self.prompt.name], stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=folder(), env=env)

    def ready(self) -> bool:
        """True while the process is there, or on its way."""
        return not self.over.is_set() and (self.pending is not None or self.proc is not None and self.proc.poll() is None)

    def send(self, text: str) -> bool:
        """What the person said. False when nobody takes it."""
        with self.lock:
            self.heard, self.why = time.monotonic(), ""
            self.open = self.ready() and self.tell({"type": "user", "message": {"role": "user", "content": text}})
            return self.open

    def mode(self, config: dict) -> None:
        """Another mode, with the talk as it is: the model from the next order on, and the effort too."""
        with self.lock:
            self.config = config
            if self.ready():
                if not self.up:                # thinking hard: it comes back to this one when it ends
                    self.change(subtype="set_model", model=settings.model(config)[0])
                self.change(subtype="apply_flag_settings", settings={"effortLevel": settings.model(config)[1]})

    def think(self, deep: bool = False) -> str:
        """A stronger model takes this turn, and what to tell the one that asks for it. `deep`: the person asked for
        it. It waits until the change is made, so it is not for the thread that reads."""
        gone = self.account.gone()             # apart from the lock: it may wait for the thread that reads
        with self.lock:
            if self.config["mode"] != "automatic":
                return CHOSEN
            if gone >= LITTLE and not deep:
                return NOT_NOW
            model = DEEPEST if deep else STRONGER
            if self.up not in (model, DEEPEST):
                if not self.open or not self.ready():
                    return NOT_UP
                self.up = model                # even if it does not answer: to be brought back
                answer = self.change(subtype="set_model", model=model)
            else:
                answer = None
        try:
            if answer and not answer.get(timeout=ANSWER):
                with self.lock:
                    self.up = ""
                return NOT_UP
        except queue.Empty:
            return NOT_UP
        return UP + (f" Say too that {max(0, round(100 - gone * 100))} % of the plan is left." if gone >= LITTLE else "")

    def back(self) -> None:
        """The turn ended: the quick one again."""
        if self.up:
            self.up = ""
            self.change(subtype="set_model", model=settings.model(self.config)[0])

    def change(self, **request: object) -> queue.Queue:
        """Asks it for a change. What comes out of the queue is True if it was made."""
        number, answer = f"change-{time.monotonic_ns()}", queue.Queue()
        self.asked[number] = answer
        self.tell({"type": "control_request", "request_id": number, "request": request})
        return answer

    def interrupt(self) -> None:
        """Ends the turn and keeps the talk. A tool that has not begun is not done."""
        with self.lock:
            if self.open:
                self.open = False
                self.drop()

    def stop(self) -> None:
        """Ends the process, and the talk with it."""
        with self.lock:
            self.open = False
            self.over.set()
            if self.proc and self.proc.poll() is None:
                process.end(self.proc)
                self.prompt.close()

    def tell(self, message: dict) -> bool:
        """A line for it, at once or as soon as it is there; False if it is gone."""
        if self.pending is not None:
            self.pending.append(message)
            return True
        try:
            self.proc.stdin.write(packed(message))
            self.proc.stdin.flush()
            return True
        except (OSError, ValueError):
            return False

    def drop(self) -> None:
        """Asks it to end the turn. Until it says that it has, what comes is of that turn."""
        if self.pending is not None:           # it has not even been told
            self.pending = [one for one in self.pending if one["type"] != "user"]
            return
        self.cut = time.monotonic()
        self.working.clear()
        self.tell({"type": "control_request", "request_id": f"cut-{self.cut}", "request": {"subtype": "interrupt"}})
        self.back()                            # the next order may be on its way before that turn ends

    def fail(self, reason: str) -> None:
        """The order ends without its answer, and it is said why."""
        if self.open:
            self.open = False
            self.on_event(Event("failed", reason, self.account.until if reason == "spent" else 0))
        if reason in LOST:
            self.stop()

    def read(self) -> None:
        """Its messages, one per line, until it ends."""
        with self.proc.stdout as coming:
            for line in coming:
                with self.lock:
                    self.prompt.close()        # it has read its instructions, and they go: Willow may end at any moment
                    self.take(unpacked(line))
        with self.lock:
            self.prompt.close()
        process.bury(self.proc)
        with self.lock:
            self.fail(self.why or "failed")
            self.over.set()
            try:
                self.proc.stdin.close()
            except OSError:                    # something was left to write
                pass

    def watch(self) -> None:
        """Nobody waits for it in silence: a turn that does not move is cut and told."""
        while not self.over.wait(SILENCE / 20):
            with self.lock:
                now = time.monotonic()
                if self.cut:
                    if now - self.cut > CUT:
                        self.proc.kill()       # not even that: `read` sees its end
                elif self.open and not self.working and now - self.heard > SILENCE:
                    self.give_up("network" if self.why in ("", "network") and offline() else self.why or "silent")

    def give_up(self, reason: str) -> None:
        """Enough waiting: it is told, and the talk is kept for the next order."""
        self.fail(reason)
        self.drop()

    def take(self, message: dict) -> None:
        """One message of its own (specs/facts.md, "Willow 0.6" and "When Claude Code cannot answer")."""
        kind, what = message.get("type"), message.get("subtype")
        if kind == "control_response":
            self.answered(message.get("response") or {})
            return
        if kind == "result":                   # of a turn that was cut too
            self.account.charge(message.get("total_cost_usd") or 0)
        if self.cut:
            if kind == "result":               # a new order may already be waiting behind it
                self.cut, self.heard = 0.0, time.monotonic()
        elif what == "api_retry":              # it goes on trying for minutes: not a sign of life
            lost = message.get("error_status") is None
            self.why = "network" if lost else REASONS.get(message.get("error"), "server")
            if lost and self.open and offline():
                self.give_up("network")
        else:
            self.heard = time.monotonic()
            if what == "init":
                servers = {one.get("name"): one.get("status") for one in message.get("mcp_servers") or ()}
                if servers.get("willow") != "connected":
                    self.fail("tools")         # it would go on without them, as if nothing
            elif kind == "rate_limit_event":
                self.account.limit(message.get("rate_limit_info") or {})
            elif kind == "stream_event":
                self.why = ""
                self.piece(message.get("event") or {})
            elif kind in ("assistant", "user"):
                self.whole(message)
            elif kind == "result":
                self.end(message)

    def answered(self, response: dict) -> None:
        """What it says to something that was asked of it."""
        number = response.get("request_id")
        if number == HELLO["request_id"]:
            self.account.met(response)
        elif waiting := self.asked.pop(number, None):
            waiting.put(response.get("subtype") == "success")

    def piece(self, event: dict) -> None:
        """The answer, as it is written."""
        if not self.open:
            return
        delta = event.get("delta") or {}
        if event.get("type") == "content_block_delta" and delta.get("type") == "text_delta":
            self.wrote = True
            self.on_event(Event("text", delta.get("text", "")))
        elif event.get("type") == "content_block_stop" and self.wrote:
            self.wrote = False
            self.on_event(Event("text", "\n"))  # text before a tool ends a sentence

    def whole(self, message: dict) -> None:
        """A whole message: the tools that it asks for, what they gave, or its own failure."""
        if message.get("error"):
            self.why = REASONS.get(message["error"], "failed")
        content = (message.get("message") or {}).get("content")
        for block in content if isinstance(content, list) else ():
            if block.get("type") == "tool_use":
                self.working.add(block["id"])
                if self.open:
                    self.on_event(Event("tool", block["name"].removeprefix("mcp__willow__")))
            elif block.get("type") == "tool_result":
                self.working.discard(block["tool_use_id"])

    def end(self, message: dict) -> None:
        """The turn is over."""
        self.working.clear()
        self.account.counted.set()
        self.back()
        if message.get("is_error"):
            self.fail(self.why or "failed")
        elif self.open:
            self.open = False
            self.on_event(Event("done"))
