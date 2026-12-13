"""The person's files: which ones Willow may touch at all (specs/willow/plan.md, "What is never read")."""

from fnmatch import fnmatch
from pathlib import Path

from kinobu.willow.tools import Refused

DISKS = ("/media", "/run/media", "/mnt")
SECRETS = ("*.env", "*.pem", "*.key", "*.p12", "*.pfx", "*.kdbx", "id_rsa*", "id_ed25519*")
NOWHERE = "There is no such file or folder. Nothing was done."


def forbidden(path: Path) -> bool:
    """True for what is never read, opened nor moved. `path` is already resolved: a link does not get round it."""
    home = Path.home().resolve()
    root = next((one for one in (home, *map(Path, DISKS)) if path.is_relative_to(one)), None)
    if root is None:
        return True
    parts = path.relative_to(root).parts
    return (any(part.startswith(".") for part in parts) or any(fnmatch(part.lower(), name) for part in parts for name in SECRETS)
            or root == home and parts[:1] == ("snap",) and parts[2:3] == ("common",))


def reachable(text: str) -> Path:
    """The real path of a file or folder of the person's. One that is never read is said not to be there: that
    it is may tell something."""
    try:
        path = Path(text).expanduser()
        if path.is_absolute() and (path := path.resolve(strict=True)) and not forbidden(path):
            return path
    except (OSError, RuntimeError, ValueError):
        pass
    raise Refused(NOWHERE)
