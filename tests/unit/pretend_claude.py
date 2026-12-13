"""Claude Code as Willow sees it, without the real one: what it says to an MCP server, message by message."""

import json
import os
import queue
import subprocess
import threading
from pathlib import Path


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
