# The wallpaper of each workspace, in Kinobu's own extension
Status: **agreed** by the author (2026-12-24), for 0.7.1. Small: the plan and the tasks are here. It undoes D1 of [../quick-lock/](../quick-lock/spec.md), which looked only at the time of a lock.

## Goal
Each workspace keeps its wallpaper without the extension `workspace-wallpapers`: one author, one version, for GNOME 50 alone. Nothing looks different, and a theme is put on in half the time.

## What was found (2026-12-24)
- Its code is **not lost**: the address in its metadata answers 404, but it is in `github.com/jonathan-lambrechts/gnome-workspace-wallpapers`, the same file as the installed one, last touched on 2026-07-25. Licence **GPL-2.0-or-later**: it can go into Kinobu (AGPL-3.0-or-later) as GPL-3.0-or-later, with its author and its licence named.
- Putting on a theme takes 2.7 s in the test VM and 1.3 without it: `PausedExtension` turns it off and on, because it takes any change of `picture-uri` for a pick of the person's.
- `GetExtensionInfo` gives every key of the `metadata.json` that GNOME read when it started (`serializeExtension`): that is how the engine knows whether the extension **that is running** has this part.

## User stories
- As anyone, I see the same as before: each workspace with its picture, also while they slide, in the overview, and after a lock.
- As someone who picks a picture in GNOME's Settings, it is that of the workspace where I am.
- As someone who changes the theme, I wait half as long.
- As someone who goes back to 0.7.0, I still have my four pictures.

## Acceptance criteria
- AC1: With four workspaces and four pictures, each shows its own: on the desktop, while they slide (three fingers, the keys, the cube), in the overview and in the app grid; on two screens; after a lock and after logging in.
- AC2: A picture chosen in GNOME's Settings stays on the workspace in use and on no other, also when it is already that of another one, and is there after logging in again. One with a light and a dark version: that of the mode in use.
- AC3: `kinobu-theme set` takes 1.6 s or less in the test VM, from whatever workspace, and no workspace is left with another's picture. No extension is turned off or on by it.
- AC4: An update from 0.7.0 keeps the pictures of each workspace, theirs too. Until they log in again (the update says so already) all the workspaces show one.
- AC5: Who had `workspace-wallpapers` off has one picture everywhere after the update too, until they choose a wallpaper in Seasons.
- AC6: Who turns `workspace-wallpapers` on again, or has it from before in another way, has it in charge: Kinobu's part steps aside while it runs, and no later update turns it off.
- AC7: `kinobu rollback` to 0.7.0 leaves each workspace with its picture, and the update after it too.
- AC8: `kinobu remove` leaves the wallpaper that there was, and nothing of this.
- AC9: With a list that is missing, broken or of another kind, GNOME's own wallpaper is seen and nothing fails.
- AC10: A first install does not download `workspace-wallpapers`.
- AC11: The lock and the unlock take what they took (`lock.sh calm`), and stand its trials (`fast`, `odd`).

## Out of scope
- Another way of choosing the pictures: Seasons and GNOME's Settings, as today.
- Not writing `picture-uri` at each change of workspace: Blur my Shell and the lock follow it.
- The other extensions: they cost nothing and are well looked after (facts.md, "A pinch on the touchpad, and what each extension costs").

## How
- **The list**: `~/.local/state/kinobu/wallpapers.json`, `{"each": ["file:///…", …]}`, 12 places (`EXTENSION_SLOTS`), `""` for GNOME's own; `"off": true` when the person does not want it (AC5). The engine and the extension write it, each whole or not at all. Read again before each decision, never from memory.
- **`files/extension/shell@kinobu.os/wallpapers.js`** (`EachWallpaper`, in `extension.js` after `CubeCover`): the code of `workspace-wallpapers`, adapted. Its first lines name the author, where it comes from and `SPDX-License-Identifier: GPL-3.0-or-later`; README's line of the licence names it too. The same three changes to GNOME's code (`_swapBackgroundActor`, `WorkspaceBackground._createBackground`, `Workspace._init`), with `InjectionManager`, as `restyle.js`. What changes:
  - The list comes from the file, with `Watch`; another list is seen at once on the workspace in use.
  - It steps aside (AC6): each changed function and each handler first asks `lookup("workspace-wallpapers@jonathan.aljl.eu")?.state === ACTIVE`, and then goes straight to GNOME's own. Never by taking its changes out while the other runs: they are one over the other.
  - A pick: after a change of `picture-uri` or `picture-uri-dark`, at the next idle moment, the key of the mode in use is read; if it is not what this part wrote last, it goes into the list for the workspace in use.
  - It writes `picture-uri` only when it is another one, and once the overview is closed, as now.
  - Which picture a place has, and whether a change is a pick, are functions of `rules.js`.
- **`metadata.json`**: `"wallpapers": true`.
- **The engine** (`look/wallpapers.py`): `PausedExtension`, `wallpapers_of_each`, `WALLPAPERS_EXTENSION` and the text `extension_off` (six languages) go. `each_wallpaper()` reads the file and `keep_each()` writes it. `each_is_on()`: the running extension has `state` 1 and `wallpapers`, asked by D-Bus; no answer, or `DCONF_PROFILE`: no.
  - On: only the file is written; the extension puts `picture-uri`. That is what makes a pick and a theme impossible to confuse. Not on: `picture-uri` too, as today without the extension.
  - In `look.left` the list keeps the name that it has now (`/org/gnome/shell/extensions/workspace-wallpapers/workspace-wallpapers`): what is the person's is still known, here and after a rollback.
  - A wallpaper picked in Seasons takes `off` out. `worn()` of Willow asks `each_is_on()`.
- **The update** (`own.wallpapers`, in `blocks/own.py`, before the look): only when the user's version is older than 0.7.1, as `user_themes_step` does. The list goes from its setting to the file and the uuid out of `enabled-extensions`; if it was not there, the file says `off`. **Its folder stays, for a rollback**; 0.7.2 takes it out ([../gaming/tasks.md](../gaming/tasks.md), T0).
- **The rollback** (`rollback.py`, just before `switch`, only to one older than 0.7.1): the list goes back to its setting and the uuid to `enabled-extensions`. If it cannot be done it is a warning, and the rollback goes on.
- `EGO_EXTENSIONS` without it; `adopt.py` still knows its folder while it may be there; `SETTINGS_KEYS` without its key.

## Tasks
- [ ] W1: `wallpapers.js`, its two rules in `rules.js` with their tests, `metadata.json` (AC1, AC2, AC6, AC9) `[high]`
  - Check: `test_extension.py`; a new scene, `tests/desktop/scenes/wallpapers.sh`: a list of four, the four seen, one changed by `gsettings` stays on its workspace, a broken file; no `JS ERROR` in `shell.log`
- [ ] W2: The engine and Willow's `worn` (AC3, AC5)
  - Files: `look/wallpapers.py`, `look/dress.py`, `look/choice.py`, `look/base.py`, `look/__init__.py`, `willow/settings_tools.py`, `files/i18n/*.json`, `tests/unit/test_apps.py`, `test_willow_tools.py`
  - Check: `bash tests/run`; `TestCutWhileItIsPutOn` keeps what is not of `PausedExtension`
- [ ] W3: The update, the first install and the rollback (AC4 to AC8, AC10) `[high]`
  - Files: `blocks/own.py`, `blocks/desktop.py`, `rollback.py`, `cli.py`, `adopt.py`, `tests/unit/test_blocks.py` (a line in `TestTakenOut`), `test_rollback.py`, `test_remove.py`
- [ ] W4: In the test VM, from `v070` (AC1 to AC11): an update, log in, the four pictures (pictures of the slide and the overview, beside those of before), a theme from the third workspace with its time, a pick with GNOME's Settings, `lock.sh calm`, `fast` and `odd`, a rollback and the update again, `kinobu remove`; and a first install from `clean`
- [ ] W5: The documents: `look.md` and `desktop.md` of the skill, README (the licence), AGENTS.md (the layout), themes.md, facts.md, trust.md, quick-lock's D1, rebuild/blocks.md
