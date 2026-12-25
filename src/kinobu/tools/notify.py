"""kinobu-notify: turns the coding agents' hooks into GNOME notifications.

Usage: kinobu-notify <agent> <start|done|failed|waiting|permission|compacted>   (hook JSON on stdin)
  start       a task begins (remembered, so short tasks do not notify when they end)
  done        the agent finished: notifies when the task took KINOBU_NOTIFY_MIN_SECONDS or more
  failed      the turn ended on an error (API, usage limit): always notifies
  waiting     the agent waits for the user (idle, an MCP server asking for a value or a link,
              a background agent that needs an answer)
  permission  approval (Claude Code): Gate, Kinobu's window with Allow, Deny and "In terminal"
              (GNOME 50 shows no buttons in notifications). Closing it, "In terminal" or no answer
              in time leave the decision to the agent's own prompt in the terminal, and an answer given
              there closes Gate. A question or a plan of the agent's is not a permission: a notice says
              it, and it is answered in the terminal
  compacted   the conversation was just compacted: tells the agent (stdout) to read the project's
              CONTEXT.md again and bring it up to date
Willow (apps/willow.py) uses its sounds and its notices (`chime`, `notice`) for what ends while nobody is looking.
One notice per turn and session: a new one replaces the last, and "waiting" after a "finished" is
skipped. Privacy: only the agent's name, the project folder, the tool, the command and the agent's own
text are shown. Nothing is logged or sent anywhere, and fields such as user_email are never read.
"""

import contextlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from functools import cache
from pathlib import Path

from kinobu.apps.i18n import language, texts
from kinobu.paths import ROOT, files_dir, runtime

MIN_SECONDS = 20        # "finished" only for tasks that took at least this long
WAIT = 45               # seconds Gate waits before the terminal decides
TEXTS = "KINOBU_TEXTS"  # see `private`
APPROVALS = "dialog"    # dialog: Gate's Allow / Deny window | notify: a notification only
SOUNDS = files_dir() / "branding" / "sounds"
ECHO = Path.home() / ".config" / "kinobu" / "echo.json"       # Grove's Notices write it (apps/echo.py)
AGENTS = {"claude": "Claude Code"}
ERRORS = {"authentication_failed": "err_auth", "oauth_org_not_allowed": "err_org", "account_on_hold": "err_hold",
          "billing_error": "err_billing", "invalid_request": "err_request", "model_not_found": "err_model",
          "server_error": "err_server", "max_output_tokens": "err_long", "cloud_credential_error": "err_cloud"}
ASKS = ("AskUserQuestion", "ExitPlanMode")     # they come as permissions, and "allow" alone does not answer them
WAITING = {"elicitation_dialog": "form", "elicitation_url_dialog": "link", "agent_needs_input": "agent_input"}
COMPACTED = ("The conversation was just compacted and details were lost. If this project has a CONTEXT.md, read it "
             "again now and bring it up to date with what was done before the compaction.")
ALLOW = {"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": {"behavior": "allow"}}}
DENY = {"hookSpecificOutput": {"hookEventName": "PermissionRequest",
                               "decision": {"behavior": "deny", "message": "Denied by the user from the desktop"}}}


def env_int(name: str, default: int) -> int:
    """An integer setting from the environment (tests change them)."""
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


said = cache(texts)                            # each file is read once, for a window has nine of them


def t(key: str) -> str:
    """A text of the notices in the desktop language, English when missing."""
    return said("notify", language()).get(key, key)


def short(text: str, limit: int = 180) -> str:
    """Short text for a notification, in one line."""
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def plain(text: str) -> str:
    """What an agent says, without Markdown's signs: only those that are a pair around some words or begin a line, for in a name
    (`snake_case.py`, `*.py`, C#) or in an order they are what it says."""
    codes: list[str] = []

    def kept(code: re.Match) -> str:
        """What is between ` and ` stays as it is."""
        codes.append(code[1])
        return f"\0{len(codes) - 1}\0"
    text = re.sub(r"^[ \t]*```.*$", "", text.replace("\0", ""), flags=re.M)
    text = re.sub(r"`+([^`\n]+)`+", kept, text)
    text = re.sub(r"^[ \t]*(?:#{1,6}|>+|\*)[ \t]+", "", text, flags=re.M)
    text = re.sub(r"\[([^]\n]*)\]\([^)\n]*\)", r"\1", text)
    text = re.sub(r"\*\*(?=\S)([^\n]+?)(?<=\S)\*\*", r"\1", text)
    text = re.sub(r"(?<![\w*/.])\*(?=[^\s*])([^*\n]+?)(?<=[^\s*])\*(?![\w*/.])", r"\1", text)
    return re.sub(r"\0(\d+)\0", lambda code: codes[int(code[1])], text)


def asked(tool: str, given: object) -> str:
    """The whole of what a yes lets the agent do, as it will be done; "" when it cannot be told, and Gate offers no yes then. A tool that
    is not known here shows all that it is given: its own words for it ("description") may say another thing."""
    match tool, given:
        case "Bash", {"command": str(command), **rest}:
            parts, quiet_ones = [command], ("description", "timeout", "run_in_background")
        case "Read", {"file_path": str(path), **rest}:
            parts, quiet_ones = [path], ("offset", "limit", "pages")
        case "WebFetch", {"url": str(url), **rest}:
            parts, quiet_ones = [url], ()
        case "Write", {"file_path": str(path), "content": str(content), **rest}:
            parts, quiet_ones = [path, content], ()
        case "Edit", {"file_path": str(path), "old_string": str(old), "new_string": str(new), **rest}:
            parts, quiet_ones = [path, "\n".join([*(f"- {line}" for line in old.split("\n")), *(f"+ {line}" for line in new.split("\n"))])], ()
        case _, dict():
            return json.dumps(given, ensure_ascii=False, indent=2)
        case _:
            return ""
    if rest.pop("dangerouslyDisableSandbox", False):
        parts.insert(0, t("outside"))
    rest = {key: value for key, value in rest.items() if value and key not in quiet_ones}
    return "\n\n".join([*parts, *([json.dumps(rest, ensure_ascii=False, indent=2)] if rest else [])])


def field(data: dict, *paths: str) -> str:
    """The first non-empty field among dotted paths ("tool_input.command")."""
    for path in paths:
        value: object = data
        for part in path.split("."):
            value = value.get(part) if isinstance(value, dict) else None
        if value not in (None, "", [], {}):
            return value if isinstance(value, str) else json.dumps(value)
    return ""


def terminal_app() -> str:
    """The app the agent runs in, from the environment it passes to its hooks ("" when unknown)."""
    if os.environ.get("TERM_PROGRAM") == "vscode":     # an editor opened from a terminal has the terminal's mark too
        app = "cursor" if "cursor" in os.environ.get("VSCODE_GIT_ASKPASS_NODE", "") else "com.microsoft.VSCode"
    elif os.environ.get("TERMINAL_EMULATOR") == "JetBrains-JediTerm":      # which of them, it does not say
        return ""
    elif os.environ.get("PTYXIS_VERSION"):
        app = "org.gnome.Ptyxis"
    elif os.environ.get("GNOME_TERMINAL_SCREEN"):
        app = "org.gnome.Terminal"
    else:
        return ""
    folders = ("/usr/share/applications", "/var/lib/snapd/desktop/applications",
               os.path.expanduser("~/.local/share/applications"))
    return app if any(Path(f, f"{app}.desktop").is_file() for f in folders) else ""


def private(**texts: str) -> dict[str, str]:
    """The environment of one of Kinobu's windows, with the texts that only the person may read: every user of the
    computer can see the command line of a program, but not its environment."""
    return {**os.environ, TEXTS: json.dumps(texts)}


def given() -> dict[str, str]:
    """Those texts, in that window. What it opens does not get them."""
    return json.loads(os.environ.pop(TEXTS, "{}"))


def quiet(argv: list[str], **texts: str) -> None:
    """Start a program in the background, detached, its output dropped; `texts`, see `private`."""
    try:
        subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True, env=private(**texts) if texts else None)
    except OSError:
        pass


def setting(schema: str, key: str) -> str:
    """One of GNOME's settings as text ("" when it cannot be read)."""
    try:
        return subprocess.run(["gsettings", "get", schema, key], capture_output=True, text=True, check=False,
                              timeout=3).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def sounds_on() -> bool:
    """The switch of Notices, on unless the user turned it off."""
    try:
        chosen = json.loads(ECHO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return True
    return not (isinstance(chosen, dict) and chosen.get("agent_sounds") is False)


def chime(event: str) -> None:
    """The agents' own sound for what happened: finished, failed, answer or permission (tools/agent_sounds.py).
    Silent with Do Not Disturb, with GNOME's alert sounds off or with their switch off."""
    file = SOUNDS / f"agent-{event}.oga"
    if os.environ.get("KINOBU_NOTIFY_SOUND", "true") != "true" or not sounds_on():
        return
    if "false" in (setting("org.gnome.desktop.notifications", "show-banners"),
                   setting("org.gnome.desktop.sound", "event-sounds")):
        return
    if shutil.which("canberra-gtk-play"):       # at the volume of the system's sounds
        quiet(["canberra-gtk-play", f"--file={file}"])
    elif shutil.which("pw-play"):
        quiet(["pw-play", str(file)])


def marks() -> Path:
    """The folder of what is remembered while the session lasts."""
    return runtime("kinobu-notify")


def take_away(id_file: Path) -> int:
    """The last notice with this file goes. GNOME lets only the program that gave a notice close it or put another in
    its place, so that program is told to (apps/notice.py); once it has ended anybody can: its number, or 0."""
    try:
        number, pid = [int(one) for one in [*id_file.read_text().split(), "0"][:2]]
    except (OSError, ValueError):              # no notice
        return 0
    try:
        command = Path(f"/proc/{pid}/cmdline").read_bytes().decode(errors="replace").split("\0")
    except OSError:                            # its program ended
        return number
    if f"--id-file={id_file}" not in command:  # the number is another program's now
        return number
    with contextlib.suppress(OSError):
        os.kill(pid, signal.SIGTERM)
    return 0


def notice(name: str, urgency: str, summary: str, body: str, id_file: Path, brings: str, icon: str = "") -> None:
    """A notice that replaces the last one with the same `id_file`; a click brings that app ("": none)."""
    level = {"low": 0, "critical": 2}.get(urgency, 1)
    quiet([*app("notice"), f"--app-name={name}", f"--urgency={level}", f"--replace-id={take_away(id_file)}",
           f"--id-file={id_file}", f"--terminal={brings}", *([f"--icon={icon}"] if icon else [])], summary=summary, body=body)


def app(name: str) -> list[str]:
    """The command of one of Kinobu's windows (run.py of this version)."""
    return [sys.executable, "-I", "-X", "utf8", str(ROOT / "src" / "kinobu" / "run.py"), name]


def session_state(session: str) -> str:
    """What Claude Code says of one of its open sessions: "busy", "idle", "waiting"… ("" when it does not say)."""
    claude = shutil.which("claude") or str(Path.home() / ".local" / "bin" / "claude")
    try:
        out = subprocess.run([claude, "agents", "--json"], capture_output=True, text=True, check=False, timeout=5,
                             stdin=subprocess.DEVNULL).stdout
        sessions = json.loads(out)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return ""
    for one in sessions if isinstance(sessions, list) else []:
        if isinstance(one, dict) and one.get("sessionId") == session:
            return str(one.get("status") or "")
    return ""


def gate(argv: list[str], session: str, wait: int, **texts: str) -> str:
    """Gate's answer ("" for none). Claude Code tells a hook that the person said no in the terminal (SIGTERM),
    but not that they said yes: its session is looked at each second, and Gate goes when it no longer waits."""
    try:
        window = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=private(**texts))
    except OSError:
        return ""
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    end, waited = time.monotonic() + wait + 10, False
    try:
        while time.monotonic() < end:
            try:
                return window.communicate(timeout=1)[0].strip()
            except subprocess.TimeoutExpired:
                state = session_state(session) if session else ""
            if waited and state not in ("", "waiting"):
                return ""
            waited = waited or state == "waiting"
        return ""
    finally:
        if window.poll() is None:
            window.terminate()


class Notifier:
    """One hook call: the agent, its session mark and the hook's data."""

    def __init__(self, agent: str, data: dict) -> None:
        """Read what the notices show."""
        self.data = data
        self.name = AGENTS.get(agent, agent)
        folder = str(data.get("cwd") or "").rstrip("/")
        self.project = folder.rsplit("/", 1)[-1] if folder else ""
        self.title = self.project or self.name
        session = re.sub(r"[^A-Za-z0-9_-]", "", str(data.get("session_id") or "")) or "default"
        self.mark = marks() / f"{agent}-{session}"
        self.done_mark = self.mark.with_name(self.mark.name + ".done")

    def notify(self, urgency: str, summary: str, body: str) -> None:
        """A notice that replaces this session's last one; a click brings back the terminal."""
        notice(self.name, urgency, summary, body, self.mark.with_name(self.mark.name + ".id"), terminal_app())

    def start(self) -> None:
        """A new turn: remember when, and allow a new "finished"."""
        self.mark.write_text(str(int(time.time())))
        self.done_mark.unlink(missing_ok=True)

    def done(self) -> None:
        """Finished: only for long tasks, once per end."""
        try:
            started = int(self.mark.read_text().strip())
        except (OSError, ValueError):
            started = 0
        self.mark.unlink(missing_ok=True)
        now = time.time()
        if started and now - started < env_int("KINOBU_NOTIFY_MIN_SECONDS", MIN_SECONDS):
            return
        if self.done_mark.exists() and now - self.done_mark.stat().st_mtime < 5:
            return
        self.done_mark.touch()
        status = field(self.data, "status", "terminationReason")
        message = field(self.data, "last_assistant_message")
        if status in ("error", "aborted"):
            chime("failed")
            self.notify("normal", f"❌ {self.title}", f"{t('stopped')}: {status}")
            return
        tasks = self.data.get("background_tasks") or []
        running = sum(1 for task in tasks if isinstance(task, dict) and task.get("status") in ("running", "pending"))
        if running:
            message = f"{t('still_running').replace('%s', str(running))}. {message or t('finished')}"
        chime("finished")
        self.notify("normal", f"✅ {self.title}", short(plain(message) or t("finished")))

    def failed(self) -> None:
        """The turn ended on an API error or a usage limit, said plainly."""
        self.mark.unlink(missing_ok=True)
        self.done_mark.touch()
        kind = field(self.data, "error.type", "error")
        if kind.startswith("rate_limit"):
            text = t("limit")
        elif kind in ERRORS:
            text = t(ERRORS[kind])
        else:
            reason = field(self.data, "last_assistant_message", "error_details", "error.message", "message", "reason")
            text = t("failed") + (f": {short(plain(reason), 160)}" if reason else "")
        chime("failed")
        self.notify("normal", f"❌ {self.title}", text)

    def waiting(self) -> None:
        """The agent waits for the user (its own text is English: said in the desktop language)."""
        kind = field(self.data, "notification_type")
        if kind == "idle_prompt" and self.done_mark.exists():
            return
        if kind in WAITING:
            message = t(WAITING[kind])
        elif kind:
            message = t("idle")
        else:
            message = field(self.data, "message", "toolCall.args.Question", "toolCall.args.question", "description",
                            "command")
        self.done_mark.touch()
        chime("answer")
        self.notify("normal", f"💬 {self.title}", short(plain(message) or t("waiting")))

    def asks(self, tool: str) -> None:
        """A question or a plan of the agent's: what it says, and a click brings the terminal, where it is answered."""
        question = ""
        if tool == "AskUserQuestion":
            questions = self.data["tool_input"].get("questions") if isinstance(self.data.get("tool_input"), dict) else None
            first = questions[0] if isinstance(questions, list) and questions else None
            question = field(first, "question") if isinstance(first, dict) else ""
        self.done_mark.touch()
        chime("answer")
        self.notify("normal", f"💬 {self.title}", short(plain(question) or t("plan" if tool == "ExitPlanMode" else "idle")))

    def ask(self, tool: str, what: str) -> str:
        """Gate with the whole of it, in a file that only the person can read: a variable of the environment has a limit."""
        number, path = tempfile.mkstemp(dir=marks(), suffix=".ask")
        try:
            with open(number, "w", encoding="utf-8", errors="backslashreplace") as file:
                file.write(what or t("unsaid"))
            wait = env_int("KINOBU_NOTIFY_WAIT", WAIT)
            return gate([*app("gate"), f"--agent={self.name}", f"--timeout={wait}", f"--title={t('approval')}", f"--question={t('needs')}",
                         f"--allow={t('allow') if what else ''}", f"--deny={t('deny')}", f"--terminal={t('terminal')}", f"--countdown={t('countdown')}",
                         f"--more={t('more')}", f"--terminal-app={terminal_app()}", f"--detail-file={path}"],
                        field(self.data, "session_id"), wait, project=self.project, tool=tool)
        finally:
            Path(path).unlink(missing_ok=True)

    def permission(self) -> dict | None:
        """Gate's answer (allow or deny) or None: the terminal decides."""
        tool = field(self.data, "tool_name") or "Tool"
        if tool in ASKS:
            self.asks(tool)
            return None
        # In auto mode a classifier approves most requests within a second or two and cancels this hook:
        # wait a moment first, so Gate only opens for the ones that need the user
        if self.data.get("permission_mode") == "auto":
            time.sleep(env_int("KINOBU_NOTIFY_AUTO_WAIT", 4))
        chime("permission")
        approvals = os.environ.get("KINOBU_NOTIFY_APPROVALS", APPROVALS)
        if approvals == "dialog" and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
            answer = self.ask(tool, asked(tool, self.data.get("tool_input")))
            return ALLOW if answer == "allow" else DENY if answer == "deny" else None
        detail = field(self.data, "tool_input.command", "tool_input.file_path", "tool_input.url",
                       "tool_input.description")
        self.notify("critical", f"🔐 {self.project + ' · ' if self.project else ''}{t('needs')}", short(f"{tool}: {detail}" if detail else tool, 400))
        return None


def main(argv: list[str]) -> int:
    """Handle one hook; never fails the agent (exit 0)."""
    agent = argv[0] if argv else "agent"
    event = argv[1] if len(argv) > 1 else ""
    if event == "compacted":
        print(COMPACTED)
        return 0
    try:
        data = json.loads(sys.stdin.read() or "{}")
    except (ValueError, RecursionError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    try:
        notifier = Notifier(agent, data)
        if event == "permission":
            answer = notifier.permission()
            if answer:
                print(json.dumps(answer))
        elif event in ("start", "done", "failed", "waiting"):
            getattr(notifier, event)()
    except Exception as problem:              # an agent never stops for a notice
        print(f"kinobu-notify: {type(problem).__name__}: {problem}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
