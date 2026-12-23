"""The way from Claude Code to the desk. Claude Code starts `run.py willow-server`, an MCP server over stdio
that has no tool of its own: it asks the desk for their list and passes each call on, through a socket of the
person's with a secret word. `Calls` is the desk's end of that socket, in Willow's process.

One JSON object per line. To the desk, always with "word": {"list": true}, {"id", "name", "args"} or
{"cancel": id}. From the desk: {"tools": […]} or {"id", "text", "pictures"} (JPEG, in base64)."""

import base64
import hmac
import json
import os
import secrets
import selectors
import shutil
import socket
import sys
import threading
from pathlib import Path
from typing import TYPE_CHECKING

from kinobu.paths import runtime

if TYPE_CHECKING:
    from kinobu.willow.desk import Desk

RUN = Path(__file__).resolve().parents[1] / "run.py"
SOCKET, WORD = "KINOBU_WILLOW_SOCKET", "KINOBU_WILLOW_WORD"
LONGEST = 8 * 1024 * 1024                      # of a line: more is not a call
START = 5                                      # seconds for the desk to give its list


def folder() -> Path:
    """Willow's folder while the session lasts, only the person's: the socket is in it, and what was said. What it holds begins with
    the number of its process (`mine`)."""
    return runtime("kinobu-willow")


def mine() -> str:
    """How the name of what this process puts there begins."""
    return f"{os.getpid()}-"


def sweep() -> None:
    """What a Willow that was killed left there goes; not what is of one that lives, in another session."""
    for left in folder().iterdir():
        number = left.name.partition("-")[0]
        if not number.isdigit() or not Path("/proc", number).exists():
            shutil.rmtree(left, ignore_errors=True) if left.is_dir() else left.unlink(missing_ok=True)


def packed(message: dict) -> bytes:
    """A message as its line."""
    return json.dumps(message).encode() + b"\n"


def unpacked(line: bytes) -> dict:
    """The message of a line; what is not one, an empty one."""
    try:
        message = json.loads(line)
    except (ValueError, RecursionError):
        return {}
    return message if isinstance(message, dict) else {}


class Calls:
    """The desk's end: listens on a socket of its own and gives each call to the desk, on its own thread."""

    def __init__(self, desk: "Desk"):
        """Opens the socket and writes the file that tells Claude Code how to start the server: the word goes
        in it, and not in the command line, which everybody on the computer can read."""
        self.desk, self.word, self.lines = desk, secrets.token_hex(32), set()
        place, name = folder(), mine() + secrets.token_hex(8)
        self.path, self.config = place / f"{name}.sock", place / f"{name}.json"
        server = {"command": sys.executable, "args": ["-I", "-X", "utf8", str(RUN), "willow-server"],
                  "env": {SOCKET: str(self.path), WORD: self.word}}
        with open(os.open(self.config, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
            json.dump({"mcpServers": {"willow": server}}, f)
        self.socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.socket.bind(str(self.path))
        self.socket.listen()
        threading.Thread(target=self.listen, daemon=True).start()

    def listen(self) -> None:
        """Takes whoever comes until it is closed."""
        while True:
            try:
                line, _address = self.socket.accept()
            except OSError:
                return
            self.lines.add(line)
            threading.Thread(target=self.attend, args=(line,), daemon=True).start()

    def attend(self, line: socket.socket) -> None:
        """One server, until it goes: then nothing that it asked for and has not begun is done."""
        calls: dict[int | str, threading.Event] = {}
        sending = threading.Lock()

        def reply(message: dict) -> None:
            """One line back, if there is still somebody."""
            try:
                with sending:
                    line.sendall(packed(message))
            except OSError:
                pass

        def work(number: int | str, message: dict, cancelled: threading.Event) -> None:
            """One call, as long as it takes."""
            done = self.desk.answer(str(message.get("name")), message.get("args"), cancelled)
            del calls[number]
            reply({"id": number, "text": done.text, "pictures": [base64.b64encode(one).decode() for one in done.pictures]})

        try:
            with line, line.makefile("rb") as coming:
                while text := coming.readline(LONGEST):
                    message = unpacked(text)
                    if not hmac.compare_digest(str(message.get("word")).encode("utf-8", "replace"), self.word.encode()):
                        return                 # not ours: not a word back
                    number = message.get("id")
                    if message.get("list"):
                        reply({"tools": self.desk.listed()})
                    elif isinstance(message.get("cancel"), int | str):
                        if event := calls.get(message["cancel"]):
                            event.set()
                    elif isinstance(number, int | str) and number not in calls:
                        calls[number] = threading.Event()
                        threading.Thread(target=work, args=(number, message, calls[number]), daemon=True).start()
        except OSError:
            pass
        finally:
            self.lines.discard(line)
            for event in list(calls.values()):
                event.set()

    def close(self) -> None:
        """Nobody else comes, who is there goes, and its files too."""
        for line in (self.socket, *self.lines):
            try:
                line.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        self.socket.close()
        self.path.unlink(missing_ok=True)
        self.config.unlink(missing_ok=True)


class Lines:
    """The whole lines that come from a file descriptor."""

    def __init__(self, number: int):
        """Nothing read yet."""
        self.number, self.rest = number, b""

    def read(self) -> list[bytes] | None:
        """Those that have arrived (waits if there is nothing), or None at the end."""
        piece = os.read(self.number, 65536)
        if not piece:
            return None
        *whole, self.rest = (self.rest + piece).split(b"\n")
        return whole


class Server:
    """Claude Code on one side, the desk on the other. It reads both at once: a call may wait minutes for a
    card, and be cancelled meanwhile."""

    def __init__(self, line: socket.socket, word: str):
        """Asks for the list of tools: with no list there is no server, and Claude Code says that it failed."""
        self.line, self.word, self.waiting = line, word, set()
        self.desk = Lines(line.fileno())
        line.settimeout(START)
        self.tell(list=True)
        while not (lines := self.first()):
            pass
        self.tools = unpacked(lines[0])["tools"]
        line.settimeout(None)

    def first(self) -> list[bytes]:
        """The first lines of the desk, in time."""
        with selectors.DefaultSelector() as ready:
            ready.register(self.line, selectors.EVENT_READ)
            lines = self.desk.read() if ready.select(START) else None
        if lines is None:
            raise OSError("the desk does not answer")
        return lines

    def tell(self, **message: object) -> None:
        """A message to the desk."""
        self.line.sendall(packed({"word": self.word, **message}))

    def answer(self, number: int | str, **message: object) -> None:
        """An answer to Claude Code."""
        sys.stdout.buffer.write(packed({"jsonrpc": "2.0", "id": number, **message}))
        sys.stdout.buffer.flush()

    def give(self, number: int | str, text: str, pictures: tuple[str, ...] = (), failed: bool = False) -> None:
        """What a call gave. One that was cancelled gets no answer."""
        if number in self.waiting:
            self.waiting.remove(number)
            images = [{"type": "image", "data": one, "mimeType": "image/jpeg"} for one in pictures]
            self.answer(number, result={"content": [{"type": "text", "text": text}, *images], "isError": failed})

    def asked(self, message: dict) -> None:
        """One message of Claude Code (specs/facts.md, "Willow's tools")."""
        number, method, params = message.get("id"), message.get("method"), message.get("params")
        params = params if isinstance(params, dict) else {}
        if method == "notifications/cancelled":
            gone = params.get("requestId")
            if isinstance(gone, int | str) and gone in self.waiting:
                self.waiting.remove(gone)
                self.tell(cancel=gone)
        elif not isinstance(number, int | str) or not isinstance(method, str):
            return                             # a notice, or an answer to nothing: nothing back
        elif method == "initialize":
            self.answer(number, result={"protocolVersion": params.get("protocolVersion"), "capabilities": {"tools": {}},
                                        "serverInfo": {"name": "willow", "version": "1"}})
        elif method == "ping":
            self.answer(number, result={})
        elif method == "tools/list":
            self.answer(number, result={"tools": self.tools})
        elif method == "tools/call":
            self.waiting.add(number)
            self.tell(id=number, name=params.get("name"), args=params.get("arguments", {}))
        else:
            self.answer(number, error={"code": -32601, "message": "Method not found"})

    def run(self) -> int:
        """Both sides until one ends. Without the desk, what was waiting is told that it was not done."""
        claude = Lines(sys.stdin.fileno())
        with selectors.DefaultSelector() as ready:
            ready.register(claude.number, selectors.EVENT_READ, claude)
            ready.register(self.line, selectors.EVENT_READ, self.desk)
            while True:
                for key, _events in ready.select():
                    lines = key.data.read()
                    if lines is None and key.data is claude:
                        return 0
                    if lines is None:
                        for number in list(self.waiting):
                            self.give(number, "Willow closed before it answered.", failed=True)
                        return 1
                    for message in map(unpacked, lines):
                        if key.data is claude:
                            self.asked(message)
                        else:
                            self.give(message.get("id"), message.get("text", ""), message.get("pictures", ()))


def main(_argv: list[str]) -> int:
    """The server that Claude Code starts; it ends with it."""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as line:
            line.connect(os.environ[SOCKET])
            return Server(line, os.environ[WORD]).run()
    except (KeyError, OSError) as error:
        print(f"willow-server: {error!r}", file=sys.stderr)
        return 1
