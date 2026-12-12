"""The blocks, alone and in whole runs on a simulated Ubuntu (tests/unit/world.py)."""

import json
import os
import unittest

from kinobu import blocks
from kinobu.blocks import apps, common, context, desktop, own, shortcuts, voice
from kinobu.engine.runner import Runner
from kinobu.engine.step import UPDATE, USER, USER_UPDATE
from kinobu.paths import files_dir
from kinobu.system.dconf import from_gvariant, to_gvariant
from tests.unit.world import HANDY_DEB, World


def run(world: World, mode: str | None = None, plan: bool = False) -> Runner:
    """Run every block of a mode on the world."""
    ctx = world.ctx
    if mode:
        ctx.mode = mode
    ctx.plan = plan
    names = blocks.MODES[ctx.mode]
    ctx.blocks = tuple(names)
    runner = Runner(ctx, blocks.for_mode(ctx.mode))
    runner.run()
    return runner


def snapshot(world: World) -> dict[str, bytes]:
    """Every file of the machine (relative path → content)."""
    root = world.m.root
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


class TestWholeRuns(unittest.TestCase):
    """Install, then again (idempotent), update, user; plan writes nothing."""

    def setUp(self):
        """A fresh desktop."""
        self.w = World()
        self.addCleanup(self.w.close)

    def warnings(self) -> list[str]:
        """The run's warnings."""
        return self.w.ctx.ui.report.warnings

    def test_install_then_again_changes_nothing(self):
        """A full install applies; a second one only repeats its actions (AC idempotency)."""
        first = run(self.w)
        self.assertGreater(first.changed, 50)
        self.assertEqual(self.warnings(), [], "\n".join(self.warnings()))
        second = run(self.w)
        self.assertEqual([i for i, always in second.applied if not always], [])

    def test_plan_writes_nothing(self):
        """plan on a fresh desktop lists changes and writes no file, runs no root command."""
        before = snapshot(self.w)
        runner = run(self.w, plan=True)
        self.assertGreater(runner.planned, 50)
        self.assertEqual(runner.changed, 0)
        self.assertEqual(snapshot(self.w), before)
        self.assertEqual([argv for argv, root in self.w.proc.calls if root], [])

    def test_update_after_install(self):
        """An update after an install changes nothing but its actions."""
        run(self.w)
        runner = run(self.w, UPDATE)
        self.assertEqual([i for i, always in runner.applied if not always], [])

    def test_update_brings_what_is_new(self):
        """A computer set up before Ripple, Echo and the extension gets them by updating; an extension the
        user turned off stays off."""
        run(self.w)
        files, dconf = self.w.ctx.sys.files, self.w.ctx.sys.dconf
        new = ("/usr/local/share/gnome-shell/extensions/shell@kinobu.os", "/usr/local/lib/kinobu",
               "/usr/local/share/applications/os.kinobu.Ripple.desktop",
               "/usr/local/share/applications/os.kinobu.Echo.desktop")
        for path in new:
            self.assertTrue(files.exists(path), path)
            files.remove(path)
        self.w.ctx.sys.apt.get("remove", "gir1.2-gudev-1.0")        # what Echo needs for the USB devices
        others = [e for e in from_gvariant(dconf.read(own.ENABLED)) if e != own.OWN_EXTENSION]
        dconf.write(own.ENABLED, to_gvariant(others))
        run(self.w, UPDATE)
        self.assertEqual([path for path in new if not files.exists(path)], [])
        self.assertTrue(self.w.ctx.sys.apt.installed("gir1.2-gudev-1.0"))
        self.assertEqual(from_gvariant(dconf.read(own.ENABLED)), [*others, own.OWN_EXTENSION])
        dconf.write(own.ENABLED, to_gvariant(others))
        dconf.write(own.DISABLED, to_gvariant([own.OWN_EXTENSION]))
        run(self.w, UPDATE)
        self.assertEqual(from_gvariant(dconf.read(own.ENABLED)), others)

    def test_user_run_touches_only_home(self):
        """kinobu user: no root command, no file outside the home folder."""
        run(self.w)
        before = {k: v for k, v in snapshot(self.w).items() if not k.startswith("home/")}
        self.w.m.sys.files.system_writes = False
        calls = len(self.w.proc.calls)
        for mode in (USER, USER_UPDATE):
            run(self.w, mode)
        self.assertEqual([a for a, root in self.w.proc.calls[calls:] if root], [])
        after = {k: v for k, v in snapshot(self.w).items() if not k.startswith("home/")}
        self.assertEqual(after, before)


class TestApps(unittest.TestCase):
    """Repositories, Handy, GraalVM."""

    def setUp(self):
        """A fresh desktop with Spotify and Handy only."""
        self.w = World(chosen={"spotify"})
        self.addCleanup(self.w.close)

    def test_wrong_key_is_a_warning_and_no_source(self):
        """A key with another fingerprint: no keyring, no source, a warning (E-KEY)."""
        spotify = next(r for r in apps.catalogue.REPOS if r.software == "spotify")
        self.w.m.sys.net.data[spotify.key_url] = b"0000"
        run(self.w)
        self.assertFalse(self.w.m.real(spotify.keyring).exists())
        self.assertFalse(self.w.m.real(f"/etc/apt/sources.list.d/{spotify.source}").exists())
        self.assertTrue(any("Spotify" in w for w in self.w.ctx.ui.report.warnings))

    def test_handy_without_digest_is_not_installed(self):
        """No published checksum: Handy is not installed, a warning says why."""
        self.w.m.sys.net.json[apps.HANDY_API]["assets"][0]["digest"] = None
        run(self.w)
        self.assertFalse(self.w.m.sys.apt.installed("handy"))
        self.assertNotIn(HANDY_DEB, self.w.m.sys.net.got)
        self.assertTrue(any("checksum" in w for w in self.w.ctx.ui.report.warnings))

    def test_graal_bad_checksum_is_a_warning(self):
        """A GraalVM download that does not match: not installed, the run goes on."""
        self.w.m.sys.net.bad.add(apps.GRAAL_URL)
        run(self.w)
        self.assertFalse(self.w.m.real(apps.JAVA_DIR + "/bin/java").exists())
        self.assertTrue(any("Java" in w or "GraalVM" in w or "checksum" in w for w in self.w.ctx.ui.report.warnings))

    def test_handy_settings_merge(self):
        """Kinobu's Handy settings are added, the user's own words kept."""
        merged = apps.handy_change({"settings": {"custom_words": ["Tomás"], "push_to_talk": True}})
        self.assertTrue(merged["settings"]["push_to_talk"])
        self.assertIn("Tomás", merged["settings"]["custom_words"])
        self.assertIn("Willow", merged["settings"]["custom_words"])


class TestVoice(unittest.TestCase):
    """Willow's leftovers of Qwen3-TTS."""

    def test_qwen_config_and_files(self):
        """voice.json with qwen falls back to kokoro; Qwen's model files are removed."""
        w = World(chosen=set())
        self.addCleanup(w.close)
        w.m.write("/home/tester/.config/kinobu/voice.json", '{"engine": "qwen", "voice": "x"}')
        w.m.write("/home/tester/.local/share/kinobu/voice/llama/llama-server", "bin")
        w.m.write("/home/tester/.local/share/kinobu/voice/models/qwen-ref-es.wav", "wav")
        run(w)
        data = json.loads(w.m.real("/home/tester/.config/kinobu/voice.json").read_text())
        self.assertEqual(data, {"engine": "kokoro", "voice": "x"})
        self.assertFalse(w.m.real("/home/tester/.local/share/kinobu/voice/llama").exists())
        self.assertFalse(w.m.real("/home/tester/.local/share/kinobu/voice/models/qwen-ref-es.wav").exists())

    def test_language(self):
        """Voices exist for the languages offered; others fall back to English."""
        self.assertTrue(set(voice.PIPER) >= {"en", "es"})


class TestShortcuts(unittest.TestCase):
    """Kinobu's keys win; the user's own shortcuts keep their names."""

    def test_keys(self):
        """Accelerators compare and print as the cheat sheet shows them."""
        self.assertEqual(shortcuts.pretty("<Super><Shift>Page_Up"), "Super + Shift + PgUp")
        self.assertEqual(shortcuts.accel_id("<Super><Primary>Left"), shortcuts.accel_id("<Control><Super>left"))
        self.assertEqual(shortcuts.pretty_all("<Super>q <Alt>F4"), "Super + Q  or  Alt + F4")

    def test_user_shortcut_loses_kinobu_key(self):
        """A custom shortcut on Super+E loses the keys (a warning); one on other keys is kept."""
        w = World(chosen=set())
        self.addCleanup(w.close)
        db = w.m.sys.dconf.db
        base = shortcuts.MEDIA + "/custom-keybindings/"
        db[shortcuts.MEDIA + "/custom-keybindings"] = f"['{base}custom0/', '{base}custom1/']"
        db[base + "custom0/name"], db[base + "custom0/binding"] = "'Notes'", "'<Super>e'"
        db[base + "custom1/name"], db[base + "custom1/binding"] = "'Music'", "'<Super>F9'"
        run(w)
        self.assertEqual(db[base + "custom0/binding"], "''")
        self.assertEqual(db[base + "custom1/binding"], "'<Super>F9'")
        self.assertIn(f"{base}custom1/", db[shortcuts.MEDIA + "/custom-keybindings"])
        self.assertTrue(any('"Notes"' in x for x in w.ctx.ui.report.warnings))


class TestContext(unittest.TestCase):
    """Claude Code's settings and the skills."""

    def test_hooks_keep_other_tools(self):
        """Kinobu's hooks are replaced, another tool's stay."""
        other = {"type": "command", "command": "other-tool"}
        data = {"hooks": {"Stop": [{"hooks": [other, {"type": "command", "command": "/x/kinobu-notify claude done"}]}]}}
        merged = context.with_hooks(data, {"Stop": {"hooks": [{"type": "command", "command": "kinobu-notify new"}]}})
        commands = [h["command"] for g in merged["hooks"]["Stop"] for h in g["hooks"]]
        self.assertEqual(commands, ["other-tool", "kinobu-notify new"])

    def test_chosen_style_and_comments(self):
        """A chosen output style is kept; a settings file with comments is left alone."""
        w = World(chosen=set())
        self.addCleanup(w.close)
        w.m.write("/home/tester/.claude/settings.json", '{"outputStyle": "Explanatory"}')
        run(w)
        self.assertEqual(w.settings()["outputStyle"], "Explanatory")
        self.assertFalse(w.settings()["verbose"])
        w2 = World(chosen=set())
        self.addCleanup(w2.close)
        w2.m.write("/home/tester/.claude/settings.json", '// mine\n{"a": 1}')
        run(w2)
        self.assertEqual(w2.m.real("/home/tester/.claude/settings.json").read_text(), '// mine\n{"a": 1}')

    def test_own_skill_folder_kept(self):
        """A folder of the user's own named like a skill is kept, with a warning."""
        w = World(chosen=set())
        self.addCleanup(w.close)
        w.m.write("/home/tester/.claude/skills/kinobu-system/SKILL.md", "mine")
        run(w)
        self.assertEqual(w.m.real("/home/tester/.claude/skills/kinobu-system/SKILL.md").read_text(), "mine")
        self.assertTrue(w.m.real("/home/tester/.claude/skills/kinobu-dev").is_symlink())

    def test_old_names_removed(self):
        """0.3.3's skill "kinobu" and subagent "kinobu-agent" go; the new names take their place."""
        w = World(chosen=set())
        self.addCleanup(w.close)
        skills, agents = "/home/tester/.claude/skills", "/home/tester/.claude/agents"
        w.m.write("/usr/local/share/kinobu/skills/kinobu/SKILL.md", "old")
        w.m.write(f"{agents}/kinobu-agent.md", "<!-- Managed by Kinobu: rewritten -->")
        w.m.real(skills).mkdir(parents=True, exist_ok=True)
        w.m.real(f"{skills}/kinobu").symlink_to("/usr/local/share/kinobu/skills/kinobu")
        run(w)
        for gone in (f"{skills}/kinobu", f"{agents}/kinobu-agent.md", "/usr/local/share/kinobu/skills/kinobu"):
            self.assertFalse(os.path.lexists(w.m.real(gone)), gone)
        self.assertTrue(w.m.real(f"{skills}/kinobu-system").is_symlink())
        self.assertTrue(w.m.real(f"{agents}/kinobu-inspector.md").is_file())

    def test_own_old_names_kept(self):
        """A skill folder or subagent of the user's own under the old names is theirs: kept."""
        w = World(chosen=set())
        self.addCleanup(w.close)
        mine = ("/home/tester/.claude/skills/kinobu/SKILL.md", "/home/tester/.claude/agents/kinobu-agent.md")
        for path in mine:
            w.m.write(path, "mine")
        run(w)
        for path in mine:
            self.assertEqual(w.m.real(path).read_text(), "mine")


class TestTemplates(unittest.TestCase):
    """Every template Kinobu renders is filled completely."""

    def test_no_marks_left(self):
        """Rendered with the values the blocks give, no @MARK@ is left."""
        w = World()
        self.addCleanup(w.close)
        run(w)
        root = w.m.root
        for path in list(root.rglob("*.md")) + list(root.rglob("*.desktop")) + list(root.rglob("*.service")) + \
                list(root.rglob("*.path")) + list((root / "home/tester").rglob(".bashrc")):
            if "versions" not in path.parts:          # the version's own templates are not rendered
                self.assertEqual(common.unfilled(path.read_text()), [], str(path))

    def test_app_grid_folders(self):
        """The grid's folders come first and Kinobu's apps leave other folders."""
        w = World()
        self.addCleanup(w.close)
        db = w.m.sys.dconf.db
        db["/org/gnome/desktop/app-folders/folder-children"] = "['Old']"
        db[desktop.FOLDERS + "/Old/apps"] = "['org.gnome.Settings.desktop', 'x.desktop']"
        run(w)
        self.assertEqual(db[desktop.FOLDERS + "/Old/apps"], "['x.desktop']")
        self.assertIn("'System': <{'position': <0>}>", db["/org/gnome/shell/app-picker-layout"])

    def test_files_dir(self):
        """The templates exist where render reads them."""
        self.assertTrue((files_dir() / "apps" / "user-setup.desktop").is_file())


if __name__ == "__main__":
    unittest.main()
