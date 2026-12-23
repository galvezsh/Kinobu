"""What a file says, for Willow: text, PDF, Word, Excel, LibreOffice; a picture or a scanned PDF, as a picture to look at.
Files are not trusted: each one is opened only as far as it is needed, and none may grow without end."""

import re
import subprocess
import threading
import zipfile
import zlib
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from xml.parsers import expat

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, Gio, GLib  # noqa: E402

from kinobu.willow import process  # noqa: E402
from kinobu.willow.tools import Refused  # noqa: E402

MOST = 20_000                                  # characters of one file for the model
OPENED = 50_000_000                            # bytes that a compressed document may take once opened
WIDEST = 1568                                  # px of a picture's long side: more is thrown away by the model
LARGEST = 200_000_000                          # px of a picture that is opened at all
PAGES = 3                                      # of a PDF with no text in it, that are looked at
SECONDS = 20                                   # for the programs that open a PDF
OFFICE = (".docx", ".docm", ".pptx", ".pptm", ".xlsx", ".xlsm", ".odt", ".ods", ".odp", ".ott")
BROKEN = "That file cannot be read: it is damaged, or it has a password."


@dataclass(frozen=True)
class Document:
    """What is in a file, and whether there is more."""

    text: str = ""
    more: bool = False
    pictures: tuple[bytes, ...] = ()


# --- Pictures ------------------------------------------------------------------------------------------
def picture(path: str) -> bytes:
    """A picture's file as a JPEG that is no larger than the model sees."""
    try:
        _kind, width, height = GdkPixbuf.Pixbuf.get_file_info(path)
        if width * height > LARGEST:
            raise Refused("That picture is too large to be opened.")
        wide = min(1, WIDEST / max(width, height, 1))
        image = GdkPixbuf.Pixbuf.new_from_file_at_size(path, max(1, round(width * wide)), max(1, round(height * wide)))
        if image.get_has_alpha():              # JPEG has none: over white, as paper
            paper = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, image.get_width(), image.get_height())
            paper.fill(0xffffffff)
            image.composite(paper, 0, 0, image.get_width(), image.get_height(), 0, 0, 1, 1, GdkPixbuf.InterpType.NEAREST, 255)
            image = paper
        return bytes(image.save_to_bufferv("jpeg", ["quality"], ["85"])[1])
    except GLib.Error as error:
        # Never the error's own words: they may be of the file, and they would come out of its marks
        raise Refused("That picture cannot be read: it is broken, or of a kind that is not known here.") from error


# --- PDF -----------------------------------------------------------------------------------------------
def said(argv: tuple[str, ...], path: Path, most: int) -> bytes:
    """What a program says of a file, which it gets by its input: its name is not to be seen in the list of processes."""
    with path.open("rb") as file, process.start(argv, stdin=file, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as program:
        late = threading.Timer(SECONDS, program.kill)
        late.start()
        try:
            return program.stdout.read(most) if program.stdout else b""
        finally:
            late.cancel()
            program.kill()                     # it may have more to say


def pdf(path: Path, most: int) -> Document:
    """Its text; with none, its first pages as pictures."""
    try:
        text = tidy(said(("pdftotext", "-enc", "UTF-8", "-", "-"), path, most * 4).decode(errors="replace"))
        if len(re.findall(r"\w", text)) > 20:
            return Document(text[:most], len(text) > most)
        pages = []
        for page in range(1, PAGES + 1):
            image = said(("pdftoppm", "-jpeg", "-scale-to", str(WIDEST), "-singlefile", "-f", str(page), "-"), path, OPENED)
            if not image:
                break
            pages.append(image)
    except FileNotFoundError as error:
        raise Refused("PDF files cannot be read on this computer: poppler-utils is missing.") from error
    if not pages:
        raise Refused(BROKEN)
    return Document(text, pictures=tuple(pages))


# --- Word, Excel, LibreOffice -------------------------------------------------------------------------------
def tidy(text: str) -> str:
    """Without the holes that an empty table leaves."""
    text = re.sub(r"[ \t\f\v\r]+(?=\n|$)", "", re.sub(r" *\t *", "\t", text.replace("\f", "\n")))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


class Words:
    """The words of a text document or a presentation, from its XML. `takes`: where they are."""

    SKIPPED = ("tracked-changes", "rPh")       # what was deleted; how a word sounds

    def __init__(self, takes: tuple[str, ...], most: int):
        """Nothing yet."""
        self.takes, self.most, self.text, self.size = takes, most, [], 0
        self.path: list[str] = []
        self.inside = self.hidden = self.cells = 0

    def add(self, text: str) -> None:
        """One more piece."""
        self.text.append(text)
        self.size += len(text)

    def full(self) -> bool:
        """There is enough."""
        return self.size > self.most

    def start(self, tag: str, attrs: dict) -> None:
        """A piece begins."""
        self.path.append(tag)
        self.inside += tag in self.takes
        self.hidden += tag in self.SKIPPED
        self.cells += tag in ("tc", "table-cell")
        if self.hidden:
            return
        if tag == "tab" and "tabs" not in self.path[-2:]:     # in Word, "tabs" only says where they stop
            self.add("\t")
        elif tag in ("br", "line-break"):
            self.add("\n")
        elif tag == "s" and self.inside:       # LibreOffice: several spaces together
            self.add(" " * min(50, int(attrs.get("c", 1))))

    def chars(self, text: str) -> None:
        """Words."""
        if self.inside and not self.hidden:
            self.add(text)

    def end(self, tag: str) -> None:
        """A piece ends: a paragraph, a cell, a row."""
        self.path.pop()
        self.inside -= tag in self.takes
        self.hidden -= tag in self.SKIPPED
        self.cells -= tag in ("tc", "table-cell")
        if self.hidden:
            return
        if tag in ("p", "h"):
            self.add(" " if self.cells else "\n")
        elif tag in ("tc", "table-cell"):
            self.add("\t")
        elif tag in ("tr", "table-row"):
            self.add("\n")


class Shared:
    """Excel's list of texts, which the cells name by their place."""

    def __init__(self):
        """Empty."""
        self.all: list[str] = []
        self.one, self.inside, self.hidden = "", False, False

    def full(self) -> bool:
        """It is needed whole."""
        return False

    def start(self, tag: str, _attrs: dict) -> None:
        """A text begins."""
        if tag == "si":
            self.one = ""
        self.hidden = self.hidden or tag == "rPh"
        self.inside = tag == "t"

    def chars(self, text: str) -> None:
        """Its words."""
        if self.inside and not self.hidden:
            self.one += text

    def end(self, tag: str) -> None:
        """It ends."""
        self.inside = False
        if tag == "rPh":
            self.hidden = False
        if tag == "si":
            self.all.append(self.one)


class Styles:
    """Which of Excel's styles show a number as a date."""

    def __init__(self):
        """Those that every Excel has."""
        self.formats = {number: number in (*range(14, 23), *range(45, 48)) for number in range(164)}
        self.dates: list[bool] = []
        self.cells = False

    def full(self) -> bool:
        """It is short."""
        return False

    def start(self, tag: str, attrs: dict) -> None:
        """A format of the file's own, or a style that uses one."""
        if tag == "numFmt":
            code = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", attrs.get("formatCode", ""))
            self.formats[int(attrs["numFmtId"])] = code.lower() not in ("general", "standard") and bool(re.search("[ymdhs]", code, re.I))
        elif tag == "cellXfs":
            self.cells = True
        elif tag == "xf" and self.cells:
            self.dates.append(self.formats.get(int(attrs.get("numFmtId", 0)), False))

    def chars(self, _text: str) -> None:
        """None here."""

    def end(self, tag: str) -> None:
        """The list ends."""
        if tag == "cellXfs":
            self.cells = False


class Sheet(Words):
    """The cells of one of Excel's sheets, a line for each row."""

    def __init__(self, shared: list[str], dates: list[bool], most: int):
        """With the file's texts and its styles."""
        super().__init__(("v", "t"), most)
        self.shared, self.dates = shared, dates
        self.cell, self.value, self.column = {}, "", 0

    def start(self, tag: str, attrs: dict) -> None:
        """A row, or a cell: the ones that are empty are not in the file."""
        if tag == "row":
            self.column = 0
        elif tag == "c":
            self.cell, self.value = attrs, ""
            letters = re.match("[A-Z]{1,3}", attrs.get("r", ""))
            place = 0
            for letter in letters[0] if letters else "":
                place = place * 26 + ord(letter) - 64
            self.add("\t" * min(30, max(0, place - self.column - 1)))
            self.column = place or self.column + 1
        self.inside += tag in self.takes
        self.hidden += tag in self.SKIPPED

    def chars(self, text: str) -> None:
        """Of the cell."""
        if self.inside and not self.hidden:
            self.value += text

    def end(self, tag: str) -> None:
        """The cell as it is seen."""
        self.inside -= tag in self.takes
        self.hidden -= tag in self.SKIPPED
        if tag == "c":
            self.add(self.shown() + "\t")
        elif tag == "row":
            self.add("\n")

    def shown(self) -> str:
        """Its text, its number or its date."""
        kind, style = self.cell.get("t", "n"), int(self.cell.get("s", 0))
        if not self.value:
            return ""
        if kind == "s":
            return self.shared[int(self.value)]
        if kind != "n" or not (style < len(self.dates) and self.dates[style]):
            return self.value
        days = float(self.value)
        when = datetime(1899, 12, 30) + timedelta(seconds=round(days * 86400))
        return f"{when:%H:%M}" if days < 1 else f"{when:%Y-%m-%d}" if days == int(days) else f"{when:%Y-%m-%d %H:%M}"


def parse(archive: zipfile.ZipFile, name: str, reader: Words | Shared | Styles, left: list[int]) -> None:
    """Gives one of the document's files to who reads it, until that one has enough. `left`: what may still be opened."""
    def declared(*_args: object) -> None:
        """No document of these has it, and it is how one grows without end."""
        raise Refused(BROKEN)
    parser = expat.ParserCreate()
    parser.buffer_text = True
    parser.StartDoctypeDeclHandler = declared
    parser.StartElementHandler = lambda tag, attrs: reader.start(
        tag.rpartition(":")[2], {key.rpartition(":")[2]: value for key, value in attrs.items()})
    parser.EndElementHandler = lambda tag: reader.end(tag.rpartition(":")[2])
    parser.CharacterDataHandler = reader.chars
    with archive.open(name) as file:
        while not reader.full() and (piece := file.read(1 << 16)):
            left[0] -= len(piece)
            if left[0] < 0:
                raise Refused("That file is too large once it is opened, so it was not read.")
            parser.Parse(piece)


def numbered(archive: zipfile.ZipFile, pattern: str) -> list[str]:
    """The files of a document that are called so, in the order of their number."""
    found = [(int(match[1]), name) for name in archive.namelist() if (match := re.fullmatch(pattern, name))]
    return [name for _number, name in sorted(found)]


def sheets(archive: zipfile.ZipFile, left: list[int], most: int) -> Iterator[Words]:
    """Excel's, one after another."""
    shared, styles = Shared(), Styles()
    for name, reader in (("xl/sharedStrings.xml", shared), ("xl/styles.xml", styles)):
        if name in archive.namelist():
            parse(archive, name, reader, left)
    for name in numbered(archive, r"xl/worksheets/sheet(\d+)\.xml"):
        sheet = Sheet(shared.all, styles.dates, most)
        parse(archive, name, sheet, left)
        yield sheet


def office(path: Path, most: int) -> Document:
    """A document of Word, Excel, PowerPoint or LibreOffice, which is a folder of XML in a zip."""
    left, text = [OPENED], ""

    def words(name: str, takes: tuple[str, ...]) -> Words:
        """One of its files."""
        reader = Words(takes, most)
        parse(archive, name, reader, left)
        return reader
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            if "word/document.xml" in names:
                pieces: Iterator[Words] = iter((words("word/document.xml", ("t",)),))
            elif "content.xml" in names:
                pieces = iter((words("content.xml", ("p", "h")),))
            elif "xl/workbook.xml" in names:
                pieces = sheets(archive, left, most)
            else:
                pieces = (words(name, ("t",)) for name in numbered(archive, r"ppt/slides/slide(\d+)\.xml"))
            for piece in pieces:
                text += "".join(piece.text) + "\n\n"
                if len(text) > most:
                    break
    except (OSError, zipfile.BadZipFile, zlib.error, expat.ExpatError, KeyError, IndexError, RuntimeError, NotImplementedError,
            EOFError, ValueError, OverflowError) as error:
        raise Refused(BROKEN) from error
    text = tidy(text)
    return Document(text[:most], len(text) > most)


# --- Any file --------------------------------------------------------------------------------------------
def plain_text(path: Path, most: int) -> Document:
    """Text as it is, whatever its letters were written in. `Refused` if it is not text."""
    with path.open("rb") as file:
        raw = file.read(most * 4 + 4)
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16", errors="replace")
    elif b"\0" in raw:
        raise Refused("That file is not text, nor a document or a picture that can be read.")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError as error:    # cut in the middle of a letter, or of an old Windows
            cut = len(raw) == most * 4 + 4 and error.start > len(raw) - 4
            text = raw.decode(errors="ignore") if cut else raw.decode("cp1252", errors="replace")
    return Document(text[:most], len(text) > most)


def content(path: Path, most: int = MOST) -> Document:
    """What is in a file. `Refused`, with its why, if it cannot be read."""
    try:
        kind = Gio.File.new_for_path(str(path)).query_info("standard::content-type", 0, None).get_content_type() or ""
        read: Callable[[Path, int], Document]
        if path.suffix.lower() in OFFICE:
            read = office
        elif Gio.content_type_is_a(kind, "application/pdf"):
            read = pdf
        elif kind.startswith("image/"):
            return Document(pictures=(picture(str(path)),))
        elif kind.startswith(("video/", "audio/")):
            raise Refused("That file is a video or a sound: it cannot be read.")
        elif path.suffix.lower() in (".doc", ".xls", ".ppt"):
            raise Refused("That file is of an Office of before 2007, which cannot be read: opened in LibreOffice and saved again, it can.")
        else:
            read = plain_text
        return read(path, most)
    except PermissionError as error:
        raise Refused("There is no permission to read that file.") from error
    except (OSError, GLib.Error) as error:
        raise Refused(f"That file cannot be read{f': {error.strerror}' if isinstance(error, OSError) and error.strerror else ''}.") from error
