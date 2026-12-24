# `kinobu rollback` — how
Part of [spec.md](spec.md). Names, order and texts here are decided.

## Pieces
| Piece | What |
|---|---|
| `src/kinobu/rollback.py` (new) | `target`, `show`, `switch` |
| `src/kinobu/engine/step.py`, `blocks/__init__.py` | The mode `RESTORE = "restore"`: `UPDATE` without `apps` and `ai`; `Ctx.updating` is true for it |
| `src/kinobu/cli.py` | The command `rollback`; `update --restore` (not in the help); the failure's line |
| `src/kinobu/blocks/finish.py` | `finish.newer`, `finish.skipped` |
| `src/kinobu/blocks/kinobu.py` | `others()` leaves out the skipped version |
| `src/kinobu/selfupdate.py` | The question of AC7 |
| `src/kinobu/paths.py` | `skipped`: `data/skipped`, the version, and a second line, `unfinished`, until the way back ends |

## Interfaces
```python
# rollback.py
ROLLBACK_FROM = "0.7.0"                                   # the first version that can be gone back to
def target(system: System, paths: Paths) -> str           # "" when there is none
def show(ui: Ui, active: str, to: str) -> None
def switch(system: System, paths: Paths, active: str, to: str, execv=os.execv) -> None
```
- `target`: `active` = the newer of the text of `paths.system_version` and the version `current` points at (an update that failed halfway leaves the first one old, a way back that was cut leaves it new). If this code runs from an installed version older than `active` → its own `VERSION` (AC9, AC10). Otherwise the newest folder of `paths.versions` with a version older than `active`. `""` when there is none.
- `pending(system, paths) -> bool`: the running version is the active one, and `data/skipped` still says `unfinished`: going back was cut after `switch`. Then `kinobu rollback` asks nothing: note `Going back to Kinobu <VERSION> was left halfway: it is
  finished now`, and it goes on as `update --restore` (AC9).
- `run_command("rollback")`: banner → `requirements(light=True)` (an administrator in a GNOME session) → `target`: `""` → `KinobuError(E_NO_VERSION, "There is no earlier Kinobu on this computer to go back to.", "Kinobu keeps the version from before the last update")`; older than `ROLLBACK_FROM` →
  `E_NO_VERSION` with `"Kinobu <to> does not know how to come back."` and the hint `"kinobu remove takes Kinobu out"` → `show` → `wait_enter(ui, "Press Enter to go back, or Q to stay.")` (no terminal → `E_TTY`) → the lock → `switch`.
- `show`: section `Going back from Kinobu <active> to <to>`; facts: `Comes back · Kinobu, its apps, its shortcuts and its part in your agents, as they were in <to>`; `Goes · what only <active> had added`; `Stays · your look, your files, your programs, and Ubuntu and the
  apps in the version they have now`; note: `kinobu update will not bring <active> again unless you say so.`
- `switch`, in this order, so that a cut at any point can be finished by running it again: `sudo_start()`; `put(skipped, active + "\nunfinished\n")`; `link("versions/<to>", current)`; `put(system_version, to)`; `execv("/bin/sh", ["sh", <versions/to/kinobu>, "update", "--restore"])`. The lock's file is
  closed by `exec` and the next program takes it.
- `update --restore`: refused with `E_USAGE` unless it runs from the active installed version. `requirements(light=True)`, no `selfupdate`, no questions (the person has just said yes), then `apply()`. `again_command` → `kinobu rollback`, which finishes it.

## Steps
- `finish.newer` (in every mode, before the versions): the things of the lists this run may write whose `version` is newer than `VERSION`, of every kind but `apt`, `snap`, `tool`, `driver` and `gone`. `check`: there are some → `Change("What only a newer Kinobu had added goes: <n> things")`; `apply`: as in
  `blocks/remove.py`: `stays` or `undo`, then `drop`. A kind that this version does not know stays in the list and is not counted.
- In `RESTORE`, a `Note`: `Kinobu <skipped> also installed <names>: they stay`, with the `apt`, `snap` and `tool` newer than `VERSION`.
- `finish.restored` (root, `RESTORE`): the last step takes `unfinished` out of `data/skipped`.
- `finish.skipped` (root): `data/skipped` names `VERSION` → it goes: the person has installed it again (AC7).
- `others()`: `keep = {VERSION}` plus the newest of the rest that is not the one in `data/skipped`. So going back deletes the version left, and the next update keeps the one that worked (AC12).

## Update after going back (`selfupdate.maybe_switch(…, ask=None)`)
`release.newer()` and `release.version` is the one in `data/skipped`: with a terminal, `ask(f"You went back from Kinobu {release.version}. Press Enter to try it again, or Q to stay with Kinobu {VERSION}.")` (`cli.wait_enter`); Q, or no terminal → `ui.ok(f"Staying with Kinobu {VERSION}")` and the update goes on with the running version.

## The failure's text (AC11)
`ui.failure(…, back="")`: in `UPDATE`, when `target()` gives a version → one more line, `To go back to Kinobu <to>: kinobu rollback`.

## Risks
| Risk | Answer |
|---|---|
| The older version cannot read the newer one's files | D3 of the spec, in AGENTS.md §4; T4 tries it with a list and a `look.toml` with keys from the future |
| A cut between the link and the version's file | The older one is active while the file names the newer: any other run stops with `E_DOWNGRADE`, whose hint becomes `kinobu rollback finishes going back, kinobu update brings the latest one` |
| The newer version's window is open | The apps already open go on until they are closed; the end says to log out and in |

## Versions and docs
Nothing new: `exec` and sudo's timestamp as `selfupdate.py` uses them today.

## Since 0.7.0 (2026-12-23, the whole review)
`finish.newer` leaves out what the version that is back wants too (`adopt.found`: a list that the newer one made again, or a thing that it wrote down first, says "newer" of things that are of both), and what belongs to a program, but for its extension: the program stays, and its source of updates with it.
`data/skipped` is on the disk before it takes its place (`put_lasting`).
