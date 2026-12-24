# The whole review — tasks
In this order (D2 of [spec.md](spec.md)). A task ends with its files read whole, its faults proved, corrected and committed one by one, and its line here ticked, with the number of faults. What is found is
written at once in the list of findings, which is not in the repository (D4; `CONTEXT.md` says where).

**How each part is read (P)**: 1) whole, with these questions at hand: what if this is missing, empty, enormous, in another language, of another user, a link, or changes while it is read? what if it is cut here?
who waits, and until when? who else can call this, and with what? what is done twice, or by nobody? is what its docstring says true? 2) by the reader apart (D3); 3) what the tools say of those files;
4) which lines no test goes through, and what would break there without anybody knowing.

## Before
- [x] B1. The branch, the figures of before (AC5), and the list of files to read (AC1).
  - Figures: the login, the unlock (`tests/vm/lock.sh`), each key until its window is seen, each app's start and memory, Willow (`willow_figures.py`), GNOME Shell at rest and with the extension, `kinobu plan`, an update with nothing to do, the tests.

## What can do harm
- [x] S1. What runs commands and writes files: `system/`, `engine/`, `errors.py`, `paths.py`, `run.py`, `kinobu` — 36 faults
- [x] S2. What comes from the internet: `system/net.py`, `selfupdate.py`, `catalogue.py`, the sources of APT and their keys, the models, the extensions, the icon packs, `apps/wallhaven.py`, `tools/release.py` — about 33 faults, one of them left with its reason
- [x] S3. What puts back and takes out: `ledger`, `adopt.py`, `listing.py`, `undo.py`, `removal.py`, `rollback.py`, `blocks/remove.py` — about 25 faults; a removal cut after each of its 704 changes ends well
- [x] S4. What opens the session: `blocks/face.py`, `tools/face.py`, `files/face/`, `apps/iris.py`, `tools/login_screen.py`, the lock in `restyle.js` — 15 faults, one left: only with a Python that is not Ubuntu's
- [x] S5. Who may call: the doors on D-Bus (`door.js`, `hands.js`, `marker.js`, Willow's), `apps/gate.py`, `tools/notify.py` and the agents' hooks, Willow's MCP server — 12 faults
- [x] S6. Willow with what others wrote: `desk.py` and its levels, `claude.py`, `web.py`, `files.py`, `documents.py`, `file_changes.py`, `memory.py`, `agenda.py`, `mail`, `computer.py`, `windows.py`; hidden orders tried again with new ones — 27 faults, 26 corrected and one that is GNOME's
- [x] S7. Private data: what is written in logs, requests, `User-Agent`, notices and files that others can read; the history of git, whole — 8 faults, 7 corrected and one that has no other way

## What fails
- [x] F1. The blocks, one by one, against `specs/rebuild/blocks.md`: cut in every step, done again, with everything chosen and with nothing
- [x] F2. The rest of Willow: the talk and its parts, the voice, the ears, its windows
- [x] F3. Seasons and the theme engine (`apps/theme.py`, `apps/seasons.py`: 3,250 lines, the least tested) — 45 faults, corrected
- [x] F4. The other apps: Ripple, Trail, Sprout, Echo, Iris, the notices, the text of the screen; each with no network, no hardware, another language, a font twice as large, the keyboard alone — 34 faults
- [x] F5. The extension, file by file: what it leaves behind when it goes off, what it does with GNOME's own parts that may not be there — 15 faults (and "Dark Style", of F3)
- [x] F6. The tools and the terminal: `launch.py`, `do.py`, `boot_splash.py`, `files/shell/`, the texts in the six languages (a key that is missing, a mark that is not filled) — 17 faults
- [x] F7. The tests themselves: AC7 and AC8, and those that pass without looking at anything — 91 % of the lines; 1095 tests; of 1,347 changes made on purpose in what touches the computer, 155 were seen by none (more than 260 before), and what is left are numbers and words of the screen

## What is slow or heavy
- [x] L1. The start of each app and of each command: what is imported and not used, what is read twice, what could wait — [figures.md](figures.md): Seasons in half the time, Iris in two thirds and with 42 MB, not 145
- [x] L2. The memory and the processor of what is always there: the extension, the notices, Willow closed — nothing to change
- [x] L3. `kinobu update` and `install`: what is asked again and again of the same program, what can be done at the same time — 234 commands to 31 in a plan
- [x] L4. The table of what another language would give, program by program (out of scope to do it) — 36 ms and 15 MB in an app, at best

## What is too much
- [x] C1. What nothing uses, what is twice, and the knots (AC6). `theme.py` and `seasons.py` cut by subjects, with their pictures the same before and after — the functions that radon still calls D are lists: one case, one refusal or one key after another, with nothing inside, that read better whole than in pieces
- [x] C2. The documents: what they say is so; what is history goes out of what has to be read each time

## The skills
- [x] K1. `files/skills/`, the subagent, the note, the hooks and the settings against the official guides of that day (AC9)
- [x] K2. Tried: an agent with them does a dozen real errands in the VM, and what it does wrong is corrected in them — thirteen, all done; sixteen things corrected in the guides

## The end
- [x] E1. The whole in the VM (AC11), the pictures, the evals, the figures of after
- [x] E2. All that has changed, read once more from beginning to end, as if somebody else had written it
- [x] E3. The documents, `CONTEXT.md`, and the report (AC12)
- [ ] [author] They try it, and merge the branch
