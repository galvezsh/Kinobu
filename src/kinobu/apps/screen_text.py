"""The text in a picture (Super+Shift+T): Kinobu's GNOME extension marks a piece of the screen and gives it here, a PNG by
the input; what it says goes back as JSON, {"kind": "text" | "qr" | "none" | "missing", "text": "…"}. Nothing is written on
the disk nor in a log, and nothing leaves the computer. How it was chosen: specs/from-omarchy/plan.md."""

import csv
import io
import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, GLib  # noqa: E402

MODEL = "Latin"                     # one model for every language in Latin letters (tesseract-ocr-script-latn)
WHOLE, BLOCK = 3, 6                 # how Tesseract looks at it: a whole page, or one block of text
SMALL = 600_000                     # points: up to here it is read at twice its size
SURE, LEAST = 85, 50                # out of 100: from SURE on the first reading is enough; under LEAST there is no text
ALMOST_WHITE = 215                  # out of 255: a film's subtitles
LONGEST = 15                        # seconds for all of it

Reading = tuple[float, str]         # how sure (0 to 100), and the text


class Missing(Exception):
    """Tesseract or its model is not on this computer."""


def picture(png: bytes) -> GdkPixbuf.Pixbuf:
    """The picture in memory."""
    loader = GdkPixbuf.PixbufLoader()
    loader.write(png)
    loader.close()
    return loader.get_pixbuf()


def grey(image: GdkPixbuf.Pixbuf) -> bytes:
    """Its points in greys, one byte each: the green of each one is near enough."""
    step, row, data = image.get_n_channels(), image.get_rowstride(), image.read_pixel_bytes().get_data()
    end = image.get_width() * step
    return b"".join(data[y * row + 1:y * row + end:step] for y in range(image.get_height()))


def pgm(image: GdkPixbuf.Pixbuf, points: bytes) -> bytes:
    """The simplest format that Tesseract reads."""
    return f"P5 {image.get_width()} {image.get_height()} 255\n".encode() + points


def as_it_is(image: GdkPixbuf.Pixbuf) -> bytes:
    """The picture in greys."""
    return pgm(image, grey(image))


def twice(image: GdkPixbuf.Pixbuf) -> bytes:
    """In greys and at twice its size: what small letters need."""
    big = image.scale_simple(image.get_width() * 2, image.get_height() * 2, GdkPixbuf.InterpType.BILINEAR)
    return as_it_is(big)


def light_only(image: GdkPixbuf.Pixbuf) -> bytes:
    """Only its almost white points, as black on white: subtitles over a film."""
    return pgm(image, grey(image).translate(bytes(0 if value >= ALMOST_WHITE else 255 for value in range(256))))


def codes(image: GdkPixbuf.Pixbuf) -> str:
    """What its QR codes say, one on each line."""
    try:
        import zbar
    except ImportError:
        return ""
    scanner = zbar.ImageScanner()
    scanner.parse_config("disable")
    scanner.parse_config("qrcode.enable")
    found = zbar.Image(image.get_width(), image.get_height(), "Y800", grey(image))
    scanner.scan(found)
    return "\n".join(code.data for code in found)


def tesseract(points: bytes, way: int, until: float) -> Reading:
    """One reading. How sure it is counts every word by its letters, the doubtful ones too. (0, "") when it takes too long."""
    try:
        done = subprocess.run(["tesseract", "-", "-", "-l", MODEL, "--psm", str(way), "tsv"], input=points, capture_output=True,
                              check=False, env={**os.environ, "OMP_THREAD_LIMIT": "1"}, timeout=max(0.0, until - time.monotonic()))
    except subprocess.TimeoutExpired:
        return 0.0, ""
    if done.returncode and b"load any languages" in done.stderr:
        raise Missing
    lines: dict[tuple[str, str, str], list[str]] = {}
    sure, letters = 0.0, 0
    for row in csv.DictReader(io.StringIO(done.stdout.decode(errors="replace")), delimiter="\t", quoting=csv.QUOTE_NONE):
        word = (row["text"] or "").strip()
        if row["level"] == "5" and word:
            lines.setdefault((row["block_num"], row["par_num"], row["line_num"]), []).append(word)
            sure += float(row["conf"]) * len(word)
            letters += len(word)
    return sure / letters if letters else 0.0, "\n".join(map(" ".join, lines.values()))


def text(image: GdkPixbuf.Pixbuf) -> str:
    """The text in the picture, "" when there is none. Read once more, in other ways, when the first is not sure."""
    if not shutil.which("tesseract"):
        raise Missing
    until = time.monotonic() + LONGEST
    small = image.get_width() * image.get_height() <= SMALL
    best = tesseract(twice(image), BLOCK, until) if small else tesseract(as_it_is(image), WHOLE, until)
    if best[0] < SURE:
        ways = [(light_only(image), BLOCK), *([(as_it_is(image), WHOLE)] if small else [])]
        with ThreadPoolExecutor() as pool:
            others = list(pool.map(lambda way: tesseract(*way, until), ways))
        best = max([best, *others], key=lambda reading: reading[0])
    return best[1] if best[0] >= LEAST else ""


def read(png: bytes) -> dict[str, str]:
    """What the picture says, a QR code before the text."""
    try:
        image = picture(png)
    except GLib.Error:
        return {"kind": "none", "text": ""}
    if code := codes(image):
        return {"kind": "qr", "text": code}
    try:
        words = text(image)
    except Missing:
        return {"kind": "missing", "text": ""}
    return {"kind": "text" if words else "none", "text": words}


def main(_argv: list[str]) -> int:
    """The picture by the input, the answer by the output."""
    print(json.dumps(read(sys.stdin.buffer.read())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
