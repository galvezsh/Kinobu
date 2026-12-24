# Clean-up: Kinobu without the steps from before 0.7.0
Status: **asked for** by the author (2026-12-24), for 0.7.1, after [../wallpapers/](../wallpapers/spec.md) and [../pinch/](../pinch/spec.md); if the computers are not ready by then, for 0.7.2. Like [../cleanup/](../cleanup/spec.md), which did it at 0.5.0.

## Goal
0.7.0 can still update a computer from 0.4.0 and go back to 0.5.0. Once every computer of the author's is on 0.7.0 nobody needs it: it goes, with its tests and its mentions.

## Before it starts
**Each of the author's computers says 0.7.0** in `/usr/local/share/kinobu/version` and in `~/.config/kinobu/version`, and they are happy with it. Until then nothing of this is touched: a computer that had not passed could not be updated any more.

## Acceptance criteria
- AC1: `install`, `update`, `user` or `plan` on a computer older than 0.7.0 says so, says what to do (install 0.7.0 first, with the address of its commit's archive) and ends with exit code 1. Nothing is changed and no password is asked. `check`, `version` and `help` work.
- AC2: On a computer at 0.7.0, `kinobu update` ends without warnings, and `kinobu plan` after it has nothing to do.
- AC3: `kinobu rollback` from this version to 0.7.0, and back, works.
- AC4: The list of what Kinobu installed is still rebuilt when it is missing.

## Tasks
- [ ] C1: `UPDATES_FROM = "0.7.0"`; `LAST_0_4` becomes `LAST_0_7`, with `47551c3`, the last commit of 0.7.0, which is on GitHub; the message of `cli.py` with it (AC1)
- [ ] C2: `ROLLBACK_FROM = "0.7.0"`; `LOOKS_FROM`, `by_number`, `Ledger.older`, `Ledger.first` and `Ledger.number` go, with what `adopt.open_list` does with them (AC3) `[high]`
- [ ] C3: `user_themes_step` and `USER_THEME` go from `blocks/own.py`; `USER_THEMES` stays: `adopt.py` and `undo.py` use it
- [ ] C4: What the code says of versions before 0.7.0 (`adopt.py`, `blocks/voice.py`, `blocks/remove.py`), written as it is now. The code of `adopt.py` and the sizes of `voice.py` stay: they mend a list that is missing and a file that was cut (AC4)
- [ ] C5: The tests of all that; specs/rollback/ (D5), specs/rebuild/ and AGENTS.md; in the test VM: `v070` updated, back and again, and `v064` refused (AC1, AC2, AC3)

## Out of scope
- What converts nothing and only is old: that was the review's.
