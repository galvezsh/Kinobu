"""What a file says, for Willow: text, PDF, Word, Excel, LibreOffice; a picture or a scanned PDF, as a picture to look at.
Files are not trusted: each one is opened only as far as it is needed, and none may grow without end."""

import lzma
import posixpath
import re
import subprocess
import threading
import time
import zipfile
import zlib
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from xml.parsers import expat

from gi.repository import Gio, GLib

from kinobu.willow import process
from kinobu.willow.tools import Refused

MOST = 20_000                                  # characters of one file for the model
OPENED = 50_000_000                            # bytes that a compressed document may take once opened
DEEPEST = 200                                  # tags one inside another; a real document has some twenty
CELL = 32_767                                  # characters of one of Excel's cells: it takes no more
WIDEST = 1568                                  # px of a picture's long side: more is thrown away by the model
PAGES = 3                                      # of a PDF with no text in it, that are looked at
SECONDS = 20                                   # for the programs that open a PDF or a picture
HEAVIEST = 2_000_000                           # kB of memory that one of them may take: a photograph of 200 megapixels, 1,200,000
OFFICE = (".docx", ".docm", ".pptx", ".pptm", ".xlsx", ".xlsm", ".odt", ".ods", ".odp", ".ott")
BROKEN = "That file cannot be read: it is damaged, or it has a password."


@dataclass(frozen=True)
class Document:
    """What is in a file, and whether there is more."""

    text: str = ""
    more: bool = False
    pictures: tuple[bytes, ...] = ()


# --- By a program apart: a picture, a PDF --------------------------------------------------------------
def memory(number: int) -> int:
    """What a program takes, in kB; 0 when it is gone."""
    try:
        return int(next((line.split()[1] for line in Path(f"/proc/{number}/status").read_text(encoding="utf-8").splitlines() if line.startswith("VmRSS")), 0))
    except OSError:
        return 0


def said(argv: tuple[str, ...], path: Path, most: int) -> bytes:
    """What a program says of a file, which it gets by its input: its name is not to be seen in the list of processes. A file that keeps
    it at work, or that makes it grow without end, is not read."""
    over, cut = threading.Event(), threading.Event()
    with path.open("rb") as file, process.start(argv, stdin=file, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as program:
        def watch() -> None:
            """Puts it down when it has to. Not by a limit of the system's: it would leave a report of a crash each time."""
            end = time.monotonic() + SECONDS
            while not over.wait(0.05):
                if time.monotonic() > end or memory(program.pid) > HEAVIEST:
                    cut.set()
                    break
            program.kill()                     # it may have more to say
        threading.Thread(target=watch, daemon=True).start()
        try:
            what = program.stdout.read(most) if program.stdout else b""
        finally:
            over.set()
            program.kill()
    if cut.is_set():
        raise Refused("That file takes too much time or memory to be opened, so it was not read.")
    return what


def picture(path: Path) -> bytes:
    """A picture's file as a JPEG that is no larger than the model sees (pictures.py)."""
    image = said(process.ours("picture", str(WIDEST)), path, OPENED)
    if not image:
        raise Refused("That picture cannot be read: it is broken, or of a kind that is not known here.")
    return image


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
    text = re.sub(" {50,}", " " * 49, text.replace("\f", "\n"))       # first: without it, the next one goes over a long run again and again
    text = "\n".join(line.rstrip(" \t\v\r") for line in re.sub(" *\t *", "\t", text).split("\n"))
    return re.sub("\n{3,}", "\n\n", text).strip()


class Words:
    """The words of a text document or a presentation, from its XML. `takes`: where they are."""

    SKIPPED = ("tracked-changes", "rPh", "moveFrom")          # what was deleted; how a word sounds; where a piece was before

    def __init__(self, takes: tuple[str, ...], most: int):
        """Nothing yet."""
        self.takes, self.most, self.text, self.size = takes, most, [], 0
        self.path: list[str] = []
        self.inside = self.hidden = self.cells = 0
        self.vanished = False                  # a piece of Word's that is not to be seen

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
        if tag == "vanish" and self.path[-3:] == ["r", "rPr", "vanish"]:
            self.vanished = attrs.get("val", "1") not in ("0", "false", "off")
        elif tag == "tab" and "tabs" not in self.path[-2:]:   # in Word, "tabs" only says where they stop
            self.add("\t")
        elif tag in ("br", "line-break"):
            self.add("\n")
        elif tag == "s" and self.inside:       # LibreOffice: several spaces together
            self.add(" " * min(50, int(attrs.get("c", 1))))

    def chars(self, text: str) -> None:
        """Words."""
        if self.inside and not self.hidden and not self.vanished:
            self.add(text)

    def end(self, tag: str) -> None:
        """A piece ends: a paragraph, a cell, a row."""
        self.path.pop()
        self.inside -= tag in self.takes
        self.hidden -= tag in self.SKIPPED
        self.cells -= tag in ("tc", "table-cell")
        self.vanished = self.vanished and tag != "r"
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
            self.one = (self.one + text)[:CELL]

    def end(self, tag: str) -> None:
        """It ends."""
        self.inside = False
        if tag == "rPh":
            self.hidden = False
        if tag == "si":
            self.all.append(self.one)


class Styles:
    """Which of Excel's styles show a number as a date, or as hours that are added up."""

    def __init__(self):
        """Those that every Excel has."""
        self.formats = {number: "length" if number == 46 else "date" if number in (*range(14, 23), 45, 47) else "" for number in range(164)}
        self.dates: list[str] = []
        self.cells = False

    def full(self) -> bool:
        """It is short."""
        return False

    def start(self, tag: str, attrs: dict) -> None:
        """A format of the file's own, or a style that uses one."""
        if tag == "numFmt":
            code = re.sub(r'"[^"]*"|\\.', "", attrs.get("formatCode", "")[:255].lower())        # Excel takes no more
            shown = re.sub(r"\[[^\]]*\]", "", code)
            self.formats[int(attrs["numFmtId"])] = "length" if re.search(r"\[(h+|m+|s+)\]", code) else \
                "date" if shown not in ("general", "standard") and re.search("[ymdhs]", shown) else ""
        elif tag == "cellXfs":
            self.cells = True
        elif tag == "xf" and self.cells:
            self.dates.append(self.formats.get(int(attrs.get("numFmtId", 0)), ""))

    def chars(self, _text: str) -> None:
        """None here."""

    def end(self, tag: str) -> None:
        """The list ends."""
        if tag == "cellXfs":
            self.cells = False


class Book:
    """Excel's sheets in the order in which they are seen, and the day from which it counts."""

    def __init__(self):
        """Nothing yet."""
        self.first = datetime(1899, 12, 30)
        self.sheets: list[tuple[str, str]] = []            # its name, and by which one its file is known in `files`
        self.files: dict[str, str] = {}

    def full(self) -> bool:
        """It is short."""
        return False

    def start(self, tag: str, attrs: dict) -> None:
        """A sheet, a file, or how it counts."""
        if tag == "workbookPr" and attrs.get("date1904") in ("1", "true"):         # the first Excel for Mac
            self.first = datetime(1904, 1, 1)
        elif tag == "sheet":
            self.sheets.append((attrs.get("name", "") + (" (a hidden sheet)" if attrs.get("state", "visible") != "visible" else ""), attrs.get("id", "")))
        elif tag == "Relationship":
            self.files[attrs.get("Id", "")] = posixpath.normpath(posixpath.join("/xl", attrs.get("Target", ""))).lstrip("/")

    def chars(self, _text: str) -> None:
        """None here."""

    def end(self, _tag: str) -> None:
        """Nothing to do."""


class Sheet(Words):
    """The cells of one of Excel's sheets, a line for each row."""

    def __init__(self, shared: list[str], dates: list[str], first: datetime, most: int):
        """With the file's texts, its styles and its first day."""
        super().__init__(("v", "t"), most)
        self.shared, self.dates, self.first = shared, dates, first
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
            self.value = (self.value + text)[:CELL]

    def end(self, tag: str) -> None:
        """The cell as it is seen."""
        self.inside -= tag in self.takes
        self.hidden -= tag in self.SKIPPED
        if tag == "c":
            self.add(self.shown() + "\t")
        elif tag == "row":
            self.add("\n")

    def shown(self) -> str:
        """Its text, its number, its date or its hours."""
        kind, style = self.cell.get("t", "n"), int(self.cell.get("s", 0))
        if not self.value:
            return ""
        if kind == "s":
            return self.shared[int(self.value)]
        how = self.dates[style] if style < len(self.dates) else ""
        if kind != "n" or not how:
            return self.value
        days = float(self.value)
        if how == "length":
            minutes, seconds = divmod(round(abs(days) * 86400), 60)
            return f"{'-' if days < 0 else ''}{minutes // 60}:{minutes % 60:02}" + (f":{seconds:02}" if seconds else "")
        when = self.first + timedelta(seconds=round(days * 86400))
        return f"{when:%H:%M}" if days < 1 else f"{when:%Y-%m-%d}" if days == int(days) else f"{when:%Y-%m-%d %H:%M}"


class Allowed:
    """How much of a document may still be opened, and until when."""

    def __init__(self, seconds: float):
        """From now on."""
        self.left, self.end = OPENED, time.monotonic() + seconds

    def take(self, number: int) -> None:
        """So many bytes more. `Refused` when it is over."""
        self.left -= number
        if self.left < 0 or time.monotonic() > self.end:
            raise Refused("That file is too large once it is opened, so it was not read.")


def parse(archive: zipfile.ZipFile, name: str, reader: Words | Shared | Styles | Book, allowed: Allowed) -> None:
    """Gives one of the document's files to who reads it, until that one has enough."""
    deep = 0

    def declared(*_args: object) -> None:
        """No document of these has it, and it is how one grows without end."""
        raise Refused(BROKEN)

    def start(tag: str, attrs: dict) -> None:
        """Without the names of who made the tags. One inside another without end is another way of growing."""
        nonlocal deep
        deep += 1
        if deep > DEEPEST:
            raise Refused(BROKEN)
        reader.start(tag.rpartition(":")[2], {key.rpartition(":")[2]: value for key, value in attrs.items()})

    def end(tag: str) -> None:
        """It is closed."""
        nonlocal deep
        deep -= 1
        reader.end(tag.rpartition(":")[2])
    parser = expat.ParserCreate()
    parser.buffer_text = True
    parser.StartDoctypeDeclHandler = declared
    parser.StartElementHandler, parser.EndElementHandler, parser.CharacterDataHandler = start, end, reader.chars
    with archive.open(name) as file:
        piece = b" "
        while piece and not reader.full():
            piece = file.read(1 << 16)
            allowed.take(len(piece))
            parser.Parse(piece, not piece)     # at its end, one that was cut is not taken for whole


def numbered(archive: zipfile.ZipFile, pattern: str) -> list[str]:
    """The files of a document that are called so, in the order of their number."""
    found = [(int(match[1]), name) for name in archive.namelist() if (match := re.fullmatch(pattern, name))]
    return [name for _number, name in sorted(found)]


def sheets(archive: zipfile.ZipFile, allowed: Allowed, most: int) -> Iterator[Words]:
    """Excel's, one after another, each with its name."""
    shared, styles, book, names = Shared(), Styles(), Book(), archive.namelist()
    for name, reader in (("xl/sharedStrings.xml", shared), ("xl/styles.xml", styles), ("xl/workbook.xml", book), ("xl/_rels/workbook.xml.rels", book)):
        if name in names:
            parse(archive, name, reader, allowed)
    called = [(title, book.files[one]) for title, one in book.sheets if book.files.get(one) in names]
    for title, name in called or [("", name) for name in numbered(archive, r"xl/worksheets/sheet(\d+)\.xml")]:
        sheet = Sheet(shared.all, styles.dates, book.first, most)
        if title:
            sheet.add(f"{title}:\n")
        parse(archive, name, sheet, allowed)
        yield sheet


def office(path: Path, most: int, seconds: float = SECONDS) -> Document:
    """A document of Word, Excel, PowerPoint or LibreOffice, which is a folder of XML in a zip."""
    allowed, text = Allowed(seconds), ""

    def words(name: str, takes: tuple[str, ...]) -> Words:
        """One of its files."""
        reader = Words(takes, most)
        parse(archive, name, reader, allowed)
        return reader
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            if "word/document.xml" in names:
                pieces: Iterator[Words] = iter((words("word/document.xml", ("t",)),))
            elif "content.xml" in names:
                pieces = iter((words("content.xml", ("p", "h")),))
            elif "xl/workbook.xml" in names:
                pieces = sheets(archive, allowed, most)
            else:
                pieces = (words(name, ("t",)) for name in numbered(archive, r"ppt/slides/slide(\d+)\.xml"))
            for piece in pieces:
                text += "".join(piece.text) + "\n\n"
                if len(text) > most:
                    break
    except (OSError, zipfile.BadZipFile, zlib.error, lzma.LZMAError, expat.ExpatError, LookupError, RuntimeError, NotImplementedError,
            EOFError, ValueError, OverflowError) as error:
        raise Refused(BROKEN) from error
    text = tidy(text)
    return Document(text[:most], len(text) > most)


# --- Any file --------------------------------------------------------------------------------------------
KEY = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY|^PuTTY-User-Key-File|^\s*PrivateKey\s*=", re.MULTILINE)      # SSH's, PGP's, PuTTY's, WireGuard's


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
    if KEY.search(text):                       # whatever it is called
        raise Refused("That file has a private key in it, so it is never read. Nothing was done.")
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
            return Document(pictures=(picture(path),))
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
