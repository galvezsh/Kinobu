"""Downloads: curl with timeouts that give up on a dead connection, tried again when what fails is something that passes,
from where they were, and with their SHA-256 checked."""

import json
import os
import time
from contextlib import nullcontext
from pathlib import Path

from kinobu.errors import E_CHECKSUM, E_DOWNLOAD, KinobuError
from kinobu.system.files import Files, sha256_of
from kinobu.system.proc import Proc

# Without the person's ~/.curlrc (an "insecure" of years ago would count for what root installs), and never without HTTPS,
# wherever a site sends it. Fails on HTTP errors, and gives up on a connection that never answers or stalls (under 10 KB/s for
# a minute, as after a cut in the internet) instead of hanging.
CURL = ["curl", "-q", "--proto", "=https", "-fsSL", "--connect-timeout", "20", "--speed-limit", "10240", "--speed-time", "60",
        "-w", "\\n%{http_code}"]
# What may go well a moment later: a name or a connection that fails, one that is cut halfway, a site that is busy. Not by
# curl's --retry: it does not try again a connection that is cut, and it sleeps as long as the site says, an hour too
TRIES, PAUSE = 4, 5
UNREACHED = {5, 6, 7}
CUT = {*UNREACHED, 18, 28, 35, 52, 55, 56, 92}
BUSY = {408, 429, 500, 502, 503, 504, 522, 524}
HTTP_ERROR, NOT_WRITTEN, CANNOT_RESUME, NOT_THEM = 22, 23, 33, 60
WHOLE, GONE = 416, (404, 410)


def why(code: int, status: int) -> tuple[str, str]:
    """What happened to a download, by curl's exit code and the site's, and what can be done."""
    if code == NOT_WRITTEN:
        return "it could not be written", "look at the free space of the disk and run it again"
    if code == NOT_THEM:
        return "the site could not prove who it is", "look at the date and the time of this computer and run it again"
    if code == HTTP_ERROR:
        return ("it is not there any more", "a newer version may know where it is") if status in GONE else \
            (f"the site answered {status}", "run it again later")
    return f"curl {code}", "check the internet connection and run it again"


class Release:
    """The latest release of a project on GitHub: its version and its files."""

    def __init__(self, data: dict) -> None:
        """Read the API's answer."""
        self.version = str(data.get("tag_name") or "").removeprefix("v")
        self.preliminary = bool(data.get("prerelease") or data.get("draft"))
        self.files = {str(a.get("name")): a for a in data.get("assets") or [] if isinstance(a, dict)}

    def url(self, name: str) -> str:
        """A file's address ("" when the release lacks it)."""
        return str(self.files.get(name, {}).get("browser_download_url") or "")

    def digest(self, name: str) -> str:
        """GitHub's own SHA-256 of a file ("" when it gives none)."""
        kind, _, value = str(self.files.get(name, {}).get("digest") or "").partition(":")
        return value if kind == "sha256" else ""

    def size(self, name: str) -> int:
        """Its bytes (0 when it is not said)."""
        return int(self.files.get(name, {}).get("size") or 0)


class Net:
    """Gets files and small JSON answers from the internet."""

    def __init__(self, proc: Proc, files: Files, sleep=time.sleep) -> None:
        """The command runner (curl) and the file layer (paths, temp folder); sleep is replaced in tests."""
        self.proc = proc
        self.files = files
        self.sleep = sleep
        self.reached = True                       # once nothing answers, each of the ones that follow asks only once
        self.releases: dict[str, Release | None] = {}
        self.gone: set[str] = set()               # what a site said that it does not have

    def download(self, url: str, dest: str | Path, sha256: str | None = None, resume: bool = False) -> str:
        """Download to dest through dest.part; with resume, what a run before left there is not asked for again. Its SHA-256.

        One that is given is checked before the file takes its name, and the disk has it by then: after a power cut
        one that is there is whole.
        """
        real, ui = self.files.p(dest), self.proc.ui
        part = real.with_name(real.name + ".part")
        real.parent.mkdir(parents=True, exist_ok=True)
        if not resume:
            part.unlink(missing_ok=True)
        elif sha256 and real.is_file() and sha256_of(real) == sha256.lower():
            return sha256.lower()

        def size() -> str:
            """Megabytes downloaded so far."""
            try:
                return f"{part.stat().st_size // 1048576} MB downloaded"
            except OSError:
                return "connecting…"

        ui.log(f"$ download {url}")
        with ui.live(size) if ui.tty else nullcontext():
            code, status, _ = self._curl(url, part)
            if code == CANNOT_RESUME or (code, status) == (HTTP_ERROR, WHOLE):      # it cannot go on from there, or it had arrived whole
                part.unlink(missing_ok=True)
                code, status, _ = self._curl(url, part)
        if code != 0:
            what, hint = why(code, status)
            raise KinobuError(E_DOWNLOAD, f"{url} could not be downloaded: {what}", hint)
        found = sha256_of(part)
        if sha256 and found != sha256.lower():
            part.unlink(missing_ok=True)
            raise KinobuError(E_CHECKSUM, f"{url} did not match its checksum: it was not used")
        with open(part, "rb") as f:
            os.fsync(f.fileno())
        part.replace(real)
        return found

    def _curl(self, url: str, part: Path | None = None) -> tuple[int, int, str]:
        """Ask for a url, into part and from where it was, or for its text: curl's exit code, the site's, and the text."""
        argv = [*CURL, *(["-C", "-", "-o", str(part)] if part else []), url]
        for left in reversed(range(TRIES if self.reached else 1)):
            done = self.proc.run(argv, capture=True, check=False, live=False)
            text, _, said = done.out.rpartition("\n")
            status = int(said) if said.isdigit() else 0
            if not left or not (done.code in CUT or (done.code == HTTP_ERROR and status in BUSY)):
                break
            self.sleep(PAUSE)
        self.reached = done.code not in UNREACHED
        return done.code, status, text

    def get_text(self, url: str) -> str | None:
        """A small text answer (an API, a checksum file), None when it fails."""
        code, status, text = self._curl(url)
        if status in GONE:
            self.gone.add(url)
        return text if code == 0 else None

    def get_json(self, url: str):
        """A small JSON answer, None when it fails or is not JSON."""
        text = self.get_text(url)
        if text is None:
            return None
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return None

    def latest(self, repository: str) -> Release | None:
        """The latest release of a project of GitHub's ("owner/name"), asked for once in a run: without a version nor files when it has
        none yet, None when it cannot be known."""
        if repository not in self.releases:
            url = f"https://api.github.com/repos/{repository}/releases/latest"
            data = self.get_json(url)
            self.releases[repository] = Release(data) if isinstance(data, dict) and data.get("tag_name") else Release({}) if url in self.gone else None
        return self.releases[repository]
