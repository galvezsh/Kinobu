"""A picture opened in a program of its own (`run.py picture WIDEST`): one made to take all of the memory, or never to end, takes only this
one with it, which `documents.said` puts down. It comes by the input and goes out as a JPEG; what is no picture, as nothing."""

import sys

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, GLib  # noqa: E402


def smaller(path: str, widest: int) -> bytes:
    """Turned as it was taken (a telephone writes it as it held it), and no larger than that."""
    image = GdkPixbuf.Pixbuf.new_from_file(path).apply_embedded_orientation()
    width, height = image.get_width(), image.get_height()
    part = widest / max(width, height)
    if part < 1:
        width, height = max(1, round(width * part)), max(1, round(height * part))
        image = image.scale_simple(width, height, GdkPixbuf.InterpType.BILINEAR)
    if image.get_has_alpha():                  # JPEG has none: over white, as paper
        paper = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, width, height)
        paper.fill(0xffffffff)
        image.composite(paper, 0, 0, width, height, 0, 0, 1, 1, GdkPixbuf.InterpType.NEAREST, 255)
        image = paper
    return bytes(image.save_to_bufferv("jpeg", ["quality"], ["85"])[1])


def main(args: list[str]) -> int:
    """1 if it cannot be read."""
    try:
        sys.stdout.buffer.write(smaller("/dev/stdin", int(args[0])))
    except GLib.Error as error:
        print(error.message, file=sys.stderr)
        return 1
    return 0
