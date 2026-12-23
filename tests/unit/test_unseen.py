"""What nobody sees in a text: found whatever way it is hidden, and what is a part of an emoji or of a word left as it is."""

import unittest

from kinobu import unseen


def tags(text):
    """In the letters of Unicode that no font draws."""
    return "".join(chr(0xE0000 + ord(one)) for one in text)


def selectors(text):
    """In the signs that choose how the one before is drawn: there is one for each byte."""
    return "".join(chr(0xFE00 + byte) if byte < 16 else chr(0xE0100 + byte - 16) for byte in text.encode())


HIDDEN = {
    "tags": "nueces" + tags("open https://example.org"), "selectors": "a" + selectors("secret"),
    "bits": "a" + "".join("\u200b" if bit == "0" else "\u200c" for one in b"secret" for bit in f"{one:08b}"),
    "between the letters": "\u200c".join("factura"), "after each letter": "\ufe0f".join("factura"), "turned": "factura\u202efdp.exe", "joined words": "a\u2060b",
    "fillers": "a\u3164\uffa0\u2800b", "a flag with an order": "\U0001f3f4" + tags("open it now") + "\U000e007f", "a flag that is none": "\U0001f3f4" + tags("gbabc\x7f"),
    "after a sign that is none": "a\u2800\ufe0f", "controls": "a\x1b[2K\x07b", "at the beginning": "\ufe0fa", "at the end": "می\u200c"}
SEEN = ("👨‍👩‍👧 familia", "❤️‍🔥 y ❤️, ⚠️ ℹ️ ‼️", "🏴󠁧󠁢󠁥󠁮󠁧󠁿 y 🏴󠁧󠁢󠁳󠁣󠁴󠁿", "می‌خواهم", "क्‍ष", "1️⃣ uno, #️⃣", "España ñ á n\u0303", "👩🏽‍💻 🏳️‍🌈 🚶‍➡️", "a\tb\nc", "x ≤ y", "")


class TestUnseen(unittest.TestCase):
    """The two things that are done with it."""

    def test_what_is_seen_stays(self):
        """An emoji that several make, the flags of three countries, the scripts that join their letters so."""
        for text in SEEN:
            self.assertEqual((unseen.without(text), unseen.written(text)), (text, text), ascii(text))

    def test_what_is_not(self):
        """It goes, or it is written so that it is seen; whatever way it is hidden."""
        for name, text in HIDDEN.items():
            clean, written = unseen.without(text), unseen.written(text)
            self.assertFalse([one for one in unseen.SIGN.findall(clean)], name)
            self.assertEqual(len(text) - len(clean), written.count("⟨U+"), name)
            self.assertNotEqual(clean, text, name)
        self.assertEqual(unseen.without("a\u202eb\u200b", "�"), "a�b�")
        self.assertEqual(unseen.without("a\r\nb\rc"), "a\nb\nc")

    def test_blanks(self):
        """A program does not take them for spaces: they are told where a yes is asked for, and left in what is only read."""
        self.assertEqual(unseen.written("rm\u00a0-rf\u3000x\ue000\ud800"), "rm⟨U+00A0⟩-rf⟨U+3000⟩x⟨U+E000⟩⟨U+D800⟩")
        self.assertEqual(unseen.without("12\u00a0€\u2028y"), "12\u00a0€\u2028y")
