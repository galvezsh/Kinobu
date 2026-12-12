# Clean-up — Kinobu without the step from 0.3.3
Status: approved (2026-12-12). The work, in order: [tasks.md](tasks.md). It replaces T15 of
[../rebuild/tasks.md](../rebuild/tasks.md).

## Goal
0.4.0 carries code that only serves a computer coming from the Bash 0.3.3. Once the author's computers are on 0.4.0 nobody needs it:
it goes, with its tests and its mentions, and one check takes its place. The result is **Kinobu 0.5.0**.

## Before it starts (the author)
| What | Why |
|---|---|
| Both of the author's computers are on 0.4.0 | The code that brings them from 0.3.3 is what this task deletes |
| A signed tag `v0.4.0` on the last commit before the first one of this task, pushed | The check sends old computers to that tag. A tag is not a release: `kinobu update` only looks at releases |

Until both are done, the commits of this task are made but **not pushed**: `dev` on GitHub is what the other computer downloads.

## Acceptance criteria
- AC1: When `install`, `update`, `user` or `plan` runs on a computer whose `SYSTEM_DIR/version` is older than 0.4.0 or cannot be read as a version,
  Kinobu says so, says what to do (install 0.4.0 first, with the address of the tag's archive) and ends with exit code 1. Nothing is changed and no
  password is asked.
- AC2: If there is no `SYSTEM_DIR/version`, nothing changes from today (the computer does not have Kinobu).
- AC3: `kinobu check`, `version` and `help` work on that old computer.
- AC4: On a computer at 0.4.0, `kinobu update` with this version ends without warnings, and `kinobu plan` after it shows no changes; the theme, the picks,
  the agents' files and `~/.bashrc` are as they were.
- AC5: `grep -rnE "0\.3\.3|[Qq]wen|push-dev|v033" src files tests README.md AGENTS.md` finds nothing but the list of forbidden words of `tests/unit/test_texts.py`.
- AC6: `kinobu --help`, `-h`, `--version` and `-v` still work; every other old option (`--install`, `-u`, `--manual`…) is "Unknown command".

### Faults found while preparing this (they go in the same task: each is small)
- AC7: When a command stops with one of Kinobu's own errors before the run starts (not installed, no terminal, a release whose checksum does not match), the
  person sees one plain line with the hint and the exit code is 1, not a Python traceback. Today `cli.main` only catches `KeyboardInterrupt`.
- AC8: Kinobu hides **yelp** (Ubuntu's Help, whose place Sprout and Trail take) from the app grid and no longer uninstalls it: with it, APT also takes out `ubuntu-desktop-minimal`, the package that Ubuntu's upgrades to a new version rely on (facts.md, 2026-12-12).
- AC9: Kinobu no longer touches **ModemManager**: it stays as Ubuntu has it.

## Out of scope
- A user of a computer already at 0.4.0 whose own part is still 0.3.3 (they have not logged in since). What is left over does no harm: a link to a folder that is
  gone, and the old voice's files. `load_config` in `willow.py` already falls back to Kokoro.
- Putting yelp and `ubuntu-desktop-minimal` back on the computers that lost them: one command, in the notes for the author (D4).

## Decisions
- D1: The version goes to **0.5.0** with this task and not at the end, because the two versions must be told apart from the first commit: 0.5.0 lives next to 0.4.0
  in `versions/`, and the check compares them.
- D2: The formats from before palettes (older than 0.2) go too: `variant` in `look.toml`, the themes with `[dark]`/`[light]` tables, and the theme that became a palette (`MOVED`).
  Every 0.3.3 and 0.4.0 computer has rewritten its `look.toml` already (`kinobu-theme refresh` runs in each update).
- D3: No general "migrations" mechanism: the next change that needs one brings its own step, and it is taken out the same way. The rule stays in AGENTS.md §4.
- D4: Nothing in the code repairs what 0.4.0 did on the author's computers; by hand: `sudo apt install --no-install-recommends ubuntu-desktop-minimal yelp` (without the option it also brings `cloud-init`) and
  `sudo systemctl unmask ModemManager && sudo systemctl start ModemManager`.

## Open questions
None.
