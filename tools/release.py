"""Builds a Kinobu release for GitHub: dist/kinobu-X.Y.Z.tar.gz (the launcher, src/, files/, LICENSE and
README.md, only files git tracks) and dist/SHA256SUMS. The archive is reproducible: the same commit gives the same bytes.

With files/release-key.asc, SHA256SUMS.asc too, signed with that very key (gpg asks for it) and checked as `kinobu update`
will: a release without it, or with another, would stop every computer that has the key.

Usage: python3 tools/release.py
Then:  what it prints, `gh release create vX.Y.Z --verify-tag …`: only once its commit has the tag
"""

import gzip
import hashlib
import io
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHIPPED = ("kinobu", "src", "files", "LICENSE", "README.md")
KEY = ROOT / "files" / "release-key.asc"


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


def tagged(tag: str) -> bool:
    """True when this very commit has it: `gh` would put a tag that is not there on the last commit of the main branch."""
    return tag in subprocess.run(["git", "tag", "--points-at", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()


def sign(sums: Path, key: Path) -> Path:
    """The signature of the checksums, by the key that computers have and no other, checked with what they have."""
    signature = sums.with_name(f"{sums.name}.asc")
    with tempfile.TemporaryDirectory() as folder:
        gpg = ["gpg", "--homedir", folder, "--batch"]
        shown = subprocess.run([*gpg, "--with-colons", "--show-keys", str(key)], stdout=subprocess.PIPE, text=True, check=True).stdout
        whose = [line.split(":")[9] for line in shown.splitlines() if line.startswith("fpr:")]
        if not whose:
            sys.exit(f"{key} has no key")
        subprocess.run(["gpg", "--armor", "--detach-sign", "--yes", "-u", whose[0], "-o", str(signature), str(sums)], check=True)
        subprocess.run([*gpg, "--yes", "--dearmor", "-o", f"{folder}/key.gpg", str(key)], check=True)
        if subprocess.run(["gpgv", "--keyring", f"{folder}/key.gpg", str(signature), str(sums)], check=False).returncode:
            signature.unlink()
            sys.exit(f"The signature is not of {key}: no computer would take this release")
    return signature


def main() -> int:
    """Build the archive and its checksums, and their signature when computers have the key."""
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
    made = [dist / f"{name}.tar.gz", sums, *([sign(sums, KEY)] if KEY.is_file() else [])]
    print(f"dist/{name}.tar.gz ({len(data) // 1024} KB)", *(f"dist/{one.name}" for one in made[1:]), sep="\n")
    if not tagged(f"v{ver}"):
        print(f"\nTo publish it, this commit needs its tag: git tag -s v{ver}, push it, and run this again")
        return 0
    print(f"\nPublish it with:\n  gh release create v{ver} --verify-tag {' '.join(f'dist/{one.name}' for one in made)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
