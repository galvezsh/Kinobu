# `kinobu rollback` — tasks

In order; each one leaves Kinobu working and `bash tests/run` green. Read [spec.md](spec.md) and [plan.md](plan.md). [../remove/](../remove/tasks.md) must be done (`undo.py`, `requirements(light=)`, `cli.EXTRAS`).

- [x] T1: The mode and the older version's side (AC3, AC4, AC5, AC8, AC12)
  - Files: `engine/step.py`, `blocks/{__init__,finish,kinobu}.py`, `paths.py`, `cli.py` (`update --restore`), `tests/unit/test_rollback.py` (new)
  - Check, on the simulated Ubuntu after an install: the lists get, by hand, a file, a setting, a unit, a package and a thing of the kind `future` from version `9.0.0`, all of them on the computer; `RESTORE` → the first three are gone or as they were, the package is there and named, `future` is still in
    the list; nothing downloaded; no `apt-get` run but the checks. A user run does the same with the user's list. `others()` with `0.5.0` (active), `0.6.0` (skipped) and `0.7.0` installed over it → `0.6.0` goes.
- [x] T2: The newer version's side (AC1, AC2, AC6, AC9, AC10)
  - Files: `rollback.py`, `errors.py` (`E_NO_VERSION`), `cli.py`, `tests/unit/test_rollback.py`
  - Does: the help's line: `rollback   Go back to the Kinobu from before the last update`.
  - Check: `target` with one version, two, one older than 0.5.0, and from the older one; `switch` stopped after each of its writes and run again by the version that `current` names → the same end; Q → nothing written; `execv` called with the older launcher.
- [x] T3: Not again by surprise, and the failure's line (AC7, AC11)
  - Files: `selfupdate.py`, `cli.py`, `ui/term.py`, `tests/unit/{test_selfupdate,test_rollback}.py`
  - Check: the latest release is the skipped one, with Enter, with Q and without a terminal; a newer one → no question; after installing it on purpose, `data/skipped` is gone; a failed update with and without a version to go back to.
- [ ] T4: The whole thing in the test VM
  - Does, from `v050`: `KINOBU_VM_VERSION=0.5.1 vm.sh push` with three changes in the copy (one more shortcut, one more file in `$PREFIX/share/applications`, one more key in `look.toml`), `./kinobu update`, restart; then the network cut (`virsh domif-setlink`) and `kinobu rollback`.
  - Check: `kinobu version` is 0.5.0; the shortcut and the file are gone; the theme and the picks are the same; `kinobu plan` shows no changes; after logging in again GNOME has the extension of 0.5.0 without errors; a second user who had 0.5.1 gets 0.5.0 at their login. Then 0.5.1 again with a syntax error in `cli.py`: AC10's command goes back.
- [ ] T5: The documents
  - Files: `README.md` (the command, and AC10 in "Undoing things"), `AGENTS.md` (§4: D3's rule; §5 "A release": the next version reads this one's files and this one reads the next's), `specs/rebuild/core.md` §8, `files/skills/kinobu-system/SKILL.md`, `specs/ideas.md`, `CONTEXT.md`
