# What Omarchy does well — tasks
One commit each, with its tests, its texts in the six languages, the documents, and `bash tests/run` green. Before part 1 and before part 2: "Ready to build?" of the skill `kinobu-dev`.

## Part 1: 0.6.1
In this order. The names, the numbers and the texts are in [plan.md](plan.md). Done in 0.6.0: T3, the terminal (without `ble.sh`: D3), and T5, Sprout's page.
- [x] T1 `[author]`: the ways of marking the area, tried in the VM and chosen (2026-12-22): Kinobu's own (D7)
- [x] T8: a step that fails says so (AC20)
  - Files: `engine/step.py`, `engine/runner.py`, `blocks/common.py`, every block with an `optional` step, `specs/rebuild/core.md`
  - Check: unit: in the whole runs of `world.py` (install, update, remove; everything chosen) every optional step has `failed`, and none says "already", "up to date", "is there" or "kept"; one that fails writes "Google Chrome could not be installed: …"
- [x] T9: the terminal after the last one (AC21)
  - Files: `tools/launch.py`
  - Check: unit: it ends well at once, goes on, ends with an error (a second one, once), for the terminal and for the agent; the VM: `tests/vm/shortcuts.py terminal`, 20 of 20, ten of them with a Ptyxis that is made to be closing (0.6.0: none of those ten)
- [x] T10: the names of the keys (AC22)
  - Files: `blocks/shortcuts.py`, `files/i18n/*.json`
  - Check: unit: no "Shift" nor "Intro" in `es.json` but the key `trail.Shift`; an update from 0.6.0 keeps every key; `bash tests/desktop/shots.sh tests/desktop/scenes/trail.sh OUT`
- [x] T2a: the reader (AC2, AC4, AC5)
  - Files: `apps/screen_text.py`, `run.py`, `tools/launch.py` (`text read`)
  - Like: `drafts/screen-text/read.py`, which is this procedure
  - Check: unit, with a pretend `tesseract` and `zbar`: small and large area, sure at first, sure at the second, never sure, a QR, both, none, the command missing, the model missing, 15 s without an answer; nothing written on the disk. In the VM, `drafts/screen-text/all.py`: the table of plan.md
- [x] T2b: the marking (AC1, AC3, AC4, AC19)
  - Files: `files/extension/shell@kinobu.os/marker.js`, `texts.js` (from `notices.js`), `extension.js`, `rules.js`, `tools/launch.py` (`text`), `files/i18n/*.json` (`text`)
  - Like: `drafts/screen-text/mark.js` for the marking, `notices.js` for the texts and the notice
  - Check: unit: `areaOf`, `tooSmall`, the notice when GNOME does not answer. The VM, `tests/vm/screen_text.py` (a GTK window with a sentence in each language, `tests/vm/qr.png`): each text whole in the clipboard, the QR, an empty area (what was copied stays), Esc, too small, a finger, at 100 % and 125 %, the packages missing, the screen locked while it is open; opened in less than 0.3 s from the key; no new file in the home folder nor in `/tmp`; no error of GNOME Shell's in the journal of the VM
- [x] T2c: the key and its packages (AC1, AC19)
  - Files: `blocks/shortcuts.py`, `apps/keys.py`, `apps/welcome.py`, `blocks/own.py`, `catalogue.py`, `files/i18n/*.json`, README.md, `files/skills/kinobu-system/shortcuts.md`
  - Check: unit: the rule of the shortcuts (`test_blocks.py`), an update from 0.6.0 brings the packages and the key, without internet it is a warning, `test_remove.py`; pictures of Trail and Sprout, light and dark
- [ ] T11: 0.6.1 as a whole
  - Does: `VERSION`; every document (`README.md`, `AGENTS.md`, `specs/facts.md`, the skill); 0.6.0 → 0.6.1 → `kinobu rollback` → 0.6.1 in the VM, an install from `clean`, and `remove`
  - Check: `bash tests/run`; `kinobu plan` after each one changes nothing; the door (`tests/vm/willow.sh door`)

## Part 2: later
- [ ] T6: everything from Super (AC15 to AC17)
  - Check: the VM: "nord", "silenciar", "oscuro", "noche"; one letter; turned off in Settings; the provider killed halfway; GNOME's search with it and without it, the same time
- [ ] T7: Déjà Dup (AC18)
  - Files: `catalogue.py`, `apps/welcome.py`, README.md
  - Check: installed in the VM and taken out, with a copy made by hand in between that stays

## Parked (D10): not to be built without the author's word
- [ ] T4: Packet (AC12, AC13)
  - Files: `system/__init__.py`, `catalogue.py`, `blocks/apps.py`, `blocks/remove.py`, `blocks/finish.py`, `blocks/desktop.py`, `adopt.py`, `listing.py`, `tools/notify.py`, README.md
  - Check: unit: chosen, not chosen (no `flatpak` command runs), chosen twice, the key with another fingerprint, the download cut, Packet or Flathub there before Kinobu; `test_remove.py`. The VM: installed, listed, updated, taken out: `/var/lib/flatpak` with 132 KB and no package left; with another app of Flathub, that one still opens. `[author]`: with their Android phone, a photo and a file of 1 GB, both ways, three times; with Bluetooth off; after a suspend
