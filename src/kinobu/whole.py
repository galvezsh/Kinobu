"""A file in a folder of the person's, written whole or not at all: what the apps and Willow keep. The installer has its own way
(`system/files.py`), which writes it down in the list of what Kinobu did."""

import os
import shutil
import threading
from contextlib import suppress


def write(path: str, data: str | bytes, *, private: bool = False) -> None:
    """A file with another content. All of it is on the disk before it takes the place of the one of before: a power cut leaves empty
    what was just written. One that is a link stays so, and each keeps who may read it (`private`: only its owner). OSError, and the
    one of before is still there."""
    path = os.path.realpath(path)
    folder = os.path.dirname(path)
    new = os.path.join(folder, f".kinobu-{os.getpid()}-{threading.get_ident()}.new")
    os.makedirs(folder, exist_ok=True)
    try:
        with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600 if private else 0o666), "wb") as file:
            file.write(data.encode("utf-8", "surrogateescape") if isinstance(data, str) else data)
            file.flush()
            os.fsync(file.fileno())
        if not private:
            with suppress(FileNotFoundError):
                shutil.copymode(path, new)
        os.replace(new, path)
    except BaseException:
        with suppress(OSError):
            os.unlink(new)
        raise
