# The wallpaper of each workspace — how it is built
Read [spec.md](spec.md) first. GNOME's side was read in GNOME Shell and mutter 50.1; the figures are in facts.md, "A wallpaper for each workspace, from the inside".

## 1. How GNOME draws a wallpaper (what this rests on)
- `BackgroundManager` (`ui/background.js`) puts one on the screen: one for each screen of the desktop (`Main.layoutManager._bgManagers`), each panel of a slide (`WorkspaceBackground` of `workspaceAnimation.js`), each workspace of the overview (`WorkspaceBackground` inside `Workspace`, `workspace.js`), each screen of the lock (`unlockDialog.js`) and each blurred copy of Blur my Shell.
- Its `_createBackgroundActor` asks `this._backgroundSource.getBackground(monitor)` for a `Background`, one for all of them (one for each screen if it is `.xml`).
- When a key of the settings, the colour scheme or the file changes, that `Background` says `bg-changed`: the source throws it away, and each manager makes its actor again (`_updateBackgroundActor`), waits for `loaded` and changes one for the other with a fade of 1 s (`_swapBackgroundActor`).
- A picture is in memory only while a `Background` has it.
- With a slide by keys, `workspace-switched` comes once the panels are made; by fingers, at the end of it, and the panels go in that same moment.

## 2. The list: `~/.local/state/kinobu/wallpapers.json`
```json
{"each": ["file:///home/ana/sea.jpg", ["file:///home/ana/day.jpg", "file:///home/ana/night.jpg"], ""], "off": true}
```
- `each`: up to 12 places (`EXTENSION_SLOTS`), one for each workspace in order. An address, two (light and dark), or `""` for none. `off`: only when the person does not want it (AC5); then nothing of this acts.
- The engine and the extension write it, each one whole or not at all (`whole.py`; in the extension `replace_contents` with `REPLACE_DESTINATION`, never half a file). It is read again just before it is written, so that neither loses what the other has just put. A key that is not known is kept.
- `kinobu remove` takes it out already: `blocks/remove.py` leaves in that folder only the logs and the copies of the settings.

## 3. The rules (`rules.js`, tested with node)
| Function | Gives |
|---|---|
| `wallpapersOf(text, isThere)` | The list as it can be used: twelve pairs at most, `[light, dark]`. Not JSON, not a list, or `off`: `[]`. An address counts if it is a text that begins with `file:///` and `isThere(uri)`; of a pair with one bad, the good one is both; with none, `["", ""]` |
| `wallpaperOf(pairs, place, dark)` | The address of a workspace; without one, that of the first place that has it; `""` if there is none |
| `isPick(now, wrote, pair)` | Whether `now` (the two keys of GNOME) is the person's: neither what this part wrote last nor what that workspace has |
| `withPick(each, place, now)` | The raw list with that place changed: `now[0]` alone if both are the same; the places that are missing before it, `""`. A 13th workspace has no place: the list as it was |
| `byNearness(count, here)` | The workspaces, the nearest first: `(4, 2)` → 2, 1, 3, 0 |
| `keptOf(addresses, sizes, room)` | Which ones stay ready: in that order while they fit, the first always; nothing after the first that does not fit, and one that is twice counts once. `sizes` is an object, address → bytes. One whose size is not known yet is the last of them, for nobody knows what fits after it: so the next one to be read is the first of these that is not in memory. The timed ones (`.xml`) are not asked about |

`isThere`: `Gio.File.new_for_uri(uri)` has a `get_path()` and `query_file_type(NONE)` is `REGULAR`. It is asked only when the list is read.

## 4. The part (`wallpapers.js`, `EachWallpaper`, in `extension.js` after `CubeCover`)
Its first lines: `SPDX-License-Identifier: GPL-3.0-or-later`, and that the idea and the places that it changes are of `workspace-wallpapers`, by Jonathan Lambrechts (corjix), GPL-2.0-or-later, with its address in GitHub. It begins from [prototype.js](prototype.js), which has all that follows but §5.

**What it changes in GNOME**, with one `InjectionManager`:
- `BackgroundManager._createBackgroundActor`: only for `org.gnome.desktop.background`. While the original runs, `this._backgroundSource` is an object whose `getBackground` gives ours, or GNOME's when we have none. The first time, it writes down who the manager is for: the workspace that is being made, or `null` (the one in use).
- `WorkspaceBackground._createBackground` (`this._workspace`) and `Workspace._init` (its first argument): only say, while they run, which workspace is being made. The overview's second screen gives `null`: it follows the one in use.
- `BackgroundManager._swapBackgroundActor`: without the fade, only for the managers of a change of workspace. The rest, GNOME's own.

**The pictures**: `Map` of address → `Background` (`"<monitor> <address>"` if it ends in `.xml`). The class is not exported: `Main.layoutManager._bgManagers[0].backgroundActor.content.background.constructor`; without `_loadFile` in it, the part throws and `extension.js` says it: GNOME stays as it is. Each one is given, in the place of GNOME's settings, an object with:
- `get_string` and `get_enum`, GNOME's; `connectObject` and `disconnectObject`, which hear only `picture-options`, `primary-color`, `secondary-color` and `color-shading-type`: a change of the address is not a change of this picture;
- `schema_id`, one for each: GNOME keeps one timed wallpaper for each name, and two that load at once would both show the last one.

**What happens, and what is done**

| When | What |
|---|---|
| It starts | The desktop's managers are written down as `null`; `bg-changed` is said by each shared `Background` of `_backgroundSource._backgrounds`: whoever was drawing it (Blur my Shell) asks again and is known from then on. Without a fade |
| `workspace-switched`, `workspaces-reordered`, `notify::n-workspaces`; `changed::workspaces-only-on-primary` of `org.gnome.mutter` | All those known look at what they should have; who has another makes its actor again, without a fade. The setting is written later |
| The list changes (`Watch`), or `color-scheme` | The same, with GNOME's fade; then those that no workspace has are let go |
| 500 ms after starting or after a change, and after each one that loads (100 ms) | The next one that is not ready and fits is read, one at a time, `PRIORITY_LOW` |
| 2 s without changes of workspace | `picture-uri` and `picture-uri-dark` are those of the workspace in use: both at once (`delay`, `apply`), only if they are others. What does not fit in memory is let go, if neither the overview nor a slide is open |
| 100 ms after `changed::picture-uri` or `-dark` | If it is a pick (§3), it goes into the list for the workspace in use |
| A screen comes or goes | Nothing: GNOME makes its managers again, and they ask by the changed function |
| The screen is locked | GNOME turns this extension off, and Blur my Shell not. The setting is written now if it was waiting; the changes to GNOME go; **the pictures and who draws them wait in a variable of the module**, and nobody is touched. The lock's own wallpaper asks GNOME, which finds the picture in memory |
| It is unlocked | It starts with what was waiting: 0.5 ms, nothing is read |
| It is turned off for good | The setting is written now; its changes go; all those known make their actor again, now with GNOME's; the pictures are let go |

Second screens with workspaces only on the first (`Meta.prefs_get_workspaces_only_on_primary()`): that of the first workspace.

**Memory**: a picture is `width × height × 4 × 4/3` bytes of its texture (`Meta.BackgroundImageCache.get_default().load(file).get_texture()`); the room, `MemTotal` of `/proc/meminfo` / 32. To let one go: `destroy()`, out of the map and `set_file(null, style)`, which frees it now; without the last one JavaScript takes minutes.

## 5. What the prototype does not do yet
1. The list comes by the constructor and `set()`: here, from the file with `Watch`, and a pick is written in it.
2. **It steps aside** (AC6). `aside()` is `Main.extensionManager.lookup("workspace-wallpapers@jonathan.aljl.eu")?.state === ExtensionState.ACTIVE`, or `off` in the list. Then the changed functions go straight to GNOME's, and nothing is written nor taken for a pick. At `extension-state-changed` of that one, and when `off` changes, all those known ask again. Its changes are never taken out while the other runs: they are one over the other.
3. **`picture-options` at `none`**: GNOME draws only the colour then. `getBackground` of ours gives `null`, and GNOME's own is drawn.
4. The sizes are remembered by address until the list changes. The prototype reads one that does not fit, lets it go, and does it again at each rest.
5. One that is there and cannot be read (it is not a picture): once `loaded`, `get_texture()` is `null`. It counts as none until the list changes.
6. A `Background` is not destroyed before it is `isLoaded`: GNOME's `_loadFile` goes on after its wait and writes an error ("Unhandled promise rejection", seen once in the trials). It waits for `loaded`, and then goes.
7. After a change of light and dark, those of the other mode are let go too, 2 s later.
8. The set of those that change without a fade forgets the managers that are destroyed before they change.
9. Its texts, names and comments as the rest of the extension's; `ruff` does not look at it, `node --check` does.

## 6. The engine (`look/`)
- `look/wallpapers.py`: `PausedExtension`, `wallpapers_of_each`, `WALLPAPERS_EXTENSION` and `EACH_WALLPAPER` go, and the text `extension_off` (six languages); `cut` of `hang_wallpapers` with them. New: `LIST`, the file; `each_wallpaper() -> list`, its places as they are written (`[]`: missing, broken or `off`); `keep_each(places)`, which writes them and takes `off` out; `each_is_on() -> bool`.
- `each_is_on()`: `GetExtensionInfo("shell@kinobu.os")` of `org.gnome.Shell.Extensions` gives `state` 1 **and** `wallpapers` true: the extension that is running has this part, and does not wait for the next login. No answer in 3 s, no session, or `DCONF_PROFILE`: no. Asked once in each run.
- `hang_wallpapers(pictures, left, quiet)`: always writes the list (`left.each`, under the name that it has now, `/org/gnome/shell/extensions/workspace-wallpapers/workspace-wallpapers`: what is the person's is still known, here and after a rollback). Then:
  - on: neither `picture-uri` nor `-dark` is written: the extension does it. That is what makes a theme and a pick impossible to confuse. `left` writes down the first address for both keys, and `picture-options` is looked at as today (`seen_at_all`);
  - not on: `first_wallpaper`, as today without the extension; `each` (what others put there by themselves) is every address of the list, both of a pair.
- A pair of the person's is compared whole in `left.each`: a list is not equal to a text, so it stays theirs. That method and its note take texts and pairs.
- `current_wallpapers()`: the paths of the list, of a pair that of the mode in use; with the list empty, GNOME's, as today.
- `willow/settings_tools.py`, `worn()`: `PICTURE` is looked at when `not engine.each_is_on()` or the list is empty.
- `look/base.py`: `SETTINGS_KEYS` without the extension's key.

## 7. The update, the first install, going back and removing
- **The update** (`own.wallpapers`, a step of `blocks/own.py`, after `enable_step` and before the look). Its check: the user's version (`paths.user_version`) is there and older than 0.7.1, and either the file is not there or the uuid is still in `enabled-extensions` (one that was cut in between). Its apply, in this order: without a file, the extension's list goes to it from dconf, with `"off": true` if the uuid was not in `enabled-extensions` or was in `disabled-extensions` (AC5); then the uuid goes out of `enabled-extensions`, through `ctx.sys.dconf`. GNOME turns it off at that moment. `optional`: without it there is one wallpaper everywhere, and it is told.
  - **Its folder and its setting stay**, for a rollback; 0.7.2 takes them out ([../gaming/tasks.md](../gaming/tasks.md), T0).
  - The person's yes to it later (AC6): `check` is only for versions before 0.7.1, so no later update turns it off.
- **A first install**: `EGO_EXTENSIONS` without it. `adopt.py` names it by itself while it may be there: what 0.7.0 installed must still be in the list to be taken out one day.
- **Going back** (`rollback.py`, just before `switch`, only to one older than 0.7.1 and with the file there): unless it says `off`, the list goes back to its setting (of a pair, that of the mode in use) and the uuid to `enabled-extensions`. 0.7.0 then finds it as it left it. The file goes last, always: the update after it reads the setting again. If it cannot be done it is a warning, and the rollback goes on.
- **Removing**: nothing new, but the folder of the old one, which is in the list of what was installed.

## 8. What was tried, and what was not
- **Tried in the test VM and in a GNOME of its own with two screens, with the prototype**: every row of the spec's table; slides by keys frame by frame, with Desktop Cube, and with the panels that a slide by fingers makes (moved by the trial, not by a touchpad); the overview; picks, also of the picture of another workspace; pairs; `.xml`, transparency, a file that changes; three locks; Blur my Shell's bar over each picture; a list that is rubbish, files that are gone, addresses of the net; a hundred changes in a row (698 MB before, 707 after); being replaced while it runs.
- **Not tried**: a real swipe (`tests/vm/touchpad.py`); as a part of the extension (its order with the rest, `Watch`); a real card (NVIDIA loses its memory in a suspend: mutter reads the pictures again by itself, `gl-video-memory-purged`, read); a real second screen; logging out from the third workspace and in again (GNOME starts with its picture, and the first's comes when the extension starts: to be seen that it is not a blink); stepping aside.
- **Looked at, and not taken**: keeping them only while sliding (the first slide after a while would have the empty panels again); one `Meta.Background` that changes its file (all those who draw it change at once); copies of the size of the screen (spec, Out of scope).

## 9. Traps
- The test VM starts with GNOME's animations off: `St.Settings.get().uninhibit_animations()` before looking at a slide by keys.
- `Main.sessionMode.connect("updated", …)` left on by a trial that failed brought an old copy back at each lock: `finally`, always.
- Colours are read at a place without windows (`Shell.Screenshot.pick_color`; its answer's last value is the colour), and a locked screen gives black.
- `gjs` does not load a module twice from the same address: a new name for each copy.
- The test VM has 8 GB: of four pictures of 5120x2880 three fit (AC13), and the fourth is empty in the first frame of a slide. To measure AC12, pictures of 3840x2160.
