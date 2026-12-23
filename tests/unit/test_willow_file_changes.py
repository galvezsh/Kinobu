"""What Willow changes among the person's files: over a folder of the test's own and with a trash of its own, never the real ones."""

import os
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from gi.repository import Gio, GLib

from kinobu.willow import file_changes, files, settings, tools
from kinobu.willow.desk import Desk
from kinobu.willow.tools import ASK, DO


def error(code):
    """One of GNOME's."""
    return GLib.Error.new_literal(Gio.io_error_quark(), "mal", code)


class Base(unittest.TestCase):
    """A home of its own, and a person who says yes."""

    def setUp(self):
        """With some files."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.top = Path(folder.name).resolve()
        self.home, self.trash = self.top / "home", self.top / "Trash"
        for place in (self.home / "Documentos", self.home / "Descargas", self.trash / "files", self.trash / "info"):
            place.mkdir(parents=True)
        own = {"documents": "Documentos", "downloads": "Descargas"}
        self.patch(Path, "home", lambda: self.home)
        for module in (files, file_changes):
            self.patch(module, "own_folder", lambda name: str(self.home / own[name]) if name in own else None)
        self.patch(file_changes, "throw", self.throw)
        self.patch(file_changes, "trashes", lambda _path: [self.trash])
        self.cards, self.meanwhile = [], lambda: None
        self.desk = Desk(self.card, (*files.TOOLS, *file_changes.TOOLS, *tools.TOOLS))

    def throw(self, path):
        """The trash, as GNOME has it."""
        name = path.name
        while (self.trash / "files" / name).exists():
            name += ".2"
        (self.trash / "info" / f"{name}.trashinfo").write_text("x")
        path.rename(self.trash / "files" / name)

    def card(self, plan, _cancelled):
        """Yes, after whatever happens meanwhile."""
        self.cards.append(plan)
        self.meanwhile()
        return "yes"

    def patch(self, *args, **more):
        """For this test."""
        patch = mock.patch.object(*args, **more)
        patch.start()
        self.addCleanup(patch.stop)

    def put(self, *names):
        """Files whose text is their name."""
        for name in names:
            path = self.home / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name)
        return [str(self.home / name) for name in names]

    def tree(self):
        """All that there is, with what it says."""
        return {str(path.relative_to(self.home)): path.read_text() if path.is_file() else None for path in sorted(self.home.rglob("*"))}

    def call(self, tool, /, **args):
        """What the model would be told."""
        return self.desk.answer(tool, args, threading.Event()).text

    def change(self, do, paths, to=""):
        """files_change."""
        return self.call("files_change", do=do, paths=paths, **({"to": to} if to else {}))


class TestChange(Base):
    """files_change (AC19)."""

    def both_ways(self, do, paths, to=""):
        """Done, and undone: all of it as it was."""
        before = self.tree()
        said = self.change(do, paths, to)
        after = self.tree()
        self.assertNotEqual(before, after, said)
        self.assertIn("are back", self.call("undo"))
        self.assertEqual(self.tree(), before)
        self.assertEqual(list((self.trash / "info").iterdir()), [])
        return after

    def test_levels(self):
        """As the table says."""
        self.assertEqual({tool.name: (tool.level, tool.voice_yes) for tool in file_changes.TOOLS}, {"files_change": (ASK, True), "note_new": (DO, True)})

    def test_moved(self):
        """To a folder, with the card first."""
        paths = self.put("Descargas/a.jpg", "Descargas/b.jpg", "Descargas/c.txt")
        after = self.both_ways("move", paths[:2], "documents")
        self.assertEqual([name for name in after if "." in name], ["Descargas/c.txt", "Documentos/a.jpg", "Documentos/b.jpg"])
        plan = self.cards[0]
        self.assertEqual((plan.lines, plan.can_undo), ((f"→ {self.home}/Documentos", *((name, f"{self.home}/Descargas", "") for name in ("a.jpg", "b.jpg"))), True))
        self.assertIn("2", plan.say)

    def test_new_folder(self):
        """It is made, said on the card, and goes with the undo."""
        paths = self.put("Descargas/a.jpg")
        after = self.both_ways("move", paths, str(self.home / "Fotos/Viaje"))
        self.assertIn("Fotos/Viaje/a.jpg", after)
        self.assertIn("Fotos/Viaje", self.cards[0].lines[0])

    def test_renamed(self):
        """It keeps its ending; only a name, and one that can be."""
        paths = self.put("Descargas/a.tar.gz", "Descargas/b.txt")
        self.assertIn("Descargas/copia.tar.gz", self.both_ways("rename", paths[:1], "copia"))
        self.assertIn("Descargas/B2.TXT", self.both_ways("rename", paths[1:], "B2.TXT"))
        before = self.tree()
        for name in ("", "..", "x/y", "/tmp/x", ".oculto", "id_rsa", "a\nb", "ñ" * 200, "b.txt"):
            self.assertIn("Nothing was done", self.change("rename", paths[1:], name), name)
        self.assertIn("One at a time", self.change("rename", paths, "x"))
        self.assertEqual(self.tree(), before)

    def test_thrown(self):
        """To the trash, and back; the trash's note goes too."""
        paths = self.put("Descargas/a.deb", "Descargas/viejo/b.txt")
        after = self.both_ways("trash", [paths[0], str(self.home / "Descargas/viejo")])
        self.assertEqual([name for name in after if "." in name], [])

    def test_taken_name(self):
        """Never over something: " (2)", also between those of the same order, and the card says it."""
        paths = self.put("Descargas/a.jpg", "Descargas/otra/a.jpg", "Documentos/a.jpg", "Documentos/a (2).jpg")
        after = self.both_ways("move", paths[:2], "documents")
        self.assertEqual((after["Documentos/a.jpg"], after["Documentos/a (3).jpg"], after["Documentos/a (4).jpg"]),
                         ("Documentos/a.jpg", "Descargas/a.jpg", "Descargas/otra/a.jpg"))
        self.assertIn("a.jpg → a (4).jpg", self.cards[0].lines[2])
        self.meanwhile = lambda: self.put("Documentos/a (3).jpg")          # it was free when it was asked
        self.change("move", paths[:1], "documents")
        self.assertEqual((self.home / "Documentos/a (3).jpg").read_text(), "Documentos/a (3).jpg")
        self.assertIn("Documentos/a (4).jpg", self.tree())

    def test_once(self):
        """The same one twice, or one inside a folder that goes whole."""
        paths = self.put("Descargas/v/a.jpg")
        folder = str(self.home / "Descargas/v")
        self.both_ways("move", [paths[0], paths[0], folder, f"{folder}/"], "documents")
        self.assertEqual(self.cards[0].lines, (f"→ {self.home}/Documentos", ("v", f"{self.home}/Descargas", "")))

    def test_secrets(self):
        """They are not moved by themselves, nor written into; inside a folder, the card says how many."""
        paths = self.put(".env", "web/.env", "web/claves.pem", "web/.git/config", "web/index.html", "a.txt")
        before = self.tree()
        for path in paths[:4]:
            self.assertEqual(self.change("trash", [path]), files.NOWHERE)
        for to in (str(self.home / ".config/autostart"), str(self.home / ".ssh"), "/etc", "/etc/nueva", str(self.home / "x/.y/z"), str(self.top / "fuera"),
                   str(self.home / "Documentos/../../fuera"), "papeles"):
            said = self.change("move", paths[5:], to)
            self.assertTrue("Nothing was done" in said, (to, said))
        (self.home / "puerta").symlink_to("/etc")
        self.assertIn("Nothing was done", self.change("move", paths[5:], str(self.home / "puerta")))
        (self.home / "puerta").unlink()
        self.assertEqual((self.tree(), self.cards), (before, []))
        self.both_ways("trash", [str(self.home / "web")])
        self.assertIn("3", self.cards[0].lines[0][2])
        self.put("snap/firefox/common/perfil/logins.json", "snap/firefox/12/nota.txt")
        self.both_ways("trash", [str(self.home / "snap")])
        self.assertIn("1", self.cards[-1].lines[0][2])                     # a browser's profile

    def test_not_the_home(self):
        """Nor its own folders, nor one inside itself, nor where it already is."""
        self.put("Documentos/a/b.txt")
        before = self.tree()
        self.put("Datos/Docs/x.txt")
        own = file_changes.own_folder
        with mock.patch.object(file_changes, "own_folder", lambda name: str(self.home / "Datos/Docs") if name == "documents" else own(name)):
            self.assertIn("neither moved", self.change("trash", [str(self.home / "Datos")]))
        shutil.rmtree(self.home / "Datos")
        for path in (self.home, self.home / "Documentos"):
            self.assertIn("neither moved", self.change("trash", [str(path)]))
        self.assertIn("inside itself", self.change("move", [str(self.home / "Documentos/a")], str(self.home / "Documentos/a/c")))
        self.assertIn("already there", self.change("move", [str(self.home / "Documentos/a")], "documents"))
        self.assertIn("not a folder", self.change("move", [str(self.home / "Documentos/a")], str(self.home / "Documentos/a/b.txt")))
        for paths in ([], ["x"] * 501):
            self.assertIn("Nothing was done", self.change("trash", paths))
        self.assertEqual((self.tree(), self.cards), (before, []))

    def test_while_asked(self):
        """What changed or came after the card is not touched."""
        paths = self.put("Descargas/a.txt", "Descargas/b.txt", "Descargas/c.txt")

        def meanwhile():
            """Another program works."""
            Path(paths[0]).write_text("otra cosa")
            Path(paths[1]).unlink()
            self.put("Descargas/d.txt")
        self.meanwhile = meanwhile
        said = self.change("trash", paths)
        self.assertIn("1 of 3", said)
        self.assertIn("a.txt: it changed since\nb.txt: it is no longer there", said)
        self.assertEqual([name for name in self.tree() if "." in name], ["Descargas/a.txt", "Descargas/d.txt"])
        self.meanwhile = lambda: shutil.rmtree(self.home / "Descargas")
        self.assertIn("Nothing was done", self.change("trash", paths[:1]))
        self.assertEqual(len(self.desk.deeds), 1)

    def test_link_in_the_way(self):
        """The folder became a link to another place while it was asked."""
        paths = self.put("Descargas/a.txt", "Fotos/x")
        (self.top / "fuera").mkdir()

        def meanwhile():
            """Somebody tries."""
            shutil.rmtree(self.home / "Fotos")
            (self.home / "Fotos").symlink_to(self.top / "fuera")
        self.meanwhile = meanwhile
        self.assertIn("Nothing was done", self.change("move", paths[:1], str(self.home / "Fotos")))
        self.assertEqual(list((self.top / "fuera").iterdir()), [])

    def test_halfway(self):
        """One fails: the rest is done, it is said, and what was done can be undone."""
        paths = self.put("Descargas/a.txt", "Descargas/b.txt", "Descargas/c.txt")
        before, real = self.tree(), file_changes.moved

        def moved(path, to):
            """The second one cannot."""
            if path.name == "b.txt":
                raise file_changes.Not("there is no permission")
            real(path, to)
        with mock.patch.object(file_changes, "moved", moved):
            said = self.change("move", paths, "documents")
        self.assertIn("2 of 3", said)
        self.assertIn("b.txt: there is no permission", said)
        self.assertIn("2 of 2 are back", self.call("undo"))
        self.assertEqual(self.tree(), before)

    def test_where_it_goes_is_gone(self):
        """The folder went away while it was asked: that is what is said, not that the file is missing."""
        paths = self.put("Descargas/a.txt", "Fotos/x")
        self.meanwhile = lambda: shutil.rmtree(self.home / "Fotos")
        self.assertIn("a.txt: where it goes changed since", self.change("move", paths[:1], str(self.home / "Fotos")))
        self.assertTrue(Path(paths[0]).exists())

    def test_folder_half_made(self):
        """A new folder inside another new one that cannot be made: the first one does not stay behind."""
        paths, before = self.put("Descargas/a.txt"), self.tree()
        real = Path.mkdir

        def mkdir(path, *args, **more):
            """The disk fills up with the second one."""
            if path.name == "playa":
                raise OSError(28, "No space left on device")
            real(path, *args, **more)
        with mock.patch.object(Path, "mkdir", mkdir):
            self.assertIn("Nothing was moved", self.change("move", paths, str(self.home / "viajes/playa")))
        self.assertEqual(self.tree(), {**before, "Descargas/a.txt": "Descargas/a.txt"})

    def test_folder_no_longer_empty(self):
        """Nothing could be moved, and somebody has put something in the new folder meanwhile: it is said why, and theirs stays."""
        paths = self.put("Descargas/a.txt")

        def somebody(_path, to):
            """Puts it, and the move fails."""
            (to.parent / "theirs.txt").write_text("x")
            raise file_changes.Not("the disk is full")
        with mock.patch.object(file_changes, "moved", somebody):
            said = self.change("move", paths, str(self.home / "viajes"))
        self.assertIn("a.txt: the disk is full", said)
        self.assertIn("viajes/theirs.txt", self.tree())

    @unittest.skipIf(os.getuid() == 0, "root may write anywhere")
    def test_no_permission(self):
        """Said, nothing done, and the folder that was made for it goes."""
        paths = self.put("cerrada/a.txt")
        (self.home / "cerrada").chmod(0o500)
        self.addCleanup((self.home / "cerrada").chmod, 0o700)
        self.assertIn("there is no permission", self.change("move", paths, str(self.home / "nueva")))
        self.assertFalse((self.home / "nueva").exists())
        self.assertEqual(self.desk.deeds, [])

    def test_no_trash(self):
        """Nothing is deleted for good."""
        paths = self.put("a.txt")
        self.patch(file_changes, "throw", side_effect=error(Gio.IOErrorEnum.NOT_SUPPORTED))
        self.assertIn("has no trash", self.change("trash", paths))
        self.assertTrue(self.desk.outside)     # the name of the file was told
        self.assertTrue(Path(paths[0]).exists())

    def disk(self):
        """Another disk, a real one."""
        folder = tempfile.TemporaryDirectory(dir="/dev/shm")
        self.addCleanup(folder.cleanup)
        place = Path(folder.name).resolve()
        if place.stat().st_dev == self.home.stat().st_dev:
            self.skipTest("there is no other disk here")
        self.patch(files, "DISKS", (str(place),))
        return place

    def there(self, disk):
        """What is on it."""
        return sorted(str(path.relative_to(disk)) for path in disk.rglob("*"))

    def test_another_disk(self):
        """Folders and files, whole, with their day, and back."""
        paths, disk = self.put("viaje/a.txt", "viaje/b/c.txt", "foto.jpg"), self.disk()
        (self.home / "viaje/nada").mkdir()
        (self.home / "viaje/atajo").symlink_to(self.home / "foto.jpg")
        for path in paths:
            os.utime(path, (1e9, 1e9))
        (disk / "foto.jpg").write_text("another one")
        before = self.tree()
        self.assertIn("2 of 2 done", self.change("move", [str(self.home / "viaje"), paths[2]], str(disk)))
        self.assertEqual(self.there(disk), ["foto (2).jpg", "foto.jpg", "viaje", "viaje/a.txt", "viaje/atajo", "viaje/b", "viaje/b/c.txt", "viaje/nada"])
        self.assertEqual([name for name in self.tree() if not name.startswith("D")], [])
        self.assertEqual({(disk / name).stat().st_mtime for name in ("viaje/a.txt", "viaje/b/c.txt", "foto (2).jpg")}, {1e9})
        self.assertEqual(os.readlink(disk / "viaje/atajo"), str(self.home / "foto.jpg"))
        self.assertIn("2 of 2 are back", self.call("undo"))
        self.assertEqual((self.tree(), self.there(disk)), (before, ["foto.jpg"]))

    def test_written_first(self):
        """What goes to another disk is written there before it goes from here; if that disk does not keep it, it does not go."""
        paths, disk = self.put("viaje/a.txt", "foto.jpg"), self.disk()
        real, seen = file_changes.written, []

        def written(place):
            """The two of them are whole."""
            real(place)
            seen.append((place, self.there(disk), sorted(name for name in self.tree() if name[0] in "vf")))
        self.patch(file_changes, "written", written)
        self.change("move", [str(self.home / "viaje")], str(disk))
        self.change("move", paths[1:], str(disk))
        self.assertEqual(seen, [(disk, ["viaje", "viaje/a.txt"], ["foto.jpg", "viaje", "viaje/a.txt"]), (disk, ["foto.jpg", "viaje", "viaje/a.txt"], ["foto.jpg"])])
        self.put("otra.jpg")
        with mock.patch.object(file_changes, "written", side_effect=OSError(5, "Input/output error")):
            self.assertIn("not all of it could be copied", self.change("move", [str(self.home / "otra.jpg")], str(disk)))
        self.assertEqual((self.there(disk), (self.home / "otra.jpg").read_text()), (["foto.jpg", "viaje", "viaje/a.txt"], "otra.jpg"))

    def test_saved_meanwhile(self):
        """Somebody works in it while it is copied: nothing of theirs is lost, wherever they saved it."""
        self.put("tesis/a.txt", "tesis/b/c.txt", "foto.jpg")
        disk, home = self.disk(), self.home
        for who, does in {"changes one": lambda: (home / "tesis/a.txt").write_text("an hour of work"), "a new one": lambda: self.put("tesis/b/d.txt"),
                          "takes one": (home / "tesis/b/c.txt").unlink, "takes all": lambda: (home / "tesis").rename(home / "tesis2")}.items():
            with self.subTest(who=who), mock.patch.object(file_changes, "written", lambda _place, does=does: does()):
                said = self.change("move", [str(home / "tesis")], str(disk))
                self.assertIn("left where it was", said)
                self.assertEqual(self.there(disk), [])
                if (home / "tesis2").exists():
                    (home / "tesis2").rename(home / "tesis")
        self.assertEqual(((home / "tesis/a.txt").read_text(), (home / "tesis/b/d.txt").exists()), ("an hour of work", True))
        with mock.patch.object(file_changes, "written", lambda _place: (home / "foto.jpg").write_text("another")):
            self.assertIn("left where it was", self.change("move", [str(home / "foto.jpg")], str(disk)))
        self.assertEqual((self.there(disk), (home / "foto.jpg").read_text()), ([], "another"))
        real = file_changes.all_of             # at the last moment: that one stays, and it is said

        def all_of(path):
            """Looked at, and then it changes."""
            found = real(path)
            if path == home / "tesis" and self.there(disk):
                (path / "b/d.txt").write_text("saved now")
            return found
        with mock.patch.object(file_changes, "all_of", all_of):
            said = self.change("move", [str(home / "tesis")], str(disk))
        self.assertIn("in both places", said)
        self.assertEqual((self.there(home / "tesis"), (home / "tesis/b/d.txt").read_text()), (["b", "b/d.txt"], "saved now"))
        self.assertEqual(self.there(disk), ["tesis", "tesis/a.txt", "tesis/b", "tesis/b/d.txt"])

    def test_not_copied(self):
        """What cannot be copied whole, or could not go from here, stays, and nothing is left on the other disk."""
        self.put("viaje/a.txt", "viaje/b/c.txt")
        folder, disk = self.home / "viaje", self.disk()
        os.mkfifo(folder / "b/x")
        self.assertIn("not all of it could be copied", self.change("move", [str(folder)], str(disk)))
        (folder / "b/x").unlink()
        self.assertEqual((self.there(disk), self.there(folder)), ([], ["a.txt", "b", "b/c.txt"]))
        with mock.patch.object(Path, "unlink", side_effect=PermissionError(13, "no")):
            said = self.change("move", [str(folder)], str(disk))
        self.assertIn("1 of 1 done", said)
        self.assertIn("in both places", said)
        self.assertTrue(self.desk.outside)     # its name was told
        self.assertEqual(self.there(disk), ["viaje", "viaje/a.txt", "viaje/b", "viaje/b/c.txt"])
        shutil.rmtree(disk / "viaje")
        if os.getuid():
            (folder / "b").chmod(0o500)
            self.addCleanup(lambda: (folder / "b").chmod(0o700))
            self.assertIn("no permission to take all", self.change("move", [str(folder)], str(disk)))
            (folder / "b").chmod(0o300)        # what cannot be looked at is not taken for empty
            self.assertIn("there is no permission", self.change("move", [str(folder)], str(disk)))
            self.assertEqual(self.there(disk), [])

    def test_another_disk_taken(self):
        """What comes there meanwhile, with the same name, is somebody else's: it is not touched."""
        paths, disk, real = self.put("viaje/a.txt", "foto.jpg"), self.disk(), file_changes.across

        def late(path, to):
            """It comes between the look and the copy."""
            (to if to.suffix else to / "suyo").parent.mkdir(exist_ok=True)
            (to if to.suffix else to / "suyo").write_text("theirs")
            real(path, to)
        with mock.patch.object(file_changes, "across", late):
            for path in (str(self.home / "viaje"), paths[1]):
                self.assertIn("something else has its name there", self.change("move", [path], str(disk)))
        self.assertEqual((self.there(disk), (disk / "foto.jpg").read_text()), (["foto.jpg", "viaje", "viaje/suyo"], "theirs"))
        self.assertEqual([Path(path).read_text() for path in paths], ["viaje/a.txt", "foto.jpg"])

    def test_undone_both(self):
        """It comes back, and what could not be taken away from there is told."""
        paths, disk = self.put("foto.jpg"), self.disk()
        self.change("move", paths, str(disk))
        self.desk.outside = False
        with mock.patch.object(Path, "unlink", side_effect=PermissionError(13, "no")):
            said = self.call("undo")
        self.assertIn("1 of 1 are back", said)
        self.assertIn("in both places", said)
        self.assertTrue(self.desk.outside)

    def test_shortcut(self):
        """It is itself, and not what it leads to: thrown away, moved, renamed, and back."""
        self.put("Documentos/viejas/boda.jpg", "Documentos/viejas/hijo.jpg")
        link = self.home / "Descargas/Fotos"
        link.symlink_to(self.home / "Documentos/viejas")
        said = self.call("files_find", words="fotos", folder="downloads")
        self.assertIn(f" · Fotos · shortcut to {self.home}/Documentos/viejas\n", said)
        name = next(line for line in said.splitlines() if "shortcut" in line).split(" · ")[0]
        photos = {path: text for path, text in self.tree().items() if "viejas" in path}
        for do, more in (("trash", ""), ("move", "documents"), ("rename", "Fotos viejas")):
            for path in (name, str(link)):
                with self.subTest(do=do, path=path):
                    self.assertIn("1 of 1", self.change(do, [path], *filter(None, (more,))))
                    self.assertEqual(self.cards[-1].lines[-1][1:], (f"{self.home}/Descargas", settings.t("files_shortcut")))
                    self.assertFalse(link.is_symlink())
                    self.assertEqual({path: text for path, text in self.tree().items() if path.startswith("Documentos/viejas")}, photos)
                    self.assertIn("1 of 1 are back", self.call("undo"))
                    self.assertEqual(os.readlink(link), str(self.home / "Documentos/viejas"))
        self.assertIn("boda.jpg", self.call("files_find", folder=str(link)))   # to look at, it is what it leads to
        self.assertIn("1 of 1", self.change("trash", [str(self.home / "Documentos/viejas")]))
        self.assertTrue(link.is_symlink())     # and what it leads to is still what it was

    def test_own_folder_elsewhere(self):
        """Documents that is a shortcut to another disk: neither it nor where it leads is touched."""
        disk = self.disk()
        (disk / "papeles").mkdir()
        (disk / "papeles/a.txt").write_text("a")
        (self.home / "Documentos").rmdir()
        (self.home / "Documentos").symlink_to(disk / "papeles")
        for path in (self.home / "Documentos", disk / "papeles"):
            for do, more in (("trash", ()), ("rename", ("Otros",)), ("move", ("downloads",))):
                self.assertIn("neither moved", self.change(do, [str(path)], *more))
        self.assertEqual(self.cards, [])
        self.assertIn("1 of 1", self.change("move", [str(self.home / "Documentos/a.txt")], "downloads"))

    def test_undone_late(self):
        """What somebody touched since is left alone, and said; the rest goes back."""
        paths = self.put("Descargas/a.txt", "Descargas/b.txt", "Descargas/c.txt", "Descargas/d.txt")
        self.change("move", paths, "documents")
        (self.home / "Documentos/a.txt").write_text("cambiado a mano")
        (self.home / "Documentos/b.txt").unlink()
        self.put("Descargas/c.txt")
        said = self.call("undo")
        self.assertIn("1 of 4 are back", said)
        for why in ("a.txt: it changed since", "b.txt: it is not where", "c.txt: something else has its name"):
            self.assertIn(why, said)
        self.assertEqual((self.home / "Documentos/a.txt").read_text(), "cambiado a mano")
        self.assertEqual((self.home / "Descargas/c.txt").read_text(), "Descargas/c.txt")
        self.change("trash", paths[3:])
        for one in (self.trash / "files").iterdir():
            one.unlink()                       # the trash was emptied
        self.assertIn("Nothing was touched", self.call("undo"))

    def test_short_names(self):
        """Those that the model has are still of the same files, there and back."""
        self.put("Descargas/v/a.txt")
        self.call("files_find", words="a v")
        name = next(name for name, (_key, path) in self.desk.names.all.items() if path.name == "a.txt")
        self.change("move", [str(self.home / "Descargas/v")], "documents")
        self.assertEqual(self.desk.names.thing(name, Path), self.home / "Documentos/v/a.txt")
        self.assertIn("a.txt", self.call("file_read", path=name))
        self.call("undo")
        self.assertIn("a.txt", self.call("file_read", path=name))

    def test_strange_names(self):
        """They are names, and nothing else."""
        paths = self.put("Descargas/$(touch x)\n`a`.txt", "Descargas/-rf", "Descargas/%s {name}")
        self.both_ways("trash", paths)
        self.assertEqual([one[0] for one in self.cards[0].lines], ["$(touch x)�`a`.txt", "-rf", "%s {name}"])
        self.both_ways("trash", paths[2:])


class TestNote(Base):
    """note_new."""

    def test_written(self):
        """In Documents, never over another, and undone to the trash."""
        for name in ("Compra del 3-4.txt", "Compra del 3-4 (2).txt"):
            self.assertIn(name, self.call("note_new", title=" ..Compra del\n 3/4.txt", text="pan\nleche"))
            self.assertEqual((self.home / "Documentos" / name).read_text(), "pan\nleche\n")
        self.assertEqual(self.cards, [])
        self.assertIn("in the trash", self.call("undo"))
        (self.home / "Documentos/Compra del 3-4.txt").write_text("más")
        self.assertIn("Nothing was touched", self.call("undo"))
        self.assertIn("Documentos/Compra del 3-4.txt", self.tree())

    def test_full_disk(self):
        """It cannot be written to its end: it is said, and half of it does not stay."""
        with mock.patch.object(file_changes.os, "fsync", side_effect=OSError(28, "No space left on device")):
            self.assertIn("could not be written: No space", self.call("note_new", title="Compra", text="pan"))
        self.assertEqual([name for name in self.tree() if name.endswith(".txt")], [])

    def test_refused(self):
        """No name, no text, or the name of a secret."""
        for title, text in (("", "x"), ("/", ""), ("...", "x"), ("a", " "), ("id_rsa", "x")):
            self.assertIn("Nothing was done", self.call("note_new", title=title, text=text), title)
        self.assertIn(".txt", self.call("note_new", title="ñ" * 300, text="x"))
        self.assertEqual(len([name for name in self.tree() if name.endswith(".txt")]), 1)


class TestPieces(unittest.TestCase):
    """The small ones."""

    def test_split(self):
        """A name and its ending."""
        for name, folder, parts in (("a.txt", False, ("a", ".txt")), ("a.tar.gz", False, ("a", ".tar.gz")), ("v1.2 final", False, ("v1.2 final", "")),
                                    ("v1.2", True, ("v1.2", "")), ("README", False, ("README", "")), (".x", False, (".x", ""))):
            self.assertEqual(file_changes.split(name, folder), parts)


if __name__ == "__main__":
    unittest.main()
