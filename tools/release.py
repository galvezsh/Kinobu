"""Builds a Kinobu release for GitHub: dist/kinobu-X.Y.Z.tar.gz (the launcher, src/, files/, LICENSE and
README.md, only files git tracks) and dist/SHA256SUMS; with --sign, SHA256SUMS.asc signed with the owner's
GPG key (gpg asks for it). The archive is reproducible: the same commit gives the same bytes.

Usage: python3 tools/release.py [--sign]
Then:  gh release create vX.Y.Z dist/kinobu-X.Y.Z.tar.gz dist/SHA256SUMS [dist/SHA256SUMS.asc]
"""

import gzip
import hashlib
import io
import re
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHIPPED = ("kinobu", "src", "files", "LICENSE", "README.md")


def version() -> str:
    """The version in src/kinobu/__init__.py."""
    found = re.search(r'^VERSION = "([0-9]+\.[0-9]+\.[0-9]+)"$', (ROOT / "src/kinobu/__init__.py").read_text(), re.M)
    if not found:
        sys.exit("No VERSION in src/kinobu/__init__.py")
    return found.group(1)


def tracked() -> list[str]:
    """The shipped files git tracks (never local notes, caches or anything untracked)."""
    out = subprocess.run(["git", "ls-files", "-z", "--", *SHIPPED], cwd=ROOT, capture_output=True, check=True).stdout
    return sorted(p for p in out.decode().split("\0") if p and "__pycache__" not in p)


def clean_tree() -> bool:
    """True when the shipped files have no uncommitted changes."""
    out = subprocess.run(["git", "status", "--porcelain", "--", *SHIPPED], cwd=ROOT, capture_output=True, text=True,
                         check=True).stdout
    return not out.strip()


def archive(name: str, files: list[str]) -> bytes:
    """A reproducible .tar.gz: sorted, fixed times and owners, plain modes."""
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for path in files:
            data = (ROOT / path).read_bytes()
            info = tarfile.TarInfo(f"{name}/{path}")
            info.size, info.mtime, info.uid, info.gid, info.uname, info.gname = len(data), 0, 0, 0, "", ""
            info.mode = 0o755 if (ROOT / path).stat().st_mode & 0o111 else 0o644
            tar.addfile(info, io.BytesIO(data))
    packed = io.BytesIO()
    with gzip.GzipFile(fileobj=packed, mode="wb", mtime=0, filename="") as gz:
        gz.write(raw.getvalue())
    return packed.getvalue()


def main(argv: list[str]) -> int:
    """Build the archive and its checksums (and their signature with --sign)."""
    if not clean_tree():
        print("Commit the changes first: the release is built from what git tracks", file=sys.stderr)
        return 1
    ver = version()
    name = f"kinobu-{ver}"
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    data = archive(name, tracked())
    (dist / f"{name}.tar.gz").write_bytes(data)
    sums = dist / "SHA256SUMS"
    sums.write_text(f"{hashlib.sha256(data).hexdigest()}  {name}.tar.gz\n")
    print(f"dist/{name}.tar.gz ({len(data) // 1024} KB)\ndist/SHA256SUMS")
    if "--sign" in argv:
        subprocess.run(["gpg", "--armor", "--detach-sign", "--yes", "-o", str(sums) + ".asc", str(sums)], check=True)
        print("dist/SHA256SUMS.asc")
    assets = " ".join(f"dist/{f}" for f in (f"{name}.tar.gz", "SHA256SUMS", *(["SHA256SUMS.asc"] if "--sign" in argv else [])))
    print(f"\nPublish it with:\n  gh release create v{ver} {assets}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
