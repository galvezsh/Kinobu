# Clean-up: Kinobu without the steps from before 0.7.0
Status: **built** and tried in the test VM (2026-12-24; agreed by the author that day), for 0.7.1, **its first part**, before [../wallpapers/](../wallpapers/spec.md) and [../pinch/](../pinch/spec.md): what they change in `rollback.py`, `cli.py` and `blocks/own.py` is less then. Small: the tasks are here. Like [../cleanup/](../cleanup/spec.md), which did it at 0.5.0.

## Goal
0.7.0 can still update a computer from 0.4.0 and go back to 0.5.0. Every computer of the author's is on 0.7.0 and nobody needs it: it goes, with its tests and its mentions.

## Before it starts: done
Each of the author's computers is on 0.7.0 (2026-12-24, their word).
A computer that went straight from 0.4.0 to 0.7.0 has 0.4.0 as the version kept from before: `kinobu rollback` says there already that it does not know how to come back (`ROLLBACK_FROM`). With 0.7.1, the one kept is 0.7.0.

## Acceptance criteria
- AC1: `install`, `update`, `user` or `plan` on a computer older than 0.7.0 says so, says what to do (install 0.7.0 first, with the address of its commit's archive) and ends with exit code 1. Nothing is changed and no password is asked. `check`, `version` and `help` work.
- AC2: On a computer at 0.7.0, also on one that came to it from 0.4.0, `kinobu update` ends without warnings, and `kinobu plan` after it has nothing to do.
- AC3: `kinobu rollback` from this version to 0.7.0, and back, works, on both.
- AC4: The list of what Kinobu installed is still rebuilt when it is missing.

## Tasks
In order; each one leaves `bash tests/run` green and is one signed commit.
- [x] C1: The version is 0.7.1, and a computer older than 0.7.0 is stopped (AC1)
  - Files: `src/kinobu/__init__.py`, `cli.py` (`check_not_too_old`), `README.md` (the version's line), `tests/unit/test_core.py`
  - Does: `VERSION = "0.7.1"` (going back is not possible between two with the same number, so it is raised at the beginning); `UPDATES_FROM = "0.7.0"`; `LAST_0_4` becomes `LAST_0_7`, the whole hash of `47551c3`, the last commit of 0.7.0 that is on GitHub; the message says 0.7.0 with it
- [x] C2: What the list did for the versions that went by their number goes (AC3) `[high]`
  - Files: `rollback.py` (`ROLLBACK_FROM = "0.7.0"`; `LOOKS_FROM` and `by_number` go), `system/ledger.py` (`older`, `first` and `number` go: an item's version is `self.version`), `adopt.py` (`open_list` does not set them, nor import it), `tests/unit/test_rollback.py`
  - `ctx.first` is another thing, and stays
- [x] C3: `user_themes_step` and `USER_THEME` go from `blocks/own.py`, with their tests in `test_blocks.py`; `USER_THEMES` stays: `adopt.py` and `undo.py` use it
- [x] C4: What the code says of versions before 0.7.0 (the first lines of `adopt.py`, `SIZES` of `blocks/voice.py`, `blocks/remove.py`), written as it is now. The code of `adopt.py` and the sizes of `voice.py` stay: they mend a list that is missing and a file that was cut (AC4)
- [x] C5: specs/rollback/ (D5), specs/rebuild/ and AGENTS.md; and in the test VM (AC1 to AC4):
  - `v070`: updated, back and again; its list deleted, and an update
  - `v040` taken to 0.7.0 (`47551c3`) and then to this one, back and again: a computer that came straight from 0.4.0
  - `v064`: refused, with nothing changed
  - All right (2026-12-24): no warning, `plan` with nothing to do after each step, and the same list and settings back at 0.7.0. The list made again has all but the packages that Kinobu had taken out, which nothing on the computer tells.
    Also Docker and Ollama added with this version, and back: they keep their source, their key and their services

## Out of scope
- What converts nothing and only is old: that was the review's.
- The folder and the setting of `workspace-wallpapers`: 0.7.1 leaves them for a rollback, and 0.8.1 takes them out ([../gaming/tasks.md](../gaming/tasks.md), T0).
