"""Claude Code as Willow sees it, without the real one: what it says to an MCP server, and a `claude` that plays what it is given."""

import json
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path

PLAN = {"subscriptionType": "Claude Pro", "apiProvider": "firstParty"}
KEY = {"tokenSource": "none", "apiKeySource": "ANTHROPIC_API_KEY", "apiProvider": "firstParty"}

PROGRAM = """#!{python}
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
sys.stdin.readline()                       # who are you?
print(json.dumps({{"type": "control_response", "response": {{"subtype": "success", "request_id": "hello", "response": {{"account": ACCOUNT}}}}}}))
heard = [sys.stdin.readline()]
for step in json.load(open(here + "/plays.json")):
    print(step if isinstance(step, str) else json.dumps(step), flush=True)
    if not isinstance(step, str) and step.get("type") == "control_request":
        heard.append(sys.stdin.readline())
json.dump({{"args": sys.argv[1:], "env": dict(os.environ), "cwd": os.getcwd(), "heard": [json.loads(one) for one in heard if one]}},
          open(here + "/seen.json", "w"))
print(json.dumps(LAST), flush=True)
"""


class Claude:
    """A `claude` in a folder, that says what it is told to and writes down how it was started and what it heard."""

    def __init__(self, folder: Path, *plays: dict | str, last: dict | None = None, account: dict = PLAN):
        """`plays`: its messages, or lines as they are; after a request it waits for its answer. `last`: how it ends."""
        self.folder, self.path = folder, folder / "claude"
        (folder / "plays.json").write_text(json.dumps(plays))
        last = last or {"type": "result", "is_error": False, "result": "Done."}
        self.path.write_text(PROGRAM.format(python=sys.executable).replace("LAST", f"json.loads({json.dumps(last)!r})").replace("ACCOUNT", repr(account)))
        self.path.chmod(0o755)

    def seen(self) -> dict:
        """Its `args`, `env`, `cwd` and what it `heard`."""
        return json.loads((self.folder / "seen.json").read_text())


CHAT = """#!{python}
import json, os, sys, time
here = os.path.dirname(os.path.abspath(__file__))
say = lambda one: print(json.dumps(one), flush=True)
turns, heard, everything = json.load(open(here + "/turns.json")), [], []
def one():
    line = sys.stdin.readline()
    if not line:
        sys.exit()
    message = json.loads(line)
    asked = message.get("request") or {{}}
    change = asked.get("subtype") not in (None, "interrupt")
    everything.append(asked or message["message"]["content"])
    if not change:
        heard.append(message)
    json.dump({{"args": sys.argv[1:], "env": dict(os.environ), "cwd": os.getcwd(), "heard": heard, "everything": everything}},
              open(here + "/next.json", "w"))
    os.replace(here + "/next.json", here + "/seen.json")
    if change:                             # it says yes to all, but to a model that is not there
        say({{"type": "control_response", "response": {{"subtype": "error" if asked.get("model") == "gone" else "success",
             "request_id": message["request_id"], "response": {{"account": ACCOUNT}}}}}})
    return None if change else message
def hear():
    while not (message := one()):
        pass
    return message
while True:
    if hear()["type"] != "user":
        continue                           # an interrupt with nothing to interrupt
    for step in turns.pop(0):
        if step == "die":
            sys.exit(1)
        elif step == "change":             # it is asked for one in the middle of the turn
            one()
        elif step == "deaf":
            time.sleep(60)
        elif step == "wait":               # until it is interrupted; what was on its way comes all the same
            while hear()["type"] != "control_request":
                pass
            say({{"type": "stream_event", "event": {{"type": "content_block_delta", "delta": {{"type": "text_delta", "text": "late"}}}}}})
            say({{"type": "result", "subtype": "error_during_execution", "is_error": True}})
        else:
            say(step)
"""


class Chat(Claude):
    """A `claude` that stays for a whole talk: for each order, the next of its turns."""

    def __init__(self, folder: Path, *turns: list[dict | str], account: dict = PLAN):
        """The steps of a turn are its messages, or "wait" (until it is interrupted), "change" (until it is asked for
        one), "deaf" (to everything) or "die". `everything` that it was asked is in `seen`, `heard` is without changes."""
        self.folder, self.path = folder, folder / "claude"
        (folder / "turns.json").write_text(json.dumps(turns))
        self.path.write_text(CHAT.format(python=sys.executable).replace("ACCOUNT", repr(account)))
        self.path.chmod(0o755)


class Mcp:
    """Claude Code's end of one of the servers of an --mcp-config file, as 2.1.346 was seen to behave."""

    def __init__(self, config: Path, **env: str):
        """Starts the server and does what Claude Code does first. `env` goes over the file's own."""
        server = json.loads(Path(config).read_text())["mcpServers"]["willow"]
        self.proc = subprocess.Popen([server["command"], *server["args"]], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                     env={**os.environ, **server["env"], **env})
        self.number, self.said = 0, queue.Queue()
        threading.Thread(target=self.read, daemon=True).start()

    def read(self) -> None:
        """All that the server says, then None."""
        for line in self.proc.stdout:
            self.said.put(json.loads(line))
        self.said.put(None)

    def send(self, method: str, notice: bool = False, **params: object) -> int:
        """A message, and the number that its answer will have."""
        self.number += 1
        message = {"jsonrpc": "2.0", "method": method, "params": params}
        self.raw(json.dumps(message if notice else {**message, "id": self.number}))
        return self.number

    def raw(self, line: str) -> None:
        """A line as it is."""
        self.proc.stdin.write(line + "\n")
        self.proc.stdin.flush()

    def heard(self, seconds: float = 10) -> dict | None:
        """The next thing that the server says; None when it has ended."""
        return self.said.get(timeout=seconds)

    def begin(self) -> list[dict]:
        """The first messages of a talk, and the tools that the server gives."""
        self.send("server/discover")
        assert self.heard()["error"]["code"] == -32601
        self.send("initialize", protocolVersion="2025-06-18", capabilities={}, clientInfo={"name": "claude-code"})
        assert self.heard()["result"]["protocolVersion"] == "2025-06-18"
        self.send("notifications/initialized", notice=True)
        self.send("tools/list")
        return self.heard()["result"]["tools"]

    def call(self, name: str, **args: object) -> int:
        """Asks for a tool, without waiting."""
        return self.send("tools/call", name=name, arguments=args)

    def cancel(self, number: int) -> None:
        """The person interrupted the turn."""
        self.send("notifications/cancelled", notice=True, requestId=number, reason="interrupted")

    def end(self) -> int:
        """Claude Code ends, and the server with it."""
        self.proc.stdin.close()
        code = self.proc.wait(10)
        self.proc.stderr.close()
        return code
