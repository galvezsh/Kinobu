"""All that is Claude Code's: the process that answers in a talk, and the checks in the background."""

import json
import os
import subprocess
import threading
from collections.abc import Callable

from gi.repository import GLib

from kinobu.willow import prompt, settings
from kinobu.willow.prompt import SKILL_DIR
from kinobu.willow.settings import agent_path

# Read-only commands the assistant may run on its own to answer about this computer. Anything
# else is refused automatically and becomes a hand-over to the full agent.
READ_ONLY = ["lspci", "lsusb", "lscpu", "lsblk", "lsmod", "modinfo", "free", "df", "du -sh", "uptime",
             "uname", "hostnamectl status", "lsb_release", "nvidia-smi", "sensors", "upower -d",
             "upower -i", "date", "cal", "journalctl", "systemctl status", "systemctl --failed",
             "systemctl --user status", "systemctl --user --failed", "systemctl list-units",
             "systemctl is-active", "systemctl is-failed", "systemd-analyze", "dpkg -l", "dpkg --audit",
             "dpkg-query", "apt list", "apt-cache policy", "apt policy", "snap list", "snap changes",
             "flatpak list", "ubuntu-drivers list", "mokutil --sb-state", "ip -br", "ip addr",
             "ip route", "nmcli general status", "nmcli device status", "ping -c", "wpctl status",
             "wpctl get-volume", "gsettings get", "ps aux", "ps -eo", "top -bn1", "who", "fastfetch",
             "cat /proc/", "cat /sys/", "cat /etc/os-release", "cat /var/log/", "zcat /var/log/",
             "ls", "grep", "head", "tail -n", "wc", "sort", "uniq"]
# The only actions beyond reading: open an installed app, a web page in the default browser, a folder
OPENERS = ["gtk-launch", "nautilus --new-window", "xdg-open"]   # rules match whole words, not URL prefixes
SCREEN_DIR = os.path.join(GLib.get_user_cache_dir(), "kinobu", "willow")   # kinobu-do screenshot
# Folders outside $HOME it may read (Claude Code asks for anything outside the working folder)
READ_DIRS = ["/usr/share/applications", "/var/lib/snapd/desktop/applications", "/var/log", "/etc",
             SKILL_DIR]
# Read: only the skill and the last screenshot ("//" is an absolute path in Claude Code's rules)
READ_FILES = [f"Read(/{SKILL_DIR}/**)", f"Read(/{SCREEN_DIR}/**)"]
LOOKING = ["WebSearch", "WebFetch"] + [f"Bash({c}:*)" for c in READ_ONLY] + READ_FILES
# Willow itself may also open things and take kinobu-do's safe actions; background jobs only look
ALLOWED = LOOKING + [f"Bash({c}:*)" for c in OPENERS] + ["Bash(kinobu-do:*)"]


class Talk:
    """One headless agent process for the whole talk, at the mode chosen in the settings (Haiku at
    low effort by default) with the prompt above and a few narrow tools, so a turn costs a fraction
    of a cent. The answer arrives in pieces (on_delta)."""

    def __init__(self, config: dict, on_delta: Callable, on_done: Callable, on_tool: Callable):
        """Starts it; each on_ is called in the window's thread."""
        self.on_delta, self.on_done, self.on_tool, self.proc = on_delta, on_done, on_tool, None
        path = agent_path()
        if not path or os.path.basename(path) != "claude":     # other agents: later
            return
        model, effort = settings.model(config)
        args = [path, "-p", "--model", model, "--effort", effort,
                "--input-format", "stream-json",
                "--output-format", "stream-json", "--include-partial-messages", "--verbose",
                "--system-prompt", prompt.talk(config), "--tools", "Bash,WebSearch,WebFetch,Read",
                "--allowedTools", *ALLOWED, "--add-dir", *READ_DIRS,
                "--strict-mcp-config", "--disable-slash-commands",
                "--setting-sources", "", "--no-session-persistence"]
        try:
            self.proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=subprocess.DEVNULL, text=True, bufsize=1,
                                         cwd=os.path.expanduser("~"),
                                         env={**os.environ, "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"})
        except OSError:
            return
        threading.Thread(target=self.read, daemon=True).start()

    def ready(self) -> bool:
        """True while the process is there."""
        return self.proc is not None and self.proc.poll() is None

    def send(self, text: str) -> bool:
        """What the person said. False when nobody takes it."""
        message = {"type": "user", "message": {"role": "user", "content": text}}
        try:
            self.proc.stdin.write(json.dumps(message) + "\n")
            self.proc.stdin.flush()
            return True
        except (OSError, AttributeError, ValueError):
            return False

    def read(self) -> None:
        """Its messages, one per line, until it ends."""
        for line in self.proc.stdout:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if event.get("type") == "stream_event":
                ev = event.get("event", {})
                delta = ev.get("delta", {})
                if ev.get("type") == "content_block_delta" and delta.get("type") == "text_delta":
                    GLib.idle_add(self.on_delta, delta.get("text", ""))
                elif ev.get("type") == "content_block_stop":
                    GLib.idle_add(self.on_delta, "\n")           # text before a tool ends a sentence
            elif event.get("type") == "assistant":
                for block in event.get("message", {}).get("content", []):
                    if block.get("type") == "tool_use":
                        GLib.idle_add(self.on_tool, block.get("name", ""))
            elif event.get("type") == "result":
                GLib.idle_add(self.on_done, bool(event.get("is_error")))
        GLib.idle_add(self.on_done, True)                     # the process ended

    def stop(self) -> None:
        """Ends the process, and the talk with it."""
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()


class Background:
    """A quick check on a stronger model (Sonnet, medium effort), without a window or a saved
    session: it may only look (read-only commands, the guides, the web). on_done gets the spoken
    answer, or None when it failed."""

    def __init__(self, config: dict, task: str, on_done: Callable):
        """Starts it on its own thread."""
        path = agent_path()
        if not path or os.path.basename(path) != "claude":
            GLib.idle_add(on_done, None)
            return
        args = [path, "-p", task, "--model", config["background_model"],
                "--effort", config["background_effort"], "--output-format", "json",
                "--system-prompt", prompt.background(), "--tools", "Bash,WebSearch,WebFetch,Read",
                "--allowedTools", *LOOKING, "--add-dir", *READ_DIRS,
                "--strict-mcp-config", "--disable-slash-commands",
                "--setting-sources", "", "--no-session-persistence"]

        def work() -> None:
            """Waits for the answer and passes it on."""
            answer = None
            try:
                out = subprocess.run(args, capture_output=True, text=True, timeout=600, check=False,
                                     cwd=os.path.expanduser("~"),
                                     env={**os.environ, "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"})
                result = json.loads(out.stdout or "{}")
                if not result.get("is_error"):
                    answer = (result.get("result") or "").strip() or None
            except (OSError, subprocess.TimeoutExpired, ValueError):
                pass
            GLib.idle_add(on_done, answer)
        threading.Thread(target=work, daemon=True).start()
