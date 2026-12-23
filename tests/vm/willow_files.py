"""Willow's tools for files (willow/files.py) in the test VM, with GNOME's real index and over files made here.
Usage: willow.sh files (see it)"""

import os
import shutil
import sys
import threading
import time
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, os.path.expanduser("~/kinobu/src"))
import cairo  # noqa: E402
import willow_door  # noqa: E402
from willow_door import ok, soon  # noqa: E402

from kinobu.willow import files, tools  # noqa: E402
from kinobu.willow.desk import Desk  # noqa: E402

HOME = Path.home()
PLACE = HOME / "Documentos" / "prueba de Willow"


def main() -> int:
    """All of it, and its folder taken away."""
    desk = Desk(lambda _plan, _cancelled: "yes", (*files.TOOLS, *tools.TOOLS))

    def call(tool: str, /, **inputs: str) -> str:
        """What the model would be told."""
        return desk.answer(tool, inputs, threading.Event()).text

    shutil.rmtree(PLACE, ignore_errors=True)
    (PLACE / "casa").mkdir(parents=True)
    paper = cairo.PDFSurface(str(PLACE / "casa" / "recibo-10.pdf"), 595, 842)
    page = cairo.Context(paper)
    page.move_to(50, 100)
    page.show_text("Factura de la electricidad, octubre: 61,40 euros")
    paper.finish()
    (PLACE / "casa" / "apuntes.txt").write_text("El ñandú come berenjenas a medianoche.\n")
    (PLACE / "casa" / "prod.env").write_text("berenjenas=secreto\n")
    with zipfile.ZipFile(PLACE / "alquiler.docx", "w") as archive:
        archive.writestr("word/document.xml", '<w:p xmlns:w="w"><w:t>La fianza son dos berenjenas.</w:t></w:p>')

    ok("found by what it says, soon", soon(lambda: "recibo-10.pdf" in call("files_find", words="factura electricidad octubre"), 20),
       call("files_find", words="factura electricidad octubre"))
    said = call("files_find", words="berenjena")
    ok("with the start of a word, in text and in Word; never a secret one", "apuntes.txt" in said and "alquiler.docx" in said and "prod.env" not in said, said)
    ok("half in the name and half inside", "recibo-10.pdf" in call("files_find", words="recibo electricidad"))
    ok("in its folder and by its kind", "1 found" in call("files_find", kind="pdf", folder=str(PLACE)), call("files_find", kind="pdf", folder=str(PLACE)))
    ok("today", "apuntes.txt" in call("files_find", since=time.strftime("%Y-%m-%d"), folder=str(PLACE)))
    for name, words in (("casa/recibo-10.pdf", "61,40 euros"), ("casa/apuntes.txt", "ñandú"), ("alquiler.docx", "fianza")):
        ok(f"read: {name}", words in call("file_read", path=str(PLACE / name)), call("file_read", path=str(PLACE / name)))
    start = time.monotonic()
    found = call("files_find", words="factura")
    ok(f"the whole home in {time.monotonic() - start:.2f} s", "no time" not in found and time.monotonic() - start < 3, found[-200:])
    shutil.rmtree(PLACE)
    print("All of it passed" if not willow_door.failed else f"{willow_door.failed} failed")
    return bool(willow_door.failed)


if __name__ == "__main__":
    sys.exit(main())
