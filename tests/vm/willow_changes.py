"""Willow's changes to files (willow/file_changes.py) in the test VM: with GNOME's real trash, a disk of its own and one with
no trash. Usage: willow.sh changes (see it)"""

import os
import shutil
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, os.path.expanduser("~/kinobu/src"))
import willow_door  # noqa: E402
from willow_door import ok  # noqa: E402

from kinobu.willow import file_changes, files, tools  # noqa: E402
from kinobu.willow.desk import Desk  # noqa: E402

PLACE, DISK = Path.home() / "Documentos" / "prueba de Willow", Path("/media/otro")


def main() -> int:
    """All of it, and its folders taken away."""
    desk = Desk(lambda _plan, _cancelled: "yes", (*files.TOOLS, *file_changes.TOOLS, *tools.TOOLS))

    def call(tool: str, /, **inputs: object) -> str:
        """What the model would be told."""
        return desk.answer(tool, inputs, threading.Event()).text

    def tree() -> dict:
        """All that there is in both, the trash aside."""
        return {str(path): path.read_text() if path.is_file() else None for top in (PLACE, DISK) for path in sorted(top.rglob("*"))
                if ".Trash" not in str(path)}

    shutil.rmtree(PLACE, ignore_errors=True)
    for path in (PLACE / "a ñ.txt", PLACE / "viaje/b.txt", PLACE / "viaje/dentro/c.txt", DISK / "d.txt"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(path.name)
    before = tree()
    for what, inputs, gone in (
            ("a file and a folder in the trash", {"do": "trash", "paths": [str(PLACE / "a ñ.txt"), str(PLACE / "viaje")]}, PLACE / "viaje"),
            ("in the trash of another disk", {"do": "trash", "paths": [str(DISK / "d.txt")]}, DISK / "d.txt"),
            ("to another disk, with its folders", {"do": "move", "paths": [str(PLACE / "a ñ.txt"), str(PLACE / "viaje")], "to": str(DISK / "nueva")}, PLACE / "viaje"),
            ("renamed", {"do": "rename", "paths": [str(PLACE / "viaje")], "to": "otro viaje"}, PLACE / "viaje")):
        said = call("files_change", **inputs)
        ok(what, not gone.exists() and " of " in said, said)
        said = call("undo")
        ok(f"{what}: undone", tree() == before, (said, tree()))
    info = Path.home() / ".local/share/Trash/info"
    ok("the trash has nothing left of it", not any("viaje" in one.name or "a%20" in one.name for one in info.iterdir()), list(info.iterdir()))

    alone = Path("/media/sin/e.txt")
    alone.write_text("e")
    said = call("files_change", do="trash", paths=[str(alone)])
    ok("a disk with no trash: nothing deleted", alone.exists() and "has no trash" in said, said)
    said = call("note_new", title="Prueba de Willow", text="pan")
    note = Path.home() / "Documentos/Prueba de Willow.txt"
    ok("a note", note.read_text() == "pan\n", said)
    call("undo")
    ok("and in the trash", not note.exists())
    shutil.rmtree(PLACE)
    print("All of it passed" if not willow_door.failed else f"{willow_door.failed} failed")
    return bool(willow_door.failed)


if __name__ == "__main__":
    sys.exit(main())
