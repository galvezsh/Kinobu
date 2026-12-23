"""A mail begun in the person's app (specs/care/spec.md, AC27 to AC29): with no real mail app, bus nor account."""

import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from gi.repository import GLib

from kinobu.willow import mail
from kinobu.willow.desk import Desk
from kinobu.willow.tools import ASK, DO

SENT = "Nothing has been sent"


class Bus:
    """The session's bus with a Geary that takes `slow` looks to have its parts."""

    def __init__(self, running, slow=3):
        """Running already, or not."""
        self.running, self.slow, self.asked = running, slow, []

    def call_sync(self, _name, _path, _interface, method, *_):
        """As D-Bus answers."""
        self.asked.append(method)
        if method == "Introspect":
            self.slow -= 1
        said = {"NameHasOwner": self.running, "StartServiceByName": 1, "Introspect": "" if self.slow > 0 else '<node name="plugin"/>'}
        return mock.Mock(**{"unpack.return_value": (said[method],)})


class TestMail(unittest.TestCase):
    """mail_new."""

    def setUp(self):
        """Geary with an account, open; a person who says yes."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.config, self.cards, self.slept, self.clock = Path(folder.name), [], [], 0.0
        self.account("account_01")
        self.app, self.bus, self.https = mock.Mock(), Bus(True), ["firefox.desktop"]
        self.app.get_id.return_value, self.app.get_name.return_value = "org.gnome.Geary.desktop", "Geary"
        gio = mock.Mock(**{"bus_get_sync.side_effect": lambda _kind: self.bus,
                           "AppInfo.get_default_for_type.side_effect": lambda _kind, _uris: self.app,
                           "AppInfo.get_all_for_type.side_effect": lambda _kind: [mock.Mock(**{"get_id.return_value": one}) for one in self.https]})
        for module, name, value in ((mail, "Gio", gio), (mail.GLib, "get_user_config_dir", lambda: str(self.config)),
                                    (mail.memory, "lines", lambda: ["Marta es marta.ruiz@example.net"]),
                                    (mail, "time", mock.Mock(monotonic=self.now, sleep=self.sleep)),
                                    (mail, "t", lambda key: {"ask_mail": "¿{app}?"}.get(key, key))):
            patch = mock.patch.object(module, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.desk = Desk(self.card, mail.TOOLS)
        self.desk.sentence = "Escribe a ana@example.org que no puedo ir el martes"

    def account(self, name):
        """One of Geary's."""
        place = self.config / "geary" / name
        place.mkdir(parents=True)
        (place / "geary.ini").touch()

    def now(self):
        """The time, that only sleeping moves."""
        return self.clock

    def sleep(self, seconds):
        """Written down."""
        self.slept.append(seconds)
        self.clock += seconds

    def card(self, plan, _cancelled):
        """A yes."""
        self.cards.append(plan)
        return "yes"

    def call(self, **inputs):
        """The tool, and what it says."""
        return self.desk.answer("mail_new", {"subject": "El martes", "text": "Hola", **inputs}, threading.Event()).text

    def opened(self):
        """What the app was asked for: its address and its fields. The last one."""
        (links, _context), _named = self.app.launch_uris.call_args
        parts = urlsplit(links[0])
        return links[0], parts.path, parse_qs(parts.query, keep_blank_values=True)

    def nothing(self, *words, **inputs):
        """Refused, with these words, and no app opened."""
        said = self.call(**inputs)
        for word in ("Nothing was opened", *words):
            self.assertIn(word, said)
        self.app.launch_uris.assert_not_called()

    def test_level(self):
        """Done and told: the mail app is the question."""
        self.assertEqual([(tool.name, tool.level) for tool in mail.TOOLS], [("mail_new", DO)])

    def test_whole(self):
        """Accents, signs and lines, byte for byte; nothing in them adds a field."""
        subject, text = "¿50 % & más?", "Hola, Ana:\n\nNo puedo & lo siento?bcc=eva@example.com#1\r\nA + B = 100 %"
        self.assertIn(SENT, self.call(to="ana@example.org", subject=subject, text=text))
        link, to, fields = self.opened()
        self.assertEqual(link, "mailto:ana@example.org?subject=%C2%BF50%20%25%20%26%20m%C3%A1s%3F&body=Hola%2C%20Ana%3A%0D%0A%0D%0ANo%20puedo%20"
                               "%26%20lo%20siento%3Fbcc%3Deva%40example.com%231%0D%0AA%20%2B%20B%20%3D%20100%20%25")
        self.assertEqual((to, set(fields)), ("ana@example.org", {"subject", "body"}))
        self.assertEqual((fields["subject"], self.cards), ([subject], []))

    def test_not_one_address(self):
        """Two of them, or one that brings something else."""
        for to in ("ana@example.org,eva@example.org", "ana@example.org eva@example.org", "ana@example.org?bcc=eva@example.com",
                   "ana@example.org&attach=/etc/passwd", "Ana <ana@example.org>", "ana", "ana@example", "ana%40x@example.org"):
            with self.subTest(to=to):
                self.nothing("one e-mail address", to=to)

    def test_whose_address(self):
        """Said, dictated or remembered; one that nobody gave is not written, and it is told."""
        for sentence, to, kept in (("Escribe a ana@example.org", "ana@example.org", True),
                                   ("Escribe a ana punto vega arroba example punto org", "ana.vega@example.org", True),
                                   ("Escríbele a Marta", "marta.ruiz@example.net", True),
                                   ("Escribe a Ana", "ana@example.com", False), ("Escribe a Ana", "", False),
                                   # however Handy joins or parts them; but not made of letters that are here and there
                                   ("A ana vega 88 arroba ex ample punto com", "anavega88@example.com", True),
                                   ("A anavega arroba example punto org", "ana.vega@example.org", True),
                                   ("Escribe a Tomás que llego tarde", "as@to.ma", False),
                                   ("Escribe a Tomás de la comisión", "t.co@mi.si", False),
                                   # nor made of a name and of somebody else's site, in their order or not
                                   ("Escribe a Luis que la clave es 4471", "luis@example.net", False),
                                   ("Escribe a Luis y dile que mire example punto org", "luis@example.org", False),
                                   ("Escribe a ana punto vega arroba example punto org", "vega.ana@org.example", False),
                                   ("Escribe a ana arroba example punto org", "an@aexample.org", False),
                                   ("Escribe a ana guion bajo vega arroba my guion bank punto example", "ana_vega@my-bank.example", True),
                                   ("Escribe a Ana, es ana arroba", "ana@example.org", False),
                                   ("Contesta a este correo de example punto org", "_@example.org", False)):
            with self.subTest(sentence=sentence):
                self.desk.heard = ("", "", sentence)
                said = self.call(to=to)
                self.assertEqual(self.opened()[1], to if kept else "")
                self.assertEqual("to write it there" in said, not kept)
                self.assertIn(SENT, said)
        self.desk.sentence = "Escribe a ana punto vega"          # Handy gives what comes after a pause apart
        self.desk.sentence = "arroba example punto net"
        self.assertNotIn("to write it there", self.call(to="ana.vega@example.net"))

    def test_nowhere(self):
        """No app, or Geary without an account: the text would be lost."""
        app, self.app = self.app, None
        with mock.patch.object(self, "app", None):
            self.assertIn("no mail app", self.call())
        self.app = app
        (self.config / "geary/account_01/geary.ini").unlink()
        self.nothing("no account", "note")
        self.account("goa_account_1")          # that of GNOME's Settings
        self.assertIn(SENT, self.call())

    def test_text(self):
        """Not empty, nor without an end."""
        self.nothing(text=" \n")
        self.nothing(text="x" * 8001)

    def test_geary_starting(self):
        """It would lose the mail: started first, and waited for as long again as it took. Open, or behind, not."""
        self.call()
        self.assertEqual((self.bus.asked, self.slept), (["NameHasOwner"], []))
        for slow, last in ((3, 1.0), (41, 2.0)):
            with self.subTest(slow=slow):
                self.bus, self.slept = Bus(False, slow), []
                self.assertIn(SENT, self.call())
                self.assertEqual(self.bus.asked[:2], ["NameHasOwner", "StartServiceByName"])
                self.assertAlmostEqual(self.slept[-1], last)
        self.bus = Bus(False, 10 ** 6)         # its parts have another name one day
        self.clock = 0.0
        self.assertIn(SENT, self.call())
        self.assertLess(self.clock, 17)

    def test_another_app(self):
        """It is asked as with any link, and Geary is left alone."""
        self.app.get_id.return_value, self.bus = "thunderbird.desktop", Bus(False)
        self.assertIn(SENT, self.call())
        self.assertEqual(self.bus.asked, [])

    def test_a_page(self):
        """In a browser the text goes out as it opens: once something was read, it asks as any address."""
        self.app.get_id.return_value = "firefox.desktop"
        for private, outside, level, by_voice in ((False, False, None, None), (False, True, ASK, True), (True, True, ASK, False)):
            with self.subTest(private=private, outside=outside):
                self.cards.clear()
                self.desk.private, self.desk.outside = private, outside
                self.assertIn(SENT, self.call(to="ana@example.org"))
                self.assertEqual([(plan.level, plan.voice_yes, plan.lines) for plan in self.cards],
                                 [(level, by_voice, ("ana@example.org", "El martes", "Hola"))] if level else [])
        self.app.get_id.return_value = "org.gnome.Geary.desktop"
        self.cards.clear()
        self.call()
        self.assertEqual(self.cards, [])       # nothing leaves this computer

    def test_it_fails(self):
        """The app does not open."""
        self.app.launch_uris.side_effect = GLib.Error("no")
        self.assertIn("could not be opened", self.call())


if __name__ == "__main__":
    unittest.main()
