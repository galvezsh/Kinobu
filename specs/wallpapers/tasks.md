# The wallpaper of each workspace — tasks
In order; each one leaves `bash tests/run` green and is one signed commit. Read [spec.md](spec.md) and [plan.md](plan.md) first.

- [x] W1: The rules (AC2, AC9, AC13)
  - Files: `files/extension/shell@kinobu.os/rules.js`, `tests/unit/test_extension.py`
  - Does: the six functions of plan.md §3
  - Check: `test_extension.py`: a list that is missing, broken, a number, of 13 places, with an address of the net, of a file that is gone, a pair, a pair with one bad; a workspace without a picture; the three answers of `isPick`; what fits with room for one, for all and for none
- [x] W2: The part, from the prototype (AC1, AC2, AC9, AC12 to AC14) `[high]`
  - Files: `wallpapers.js` (new), `extension.js`, `metadata.json` (`"wallpapers": true`), `tests/desktop/scenes/wallpapers.sh` and `tests/desktop/wallpapers.py` (new); `specs/wallpapers/prototype.js` goes
  - Does: plan.md §4
  - Check: the scene, with one screen and with `KINOBU_SCREENS="1280x800 1600x900"`: a list of four, seen on the desktop, in each frame of a slide by keys and in the overview; one changed by `gsettings` stays on its workspace; a pair; a timed one; a workspace that goes; a broken file; `picture-options` at `none`; the extension off and on. No `JS ERROR` nor `Unhandled` in `shell.log`
- [x] W3: It steps aside (AC6, AC5's `off`) `[high]`
  - Files: `wallpapers.js`, the scene
  - Does: plan.md §5, 7
  - Check: the scene with the old extension's folder: turned on, it is in charge; turned off, Kinobu's again; and a lock in each of the two
- [x] W4: The engine and Willow's `worn` (AC3, AC5)
  - Files: `look/wallpapers.py`, `look/left.py`, `look/dress.py`, `look/choice.py`, `look/base.py`, `look/__init__.py`, `willow/settings_tools.py`, `files/i18n/*.json`, `tests/unit/test_apps.py`, `tests/unit/test_willow_tools.py`
  - Does: plan.md §6
  - Check: `bash tests/run`. `test_the_wallpapers` with the file in place of `Place("/each/")`, with the part on and not on; `TestCutWhileItIsPutOn` keeps what is not of `PausedExtension` (`test_it_is_on_again` and `test_what_the_person_has_off` go)
- [x] W5: The update, the first install and going back (AC4 to AC8, AC10) `[high]`
  - Files: `blocks/own.py`, `blocks/desktop.py`, `rollback.py`, `cli.py`, `adopt.py`, `tests/unit/test_blocks.py` (a line in `TestTakenOut`), `test_rollback.py`, `test_remove.py`
  - Does: plan.md §7
  - Check: an update from 0.7.0 with it on, off and never there; a second update changes nothing; back, and again; a removal
- [x] W6: In the test VM, from `v070` (AC1 to AC14)
  - An update, and logging in from another workspace than the first: the four pictures, the slide halfway and the overview, beside those of before; swipes of three with `tests/vm/touchpad.py`; Blur my Shell's bar after three locks
  - A theme from the third workspace, with its time; a pick with GNOME's Settings; the stops, the writes and the memory with `drafts/wallpapers/` (`w.sh`, `lib.js`), beside those of facts.md
  - `lock.sh calm`, `fast` and `odd`; a rollback and the update again; `kinobu remove`; a first install from `clean`
- [x] W7: The documents: `look.md` and `desktop.md` of the skill, README (the licence), AGENTS.md (the layout), themes.md (its row of the wallpapers: the lock shows that of the workspace in use), facts.md, trust.md (the list: broken, or with an address of the net), quick-lock's D1, rebuild/blocks.md
- [ ] W8: The author, on both computers: the slide by keys and by fingers, a pick in GNOME's Settings, a suspend, above all with an NVIDIA card, and the memory of GNOME Shell after a day
  - 2026-12-25, their laptop (Intel): the slides, a pick in GNOME's Settings that stays in its workspace alone, the lock and a suspend, all well. Left: the computer with the NVIDIA card, and the memory after a day
