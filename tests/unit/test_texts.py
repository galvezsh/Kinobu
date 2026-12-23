"""What agents and people read: the skills, the note, the subagent and the translations."""

import contextlib
import json
import re
import subprocess
import unittest
from pathlib import Path

from kinobu.apps.keys import REMEMBER, RULES
from kinobu.blocks.shortcuts import cheat_sheet
from kinobu.paths import ROOT

FILES = ROOT / "files"
SKILLS = FILES / "skills"


def words(path) -> int:
    """How many words a file has."""
    return len(path.read_text().split())


class TestSkills(unittest.TestCase):
    """Every word of the note is paid in every conversation; the skills only when used."""

    def test_short(self):
        """The note and the skills' main files stay short."""
        self.assertLessEqual(words(FILES / "agents/note.md"), 220)
        self.assertLessEqual(words(SKILLS / "kinobu-system/SKILL.md"), 600)
        self.assertLessEqual(words(SKILLS / "kinobu-dev/SKILL.md"), 1200)
        self.assertLessEqual(words(SKILLS / "kinobu-council/SKILL.md"), 1000)

    def test_what_is(self):
        """They describe what is: no versions that go stale, no plans, no removed commands."""
        stale = re.compile(r"kinobu [0-9]|@APP_VERSION@|graalvm-jdk-[0-9]|planned|for now|later version|"
                           r"kinobu\.sh|--manual|--update|--install|qwen|programs/", re.I)
        texts = [*SKILLS.rglob("*.md"), FILES / "agents/note.md", *(FILES / "subagents").iterdir()]
        found = [f"{p.relative_to(FILES)}: {m.group()}" for p in texts for m in stale.finditer(p.read_text())]
        self.assertEqual(found, [])

    def test_no_removed_agent_or_old_name(self):
        """No agent taken out of Kinobu, and nothing still says Orkestr."""
        old = re.compile(r"opencode|hermes|cursor-agent|orkestr", re.I)
        found = [str(p) for p in [*FILES.rglob("*"), *(ROOT / "src").rglob("*.py")]
                 if p.is_file() and p.suffix in (".md", ".py", ".json", ".txt", ".desktop") and old.search(p.read_text())]
        self.assertEqual(found, [])


class TestNobodys(unittest.TestCase):
    """What goes to GitHub has nothing of a real person's, nor of the computer where it is written."""

    # Names of ours and of the extensions, which look like an address
    NAMES = ("kinobu.os", "kinobu.test", "ubuntu.com", "canonical.com", "gnome-shell-extensions.gcampax.github.com", "rastersoft.com",
             "schneegans.github.com", "jonathan.aljl.eu", "tudmotu.com", "patapon.info", "palatis.blogspot.com", "cleomenezesjr.github.io",
             "kuha.fi.intel.com", "archlinux.org", "to.ma", "mi.si", "a.org", "org.example")     # the last four, of the tests

    def test_made_up(self):
        """Its homes, its addresses and its people are made up."""
        listed = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"], capture_output=True, text=True, check=False)
        if listed.returncode or not listed.stdout:
            self.skipTest("not a folder of git")
        texts = {}
        for name in filter(None, listed.stdout.split("\0")):
            with contextlib.suppress(UnicodeDecodeError, OSError):          # a picture, a sound, a file just taken out
                texts[name] = (ROOT / name).read_text(encoding="utf-8")
        address = re.compile(r"[\w.%+-]+@([a-z0-9-]+(?:\.[a-z0-9-]+)+)", re.I)
        made_up = re.compile(r"(.*\.)?(example(\.(com|org|net))?|test|invalid)|.*example\.(com|org|net)", re.I)
        hers = [f"{name}: {found.group()}" for name, text in texts.items() for found in address.finditer(text)
                if not made_up.fullmatch(found[1]) and found[1].lower() not in self.NAMES]
        homes = [f"{name}: {found.group()}" for name, text in texts.items() for found in re.finditer(r"/home/(\w+)", text)
                 if found[1] not in ("tester", "ana", "luis", "x", "a", "other")]
        self.assertEqual((hers, homes), ([], []))
        ours = [Path("/etc/machine-id"), *Path("/sys/class/net").glob("*/address")]
        numbers = {number for path in ours if path.is_file() and (number := path.read_text().strip()) and set(number) - set("0:")}
        self.assertEqual([name for name, text in texts.items() if any(number in text.lower() for number in numbers)], [])


class TestTranslations(unittest.TestCase):
    """Every app speaks every language."""

    def test_every_text_everywhere(self):
        """Each language has every text of en.json."""
        english = json.loads((FILES / "i18n/en.json").read_text())
        for file in (FILES / "i18n").glob("*.json"):
            data = json.loads(file.read_text())
            missing = [f"{section}.{key}" for section in english for key in english[section]
                       if key not in data.get(section, {})]
            self.assertEqual(missing, [], file.name)

    def test_every_shortcut_in_trail(self):
        """What Trail shows is translated by its English text: a shortcut added without its text is missed here."""
        trail = json.loads((FILES / "i18n/en.json").read_text())["trail"]
        lines = [[REMEMBER, *rule] for rule in RULES] + [line.split("\t") for line in cheat_sheet().splitlines()]
        shown = {text for group, _, action in lines for text in (group, action)}
        keys = {word for _, keys, _ in lines for word in keys.split(" ")}
        self.assertEqual(shown - set(trail), set())
        self.assertEqual(set(trail) - {"title"} - shown - keys, set())
        self.assertEqual([k for k, v in trail.items() if k != "title" and k != v], [])


if __name__ == "__main__":
    unittest.main()
