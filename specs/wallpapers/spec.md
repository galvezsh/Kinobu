# The wallpaper of each workspace, in Kinobu's own extension
Status: **agreed** by the author (2026-12-24), for 0.7.1. Small: the plan and the tasks are here. It undoes D1 of [../quick-lock/](../quick-lock/spec.md), which looked only at the time of a lock.

## Goal
Each workspace keeps its wallpaper without the extension `workspace-wallpapers`: one author, one version, for GNOME 50 alone. A theme is put on in half the time, and the faults of the original (below) are not brought along.

## What was found (2026-12-24)
- Its code is **not lost**: the address in its metadata answers 404, but it is in `github.com/jonathan-lambrechts/gnome-workspace-wallpapers`, the same file as the installed one, last touched on 2026-07-25. Licence **GPL-2.0-or-later**: it can go into Kinobu (AGPL-3.0-or-later) as GPL-3.0-or-later, with its author and its licence named.
- Putting on a theme takes 2.7 s in the test VM and 1.3 without it: `PausedExtension` turns it off and on, because it takes any change of `picture-uri` for a pick of the person's.
- **Its code was reviewed line by line beside GNOME 50.1's, and each suspicion tried in the test VM** (four pictures of 5120x2880; figures and causes in facts.md, "A wallpaper for each workspace, from the inside"). So Kinobu takes the idea and the places that it changes, not the way:

| In the original | Seen | Here |
|---|---|---|
| Changing with the keys, **every panel shows the picture of the destination** from the second frame: the setting is written in the middle of it, and GNOME makes the panels again | yes, with a picture halfway | each its own, in every frame |
| The other pictures are read from the disk in each slide: 110 to 220 ms, with frames without a picture, and stops of 60 to 200 ms | yes | kept ready: stops of 13 to 28 ms, what GNOME has with one picture alone |
| Two writes in the settings at each change of workspace (200 in a hundred changes) | yes | one, when it has been still for 2 s |
| Memory: 486 MB at rest, 749 in use until JavaScript collects | yes | 660, always the same, with a limit |
| A workspace without a picture keeps that of the one before | yes | the first that there is |
| A timed wallpaper (`.xml`), or a colour behind a transparent picture: black in the slide | yes | as on the desktop |
| In the overview, a change of light and dark leaves the four with the same picture | yes | each its own |
| When a workspace goes, the desktop and the slide show different pictures | yes | the same |
| A picture with a light and a dark version: only the last one written is kept, for both | yes | the pair |
| GNOME's soft change of picture is taken out for everybody, also for one chosen by hand | read | only at a change of workspace |
| Any address is opened, those of the net too | read | only files of this computer that are there |
| Two screens with workspaces only on the first: the second changes too | read | the second keeps its own |

- `GetExtensionInfo` gives every key of the `metadata.json` that GNOME read when it started (`serializeExtension`): that is how the engine knows whether the extension **that is running** has this part.

## User stories
- As anyone, I see the same as before: each workspace with its picture, also while they slide, in the overview, and after a lock; and better than before: none turns into another halfway.
- As someone who picks a picture in GNOME's Settings, it is that of the workspace where I am.
- As someone who changes the theme, I wait half as long.
- As someone who goes back to 0.7.0, I still have my four pictures.

## Acceptance criteria
- AC1: With four workspaces and four pictures, each shows its own: on the desktop, while they slide (three fingers, the keys, the cube), in the overview and in the app grid; on two screens (the second keeps the first's when only the first has workspaces); after a lock and after logging in. The bar and the dock of Blur my Shell go with it.
- AC2: A picture chosen in GNOME's Settings stays on the workspace in use and on no other, also when it is already that of another one, and is there after logging in again. One with a light and a dark version keeps both, each in its mode.
- AC3: `kinobu-theme set` takes 1.6 s or less in the test VM, from whatever workspace, and no workspace is left with another's picture. No extension is turned off or on by it.
- AC4: An update from 0.7.0 keeps the pictures of each workspace, theirs too. Until they log in again (the update says so already) all the workspaces show one.
- AC5: Who had `workspace-wallpapers` off has one picture everywhere after the update too, until they choose a wallpaper in Seasons.
- AC6: Who turns `workspace-wallpapers` on again, or has it from before in another way, has it in charge: Kinobu's part steps aside while it runs, and no later update turns it off.
- AC7: `kinobu rollback` to 0.7.0 leaves each workspace with its picture, and the update after it too.
- AC8: `kinobu remove` leaves the wallpaper that there was, and nothing of this.
- AC9: With a list that is missing, broken or of another kind, GNOME's own wallpaper is seen and nothing fails. An address that is not of a file of this computer, or whose file is gone, counts as none: the first that there is is seen.
- AC10: A first install does not download `workspace-wallpapers`.
- AC11: The lock and the unlock take what they took (`lock.sh calm`), and stand its trials (`fast`, `odd`).
- AC12: In a slide no frame has a panel without its picture, and the longest stop is of 30 ms or less in the test VM (once they are ready). A hundred changes of workspace in a row write the setting once.
- AC13: The pictures kept ready take a 32nd part of the computer's memory at most (256 MB with 8 GB); what does not fit is read when it is needed, the nearest workspaces first.
- AC14: Timed wallpapers, pictures with transparency and a file that changes on the disk are seen the same on the desktop, in the slide and in the overview.

## Out of scope
- Another way of choosing the pictures: Seasons and GNOME's Settings, as today.
- Not writing `picture-uri` at all: a picture chosen again when it is already the one written gives no signal (tried), so GNOME's setting has to follow the workspace in use. It does it when it rests.
- Smaller copies of the pictures, the size of the screen, to take less memory: ideas.md.
- The other extensions: they cost nothing and are well looked after (facts.md, "A pinch on the touchpad, and what each extension costs").

## How
- **The list**: `~/.local/state/kinobu/wallpapers.json`, `{"each": ["file:///…", ["file:///day", "file:///night"], …]}`, 12 places (`EXTENSION_SLOTS`), `""` for none; `"off": true` when the person does not want it (AC5). The engine and the extension write it, each whole or not at all. Read again before each decision, never from memory.
- **`files/extension/shell@kinobu.os/wallpapers.js`** (`EachWallpaper`, in `extension.js` after `CubeCover`), from the prototype that was tried (`drafts/wallpapers/each.js`, on the author's computer). Its first lines name the author of `workspace-wallpapers`, where it comes from and `SPDX-License-Identifier: GPL-3.0-or-later`; README's line of the licence names it too.
  - **One place decides.** All the wallpapers that GNOME draws (the desktop, the slide, the overview, the lock, Blur my Shell) ask for theirs in `BackgroundManager._createBackgroundActor`. There, and only for the desktop's settings, the `getBackground` of its source gives that of its workspace. Who is being made inside `WorkspaceBackground._createBackground` or `Workspace._init` is of that workspace; the rest follow the one in use. With `InjectionManager`, as `restyle.js`.
  - **The pictures are GNOME's own `Background`**, one for each address (and screen, if it is `.xml`), kept while its workspace has it: they bring the colour behind, the timed ones, the file that changes and a card that loses its memory. Its class is not exported: it is that of what the desktop draws; without its `_loadFile` the part does not start. They are given GNOME's settings without the address (`picture-options` and the three colours alone are heard), and a `schema_id` of their own: GNOME keeps one timed wallpaper for each.
  - **A change of workspace** (`workspace-switched`, `workspaces-reordered`, `notify::n-workspaces`, `workspaces-only-on-primary`): who follows makes its actor again, and `_swapBackgroundActor` leaves out the fade for those alone. Another list, a pick or another mode: with GNOME's fade.
  - **Those who were drawing before the part started** are found by GNOME's own signal: `bg-changed` in the shared `Background` makes each of them ask again.
  - **The lock turns the extension off, and not Blur my Shell**: with the screen locked, the pictures and who draws them wait in the module for the next start (0.5 ms). Turned off for good, everyone goes back to GNOME's, and the pictures are let go.
  - **Ready**: one after another, with low priority, the nearest first, up to a 32nd part of `MemTotal`. What does not fit is let go when it rests, with `set_file(null)` (JavaScript would take minutes), and is not tried again until the list changes.
  - **The setting** is written 2 s after the last change, both keys at once (`delay`, `apply`), and at once when the part stops.
  - A pick: 100 ms after a change of `picture-uri` or `picture-uri-dark`, both are read; if they are not what this part wrote last nor what the workspace in use has, they are its pair in the list.
  - The list comes from the file, with `Watch`. It steps aside (AC6): each changed function and each handler first asks `lookup("workspace-wallpapers@jonathan.aljl.eu")?.state === ACTIVE`, and then goes straight to GNOME's own. Never by taking its changes out while the other runs: they are one over the other.
  - The list as it can be used, which picture a place has, whether a change is a pick, and which ones are kept are functions of `rules.js`.
- **`metadata.json`**: `"wallpapers": true`.
- **The engine** (`look/wallpapers.py`): `PausedExtension`, `wallpapers_of_each`, `WALLPAPERS_EXTENSION` and the text `extension_off` (six languages) go. `each_wallpaper()` reads the file (of a pair, that of the mode in use) and `keep_each()` writes it. `each_is_on()`: the running extension has `state` 1 and `wallpapers`, asked by D-Bus; no answer, or `DCONF_PROFILE`: no.
  - On: only the file is written; the extension puts `picture-uri`. That is what makes a pick and a theme impossible to confuse. Not on: `picture-uri` too, as today without the extension.
  - In `look.left` the list keeps the name that it has now (`/org/gnome/shell/extensions/workspace-wallpapers/workspace-wallpapers`): what is the person's is still known, here and after a rollback.
  - A wallpaper picked in Seasons takes `off` out. `worn()` of Willow asks `each_is_on()`.
- **The update** (`own.wallpapers`, in `blocks/own.py`, before the look): only when the user's version is older than 0.7.1, as `user_themes_step` does. The list goes from its setting to the file and the uuid out of `enabled-extensions`; if it was not there, the file says `off`. **Its folder stays, for a rollback**; 0.7.2 takes it out ([../gaming/tasks.md](../gaming/tasks.md), T0).
- **The rollback** (`rollback.py`, just before `switch`, only to one older than 0.7.1): the list goes back to its setting and the uuid to `enabled-extensions`. If it cannot be done it is a warning, and the rollback goes on.
- `EGO_EXTENSIONS` without it; `adopt.py` still knows its folder while it may be there; `SETTINGS_KEYS` without its key.

## Tasks
- [ ] W1: `wallpapers.js`, its rules in `rules.js` with their tests, `metadata.json` (AC1, AC2, AC6, AC9, AC12 to AC14) `[high]`
  - Check: `test_extension.py`; a new scene, `tests/desktop/scenes/wallpapers.sh`: a list of four, the four seen (the desktop, each frame of a slide by keys, the overview, two screens), one changed by `gsettings` stays on its workspace, a pair, a timed one, a workspace that goes, a broken file; no `JS ERROR` in `shell.log`
- [ ] W2: The engine and Willow's `worn` (AC3, AC5)
  - Files: `look/wallpapers.py`, `look/dress.py`, `look/choice.py`, `look/base.py`, `look/__init__.py`, `willow/settings_tools.py`, `files/i18n/*.json`, `tests/unit/test_apps.py`, `test_willow_tools.py`
  - Check: `bash tests/run`; `TestCutWhileItIsPutOn` keeps what is not of `PausedExtension`
- [ ] W3: The update, the first install and the rollback (AC4 to AC8, AC10) `[high]`
  - Files: `blocks/own.py`, `blocks/desktop.py`, `rollback.py`, `cli.py`, `adopt.py`, `tests/unit/test_blocks.py` (a line in `TestTakenOut`), `test_rollback.py`, `test_remove.py`
- [ ] W4: In the test VM, from `v070` (AC1 to AC14): an update, log in, the four pictures (pictures of the slide and the overview, beside those of before), a theme from the third workspace with its time, a pick with GNOME's Settings, the figures of `drafts/wallpapers/` (stops, writes, memory), Blur my Shell's bar after three locks, `lock.sh calm`, `fast` and `odd`, a rollback and the update again, `kinobu remove`; and a first install from `clean`
- [ ] W5: The documents: `look.md` and `desktop.md` of the skill, README (the licence), AGENTS.md (the layout), themes.md, facts.md, trust.md, quick-lock's D1, rebuild/blocks.md
