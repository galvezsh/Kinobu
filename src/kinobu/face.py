"""Face unlock's package, `kinobu-face`: Howdy 3 repacked on this computer without its install scripts, with dlib
built next to it (specs/face/). Every download is checked against the SHA-256 written here, and nothing runs as
root until APT installs the finished package."""

import bz2
import hashlib
import json
import os
import re
import shutil
import struct
import sys
import tarfile
from pathlib import Path
from xml.sax.saxutils import escape

from kinobu import REPOSITORY
from kinobu.blocks.common import render
from kinobu.engine.step import Ctx
from kinobu.errors import E_FILE, KinobuError
from kinobu.paths import PYTHON, files_dir
from kinobu.system import camera
from kinobu.system.camera import NO_PICTURE

PACKAGE = "kinobu-face"
REVISION = 4                                 # raise it with any change in files/face, in build() or in the pins
HOWDY_VERSION, DLIB = "3.0.2", "dlib-19.24.9"
HOWDY_URL = ("https://github.com/boltgolt/howdy/releases/download/v3.0.2/howdy_3.0.2_amd64.deb",
             "6c48fea3e231bb2a397169fe817a13295ac515e56e51a6df341cfdd4f1822d47")
DLIB_URL = ("https://files.pythonhosted.org/packages/ef/ce/e1c3a58dd0ac8f04b58e1eb6b2e6c568bef41dfbc70ec0aec52403a0d3e6/"
            "dlib-19.24.9.tar.gz", "211a233d1883f6340719b8f5c6a51fad7446702a1d2c7024e4a5053e599f7fb5")
MODELS = "https://raw.githubusercontent.com/davisking/dlib-models/fd81b6308a6a73d4ce08859eb2f4b628a21e27a2/"
MODEL_FILES = {
    "dlib_face_recognition_resnet_model_v1.dat": "abb1f61041e434465855ce81c2bd546e830d28bcbed8d27ffbe5bb408b11553a",
    "shape_predictor_5_face_landmarks.dat": "6e787bbebf5c9efdb793f6cd1f023230c4413306605f24f299f12869f95aa472",
}
# What Howdy's package brings and this one leaves out: scripts that run as root and its PAM profile, for everything
LEFT_OUT = ("DEBIAN/preinst", "DEBIAN/postinst", "DEBIAN/prerm", "usr/share/pam-configs/howdy",
            "usr/share/lintian", "etc/howdy/dlib-data/install.sh", "etc/howdy/dlib-data/Readme.md")
# "workaround" stays off: with "native" the password box of the lock screen may hang
# "dark_threshold" is how much of the picture may be black for Howdy to look for a face in it: its own 60 leaves out a
# face lit only by the infrared light. How alike the face must be ("certainty") is never touched
DARKNESS = "80"
SETTINGS = {"timeout": "3", "suppress_unknown": "true", "dark_threshold": DARKNESS}
# What Howdy says on the lock screen, and its text among the page's (files/i18n, "iris")
MESSAGES = {"Failure, timeout reached": "lock_unknown", "Face detection image too dark": "lock_dark",
            "Unknown error: ": "lock_error", "Identified face as {}": "lock_hello"}
# At the top of the program of Howdy's that the lock screen waits for: a password typed meanwhile waits too
LIMITS = f"import os, signal\nos.environ.update({NO_PICTURE})\nsignal.alarm(12)\n"
CONFIG, HOWDY = "etc/howdy/config.ini", "usr/lib/security/howdy"


def python_series() -> str:
    """Ubuntu's Python the package is built for ("3.14"): dlib only works with that one."""
    return f"{sys.version_info.major}.{sys.version_info.minor}"


def version() -> str:
    """The version this Kinobu wants on this computer."""
    return f"{HOWDY_VERSION}+kinobu{REVISION}~py{python_series()}"


def up_to_date(there: str) -> bool:
    """Whether the installed one will do: the same Howdy, for this Python. One of a later revision, left by `kinobu rollback`, too: it would be
    built for some minutes and APT does not go back by itself."""
    said = re.fullmatch(rf"{re.escape(HOWDY_VERSION)}\+kinobu(\d+)~py{re.escape(python_series())}", there)
    return bool(said) and int(said[1]) >= REVISION


def build(ctx: Ctx, folder: Path) -> Path:
    """The finished .deb, made in this folder as the user."""
    run, net = ctx.sys.proc.run, ctx.sys.net
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    howdy, source, pkg = folder / "howdy.deb", folder / f"{DLIB}.tar.gz", folder / "pkg"
    net.download(HOWDY_URL[0], howdy, sha256=HOWDY_URL[1])
    net.download(DLIB_URL[0], source, sha256=DLIB_URL[1])
    for name, sha in MODEL_FILES.items():
        net.download(f"{MODELS}{name}.bz2", folder / f"{name}.bz2", sha256=sha)
    run(["dpkg-deb", "-R", str(howdy), str(pkg)])
    for name in LEFT_OUT:
        target = pkg / name
        shutil.rmtree(target) if target.is_dir() else target.unlink(missing_ok=True)
    if (pkg / "lib").is_dir():                    # where Ubuntu has it: /lib is a link to usr/lib
        shutil.copytree(pkg / "lib", pkg / "usr/lib", dirs_exist_ok=True)
        shutil.rmtree(pkg / "lib")
    write(pkg / HOWDY / "compare.py", LIMITS + (pkg / HOWDY / "compare.py").read_text(encoding="utf-8"))
    add_dlib(ctx, folder, source, pkg)
    for name in MODEL_FILES:
        write(pkg / "etc/howdy/dlib-data" / name, bz2.decompress((folder / f"{name}.bz2").read_bytes()))
    add_kinobus(ctx, pkg)
    seal(pkg)
    out = folder / f"{PACKAGE}.deb"
    run(["dpkg-deb", "--root-owner-group", "-b", str(pkg), str(out)])
    return out


def add_dlib(ctx: Ctx, folder: Path, source: Path, pkg: Path) -> None:
    """dlib built from its source (some minutes) and put next to Howdy, so Ubuntu's Python stays clean."""
    with tarfile.open(source) as tar:
        tar.extractall(folder, filter="data")
    site = folder / "site"
    ctx.sys.proc.run([PYTHON, "-I", "-m", "pip", "--isolated", "install", "--no-deps", "--no-index", "--no-build-isolation",
                      "--no-cache-dir", "--break-system-packages", "--target", str(site), str(folder / DLIB)],
                     env={"CMAKE_BUILD_PARALLEL_LEVEL": str(os.cpu_count() or 2)})
    shutil.copytree(site / "dlib", pkg / HOWDY / "dlib", ignore=shutil.ignore_patterns("__pycache__"))
    built = list(site.glob("_dlib_pybind11*.so"))
    if not built:
        raise KinobuError(E_FILE, "dlib was built without its library")
    for library in built:
        shutil.copy2(library, pkg / HOWDY / library.name)


def add_kinobus(ctx: Ctx, pkg: Path) -> None:
    """Who may ask the camera, the permission to change a face, the settings and the package's own papers."""
    major, minor = python_series().split(".")
    texts = {path.stem: json.loads(path.read_text(encoding="utf-8"))["iris"] for path in sorted((files_dir() / "i18n").glob("*.json"))}
    write(pkg / "usr/lib/kinobu-face/gate", render("face/face-gate"))
    write(pkg / "usr/lib/kinobu-face/camera.py", Path(camera.__file__).read_text(encoding="utf-8"))
    write(pkg / "usr/share/pam-configs/kinobu-face", render("face/pam-config"))
    write(pkg / "usr/share/polkit-1/actions/os.kinobu.face.policy",
          render("face/os.kinobu.face.policy", COMMAND=ctx.paths.command(PACKAGE), DESCRIPTION=in_languages("description", texts, "policy_what"),
                 MESSAGE=in_languages("message", texts, "policy_why")))
    config = (pkg / CONFIG).read_text(encoding="utf-8")
    for key, value in SETTINGS.items():
        config, found = re.subn(rf"^{key} = .*$", f"{key} = {value}", config, flags=re.M)
        if found != 1:
            raise KinobuError(E_FILE, f"Howdy's settings have no {key}")
    write(pkg / CONFIG, config)
    (pkg / "etc/howdy/models").mkdir(exist_ok=True)
    for language, of in texts.items():
        write(pkg / f"usr/share/locale/{language}/LC_MESSAGES/howdy.mo", catalogue_file({said: of[key] for said, key in MESSAGES.items()}))
    size = sum(p.stat().st_size for p in pkg.rglob("*") if p.is_file()) // 1024
    write(pkg / "DEBIAN/control", render("face/control", VERSION=version(), REPOSITORY=REPOSITORY, SIZE=size,
                                         PYTHON=python_series(), NEXT_PYTHON=f"{major}.{int(minor) + 1}"))
    write(pkg / "DEBIAN/conffiles", f"/{CONFIG}\n")
    for script in ("postinst", "prerm", "postrm"):
        write(pkg / "DEBIAN" / script, render(f"face/{script}"))


def in_languages(tag: str, texts: dict[str, dict[str, str]], key: str) -> str:
    """One text of the window that asks for the password, in every language: English is the one without a name."""
    names = {"en": "", **{language: f' xml:lang="{language}"' for language in texts if language != "en"}}
    return "\n".join(f"    <{tag}{name}>{escape(texts[language][key])}</{tag}>" for language, name in names.items())


def catalogue_file(texts: dict[str, str]) -> bytes:
    """Translations in the form gettext reads (a .mo file)."""
    pairs = sorted((k.encode(), v.encode()) for k, v in {"": "Content-Type: text/plain; charset=UTF-8\n", **texts}.items())
    count, start = len(pairs), 28
    offset, tables, data = start + count * 16, [], b""
    for side in (0, 1):
        for pair in pairs:
            tables += [len(pair[side]), offset + len(data)]
            data += pair[side] + b"\0"
    return struct.pack(f"<7I{len(tables)}I", 0x950412DE, 0, count, start, start + count * 8, 0, offset, *tables) + data


def write(path: Path, data: str | bytes) -> None:
    """A file of the package, with its folder."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data.encode() if isinstance(data, str) else data)


def seal(pkg: Path) -> None:
    """The permissions, whatever the user's umask, and the list of sums. In the folder of the faces one can ask for
    a name, not list it."""
    runs = {pkg / "usr/bin/howdy", pkg / "usr/lib/kinobu-face/gate", *(pkg / "DEBIAN").glob("p*")}
    sums = []
    for path in [pkg, *sorted(pkg.rglob("*"))]:
        if path.is_symlink():
            continue
        path.chmod(0o755 if path.is_dir() or path in runs else 0o644)
        name = str(path.relative_to(pkg))
        if path.is_file() and not name.startswith("DEBIAN/") and name != CONFIG:
            sums.append(f"{hashlib.md5(path.read_bytes()).hexdigest()}  {name}\n")
    (pkg / "etc/howdy/models").chmod(0o711)
    write(pkg / "DEBIAN/md5sums", "".join(sums))
    (pkg / "DEBIAN/md5sums").chmod(0o644)
