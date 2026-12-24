"""What a step that fails says: what could not be done, never the phrase of when it is well (specs/from-omarchy, AC20)."""

import unittest
from unittest import mock

from kinobu import catalogue
from kinobu.blocks import apps, face, shell
from kinobu.blocks.common import AGAIN, LATER
from kinobu.engine.runner import Runner
from kinobu.engine.step import INSTALL, REMOVE, REMOVE_USER, UPDATE, USER, USER_UPDATE, Step
from kinobu.errors import E_DOWNLOAD, KinobuError
from tests.unit.fake import HOME
from tests.unit.test_blocks import run
from tests.unit.test_remove import EVERYTHING
from tests.unit.test_remove import run as run_listed
from tests.unit.world import World

GOOD_NEWS = ("already", "up to date", "is there", "kept")


class TestWhatFailed(unittest.TestCase):
    """The phrase of every step that may fail, and the warning it ends in."""

    def setUp(self):
        """A fresh desktop with the whole menu chosen."""
        self.w = World()
        self.addCleanup(self.w.close)
        self.warnings = self.w.ctx.ui.report.warnings

    def steps_of_every_run(self) -> dict[str, Step]:
        """The steps that may fail of an install, an update, each user's runs and a removal."""
        seen: dict[str, Step] = {}
        real = Runner.step

        def look(runner: Runner, step: Step) -> None:
            """Write the step down and run it."""
            if step.optional:
                seen[f"{runner.ctx.mode} {step.id}"] = step
            real(runner, step)

        menu = set(self.w.ctx.chosen)
        with mock.patch.object(Runner, "step", look):
            for mode in (INSTALL, UPDATE, USER, USER_UPDATE):
                run_listed(self.w, mode, menu)
                self.w.m.write(f"{HOME}/.oh-my-bash/.git/HEAD", "ref: refs/heads/master\n")      # as git leaves it
            run_listed(self.w, REMOVE, menu | EVERYTHING)
            other = World()
            self.addCleanup(other.close)
            run_listed(other, INSTALL)
            run_listed(other, REMOVE_USER, menu | EVERYTHING)
        return seen

    def test_every_step_that_may_fail(self):
        """Each one says what could not be done, without a full stop of its own."""
        steps = self.steps_of_every_run()
        self.assertGreater(len({step.id.split(".")[0] for step in steps.values()}), 11, "a block's steps were not seen")
        for where, step in steps.items():
            with self.subTest(step=where):
                self.assertRegex(step.failed, r"^\S.* could not be .*[^.]$")
                self.assertEqual([words for words in GOOD_NEWS if words in step.failed.lower()], [])
        ids = {mode: {where.split()[1] for where in steps if where.split()[0] == mode} for mode in (INSTALL, UPDATE)}
        self.assertIn("shell.omb.update", ids[UPDATE] - ids[INSTALL])
        self.assertEqual([one for one in ids[UPDATE] - ids[INSTALL] if LATER in steps[f"{UPDATE} {one}"].hint], [])

    def test_who_tries_again(self):
        """On a day when nothing can be downloaded, each warning names the command that brings it, and that one does."""
        failed: dict[str, str] = {}
        real = Runner.failed

        def write(runner: Runner, error: KinobuError, step: Step | None = None, cause: Exception | None = None) -> None:
            """The step and its hint, and on."""
            failed[step.id if step else "?"] = step.hint if step else ""
            real(runner, error, step, cause)

        bad = KinobuError(E_DOWNLOAD, "no internet")
        net = self.w.ctx.sys.net
        with mock.patch.object(Runner, "failed", write), mock.patch.object(net, "download", side_effect=bad), \
                mock.patch.object(net, "latest", return_value=None), mock.patch.object(net, "get_json", return_value=None):
            run_listed(self.w, INSTALL)
        self.assertGreater(len(failed), 20)
        updated, installed = ({step for step, _ in run_listed(self.w, mode).applied} for mode in (UPDATE, INSTALL))
        self.assertEqual({step for step, hint in failed.items() if AGAIN in hint}, set(failed) & updated)
        self.assertEqual({step for step, hint in failed.items() if LATER in hint}, set(failed) & (installed - updated))
        self.assertEqual({step for step, hint in failed.items() if LATER not in hint and AGAIN not in hint}, set())

    def test_a_download_that_fails(self):
        """Chrome does not come: the warning names it and says why, once."""
        chrome = next(s for s in catalogue.software() if s.id == "chrome").source.split()[-1]
        self.w.m.sys.net.fail.add(chrome)
        run(self.w)
        self.assertEqual(self.warnings, [f"Google Chrome could not be installed: {chrome} could not be downloaded "
                                         "(kinobu install tries again, or see its website)"])

    def test_an_error_nobody_expected(self):
        """The same phrase when what fails is not one of Kinobu's own errors."""
        with mock.patch.object(shell, "install_font", side_effect=OSError("disk full")):
            run(self.w)
        self.assertEqual(len(self.warnings), 1)
        self.assertRegex(self.warnings[0], f"^{shell.NERD_FONT_FAMILY} could not be installed: .*disk full")

    def test_installed_or_updated(self):
        """Handy and face unlock that are there already "could not be updated"."""
        def phrases() -> list[str]:
            """What both would say now."""
            steps = [*apps.handy_steps(self.w.ctx, configure=False), *face.steps(self.w.ctx)]
            return [s.failed for s in steps if getattr(s, "id", "") in ("apps.handy", "face.package")]

        self.assertEqual(phrases(), ["Handy could not be installed", "Face unlock could not be installed"])
        run(self.w)
        self.assertEqual(phrases(), ["Handy could not be updated", "Face unlock could not be updated"])
