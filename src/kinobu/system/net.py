"""Downloads: curl with timeouts that give up on a dead connection, resume, SHA-256 checks."""

import hashlib
import json
import os
from pathlib import Path

from kinobu.errors import E_CHECKSUM, E_DOWNLOAD, KinobuError
from kinobu.system.files import Files
from kinobu.system.proc import Proc

# Without the person's ~/.curlrc (an "insecure" of years ago would count for what root installs), and never without HTTPS,
# wherever a site sends it. Fails on HTTP errors, gives up on a connection that never answers or stalls (under 10 KB/s for
# a minute, as after a cut in the internet) instead of hanging, and tries again three times.
CURL = ["curl", "-q", "--proto", "=https", "-fsSL", "--connect-timeout", "20", "--speed-limit", "10240", "--speed-time", "60",
        "--retry", "3", "--retry-delay", "5", "--retry-connrefused"]
HTTP_ERROR, CANNOT_RESUME = 22, 33


def sha256_of(path: Path) -> str:
    """The SHA-256 of a file, in hex."""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


class Net:
    """Gets files and small JSON answers from the internet."""

    def __init__(self, proc: Proc, files: Files) -> None:
        """The command runner (curl) and the file layer (paths, temp folder)."""
        self.proc = proc
        self.files = files

    def download(self, url: str, dest: str | Path, sha256: str | None = None, resume: bool = False) -> None:
        """Download to dest through dest.part; with resume a cut download goes on from where it stopped.

        A SHA-256, when given, is checked before the file takes its name, and the disk has it by then: after a power cut
        one that is there is whole.
        """
        real = self.files.p(dest)
        part = real.with_name(real.name + ".part")
        real.parent.mkdir(parents=True, exist_ok=True)
        if not resume:
            part.unlink(missing_ok=True)
        had = resume and part.exists()
        code = self._curl(url, part, resume)
        if had and code in (HTTP_ERROR, CANNOT_RESUME):       # the site cannot go on from there, or it had arrived whole
            part.unlink(missing_ok=True)
            code = self._curl(url, part, False)
        if code != 0:
            raise KinobuError(E_DOWNLOAD, f"{url} could not be downloaded (curl {code})",
                              "check the internet connection and run it again")
        if sha256 and sha256_of(part) != sha256.lower():
            part.unlink(missing_ok=True)
            raise KinobuError(E_CHECKSUM, f"{url} did not match its checksum: it was not used")
        with open(part, "rb") as f:
            os.fsync(f.fileno())
        part.replace(real)

    def _curl(self, url: str, part: Path, resume: bool) -> int:
        """Run curl into part, showing the megabytes that arrived; its exit code."""
        argv = [*CURL, *(["-C", "-"] if resume else []), url, "-o", str(part)]

        def size() -> str:
            """Megabytes downloaded so far."""
            try:
                return f"{part.stat().st_size // 1048576} MB downloaded"
            except OSError:
                return "connecting…"

        ui = self.proc.ui
        ui.log(f"$ download {url}")
        if not ui.tty:
            return self.proc.run(argv, check=False, live=False).code
        with ui.live(size):
            return self.proc.run(argv, check=False, live=False).code

    def get_text(self, url: str) -> str | None:
        """A small text answer (an API, a checksum file), None when it fails."""
        result = self.proc.run([*CURL, url], capture=True, check=False, live=False)
        return result.out if result.ok else None

    def get_json(self, url: str):
        """A small JSON answer, None when it fails or is not JSON."""
        text = self.get_text(url)
        if text is None:
            return None
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return None
