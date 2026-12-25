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
| `keptOf(addresses, sizes, room)` | Which ones stay ready: in that order while they fit, the first always; nothing after the first that does not fit, and one that is twice counts once. `sizes` is an object, address → bytes. One whose size is not known yet is the last of them, for nobody knows what fits after it: so the next one to be read is the first of these that is not in memory. |

`isThere`: `Gio.File.new_for_uri(uri)` has a `get_path()` and `query_file_type(NONE)` is `REGULAR`. It is asked only when the list is read.

## 4. The part (`wallpapers.js`, `EachWallpaper`, in `extension.js` after `CubeCover`)
Its first lines: `SPDX-License-Identifier: GPL-3.0-or-later`, and that the idea and the places that it changes are of `workspace-wallpapers`, by Jonathan Lambrechts (corjix), GPL-2.0-or-later, with its address in GitHub. The prototype that it began from is in git (`91b7aa6:specs/wallpapers/prototype.js`).

**What it changes in GNOME**, with one `InjectionManager`:
- `BackgroundManager._createBackgroundActor`: only for `org.gnome.desktop.background`. While the original runs, `this._backgroundSource` is an object whose `getBackground` gives ours, or GNOME's when we have none or when ours fails. The first time, it writes down who the manager is for: the workspace that is drawn around it (`metaWorkspace` or `_workspace` of one of the actors over its container: a panel of a slide has it from the start), or `null` (the one in use).
- `Workspace._init` (its first argument): only says, while it runs, which workspace the overview is making, for nothing around says it yet. The overview's second screen gives `null`: it follows the one in use.
- `BackgroundManager._swapBackgroundActor`: without the fade, only for the managers of a change of workspace. The rest, GNOME's own.

**The pictures** (`Pictures`, which outlives the part during a lock): `Map` of address → `Background` (`"<monitor> <address>"` if it ends in `.xml`). The class is not exported: it is that of the background of a `BackgroundManager` made for nobody (at a login the extensions may start before the desktop has its own); without the methods that are used, the part throws and `extension.js` says it: GNOME stays as it is. Each one is given, in the place of GNOME's settings, an object with:
- `get_string` and `get_enum`, GNOME's; `connectObject` and `disconnectObject`, which hear only `picture-options`, `primary-color`, `secondary-color` and `color-shading-type`: a change of the address is not a change of this picture;
- `schema_id`, one for each: GNOME keeps one timed wallpaper for each name, and two that load at once would both show the last one.

**What happens, and what is done**

| When | What |
|---|---|
| It starts | The desktop's managers are written down as `null`; `bg-changed` is said by each shared `Background` of `_backgroundSource._backgrounds`: whoever was drawing it (Blur my Shell, the overview if it is open) asks again and is known from then on. Without a fade |
| `workspace-switched`, `workspaces-reordered`, `notify::n-workspaces`; `changed::workspaces-only-on-primary` of `org.gnome.mutter` | All those known look at what they should have; who has another makes its actor again, without a fade |
| The list changes (`Watch`), or `color-scheme` | The same, with GNOME's fade |
| 500 ms after starting or after a change, and 100 ms after each one that loads | The next one that is not ready and fits is read, one at a time, `PRIORITY_LOW`; not while GNOME starts nor in a slide |
| One is loaded | Its size is written down, by address. With no texture it is not a picture: it counts as none until the list changes |
| `bg-changed` of one of ours (its file, the colours, the mode) | It is made again when it is asked for; the list is looked at again, for its file may be gone |
| 2 s without any of these ("the rest") | `picture-uri` and `picture-uri-dark` are those of the workspace in use: both at once (`delay`, `apply`), only if they are others. What no workspace has and what does not fit is let go if nobody draws it, not even one that is fading; with the overview or a slide open, 2 s later |
| 100 ms after `changed::picture-uri` or `-dark`, and just before writing them | If it is a pick (§3), it goes into the list for the workspace that was in use when it came. A path is written as an address |
| A screen comes or goes | GNOME makes its managers again, and they ask by the changed function. The timed ones of a screen that is gone go |
| The screen is locked | GNOME turns this extension off, and Blur my Shell not. The setting is written now if it was waiting; the changes to GNOME go; **the pictures and who draws them wait in a variable of the module**, and nobody is touched. The lock's own wallpaper asks GNOME, which finds the picture in memory |
| It is unlocked | It starts with what was waiting: 0.5 ms, nothing is read |
| The session ends (`shutdown` of `global`) | The setting is written with the pair of the first workspace, where the next one begins |
| It is turned off for good | The setting is written now; its changes go; all those known make their actor again, now with GNOME's; the pictures are let go |

Second screens with workspaces only on the first (`workspaces-only-on-primary`): that of the first workspace.

**Memory**: a picture is `width × height × 4 × 4/3` bytes of its texture (`Meta.BackgroundImageCache.get_default().load(file).get_texture()`; of a timed one, those of its moment); the room, `MemTotal` of `/proc/meminfo` / 32. To let one go: `destroy()`, out of the map and `set_file(null, style)`, which frees it now; without the last one JavaScript takes minutes.

## 5. What was found while building it (2026-12-24), and it is tried in `tests/desktop/scenes/wallpapers.sh`
1. **A timed wallpaper with nothing in it never says that it is loaded**, and GNOME's own start waits for the desktop's wallpaper: a black screen at the login. Ours says it (`_updateAnimation` of that one), and then counts as none.
2. **A pick may come in the moment when the setting is written**: `get_string` gives already the new value and `changed` has not come. So what is there is compared with what was written before writing over it.
3. The picture of before, chosen again, was lost in the prototype: what was written last has to be renewed at each pick too.
4. **The lock screen goes without a word to its managers** (`destroy` of the actors alone), and one of them fails when it is looked at: the container's `destroy` takes them out.
5. A `Background` is not destroyed before it is `isLoaded`: GNOME's `_loadFile` goes on after its wait and writes an error. It waits for the next rest.
6. GIO looks for a folder that is missing only every few seconds: the first list of all, in a home without `~/.local/state/kinobu`, is seen late. Kinobu always leaves that folder.
7. **It steps aside** (AC6) while `workspace-wallpapers@jonathan.aljl.eu` is `ACTIVE` (`extension-state-changed`): whoever draws a wallpaper is given GNOME's own, and nothing is written nor taken for a pick. That extension writes in the very `Background` that is on the screen (`set_file`), so ours are let go and read again after it. Our changes to GNOME are never taken out while it runs: they are one over the other. A lock turns off both, which says nothing: without that, the setting was written with our list just before the lock.
   `off` in the list is no list, and a pick is not written in it; nor without the file: it is not made for that.

8. **At the login GNOME begins on the first workspace with the picture that is in its setting**, and the extensions start some 0.9 s later: whoever had logged out from the third saw that one, and then the first's. So at the end of the session (`shutdown` of `global`) the first's is written there, and `Gio.Settings.sync()` waits for it.

## 6. The engine (`look/`)
- `look/wallpapers.py`: `LIST`, the file; `the_list()`, as it is written (`{}`: missing, broken or something else); `each_wallpaper() -> list`, its places (`[]` with `off` too); `write_list(said)`, whole and only if it is another; `each_is_on() -> bool`. `PausedExtension` and all that was of the extension of before went, with the text `extension_off` (six languages).
- `each_is_on()`: `GetExtensionInfo("shell@kinobu.os")` of `org.gnome.Shell.Extensions` gives `state` 1 **and** `wallpapers` true (the extension that is running has this part, and does not wait for the next login), and that of `workspace-wallpapers` is not 1 (AC6). No answer in 3 s, no session, or `DCONF_PROFILE`: no.
- `hang_wallpapers(pictures, left, quiet)`: always writes the list (`left.each`, under the name that it has now, `/org/gnome/shell/extensions/workspace-wallpapers/workspace-wallpapers`: what is the person's is still known, here and after a rollback), with all that is not known in it. `off` goes out only when a wallpaper is chosen in Seasons (`left.picked` has a place): neither an update nor a theme takes it out (AC5). Then:
  - on, and no `off`: neither `picture-uri` nor `-dark` is written: the extension does it. That is what makes a theme and a pick impossible to confuse. `left.note` writes down the first address for both keys, and `picture-options` is looked at as today (`seen_at_all`);
  - not on: `first_wallpaper` puts the first there; what others put there by themselves (`also` of `left.put`) is every address that the list had, both of a pair.
- A pair of the person's is compared whole in `left.each`: a list is not equal to a text, so it stays theirs.
- `current_wallpapers()`: the paths of the list, of a pair that of the mode in use; with the list empty, GNOME's, as before.
- `willow/settings_tools.py`: `worn()` looks at `PICTURE` when `not engine.each_is_on()` or the list has none; the undo of a look puts the list back as it was, with its pairs.
- `look/base.py`: `SETTINGS_KEYS` without the extension's key.

## 7. The update, the first install, going back and removing
**Since 0.8.1 (2026-12-25) what follows about the update and about going back is history**: it updates from 0.8.0 and goes back to 0.8.0, which have Kinobu's own. What was left for a rollback goes:
- `own.old-extension` (`blocks/own.py`), a step of the person's, in an install too: what GNOME kept of the extension, its setting, its folder, and its lines in the list, in this order for a run that is cut. Also from a list that was made again (`sure` false), as the one of the author's desktop computer is.
- Its name goes too from what the list says of GNOME's own lists of extensions: 0.7.1 had written there that it took it out, and a removal of Kinobu would have put it back, with no folder behind.
- It stays with whoever has it on, and so does one that is there and that the list does not know: the person brought it. On is in `enabled-extensions` and not in `disabled-extensions`, as GNOME reads them.
- The step, and what `adopt.py` says of that extension, go once every computer has passed 0.8.1.

- **The update** (`own.wallpapers`, a step of `blocks/own.py`, after `enable_step` and before the look). It is there only for a user whose version (`paths.user_version`) is older than 0.7.1. Its check: the file (`paths.wallpapers`) has something and the uuid is not in `enabled-extensions` (one that was cut in between is ended). Its apply, in this order: without a file, the extension's list goes to it from dconf, on the disk (`put_lasting`), with `"off": true` if the uuid was not in `enabled-extensions`, or was in `disabled-extensions`, or the person had taken the extension out (`ledger.undone`) (AC5); one that was never brought (no internet that day) is as if it were on. Then the uuid goes out of `enabled-extensions`, through `ctx.sys.dconf`. GNOME turns it off at that moment. `optional`: without it there is one wallpaper everywhere, and it is told.
  - **Its folder and its setting stay**, for a rollback; 0.8.1 takes them out ([../gaming/tasks.md](../gaming/tasks.md), T0).
  - The person's yes to it later (AC6): no later update has this step, so none turns it off.
  - Who has Kinobu's own extension off has one wallpaper everywhere, and the note that says what it is needed for names it.
- **A first install**: `EGO_EXTENSIONS` without it. `adopt.py` names it by itself, with its setting, while it may be there: what 0.7.0 installed must still be in a list that is made again, to be taken out one day.
- **Going back** (`rollback.wallpapers_back`, in `switch` once the password was given and before anything else, only to one older than 0.7.1 and with the file there): unless it says `off`, the list goes back to its setting (of a pair, that of the mode in use) and the uuid to `enabled-extensions` (and out of `disabled-extensions`). 0.7.0 then finds it as it left it. The file goes last, always: the update after it reads the setting again. If it cannot be done it is a warning, and the rollback goes on.
  - What cannot be done, because it is 0.7.0's code that runs: the other users of the computer, at their next login, and a rollback started by 0.7.0 itself (a 0.7.1 that does not start). They have one wallpaper everywhere until they turn the extension on, or until the next update, that still has their file.
  - It is written down in the user's list (`ledger.open`, `ledger.save`) as 0.7.0 had it. Without that, the update after it took the uuid for one of the person's (`taken`), and a removal put it back in GNOME's list, or stopped there with an empty one (seen in the VM: `[]` is not a value for dconf).
- **Removing**: the file goes the first (`remove.wallpapers`; specs/remove/plan.md says why), and the old one's folder and setting are in the list of what was installed. An extension that Kinobu brought leaves GNOME's list with its folder (`undo.py`), whatever the list says of it.

## 8. What was tried, and what was not
- **Tried in a GNOME of its own, with one screen and with two** (`tests/desktop/scenes/wallpapers.sh`, 101 things looked at): every row of the spec's table; slides by keys frame by frame, and with the panels that a slide by fingers makes; the overview; picks, also of the picture of another workspace; pairs; `.xml`, transparency, a file that changes, breaks or goes; a lock; a list that is rubbish, addresses of the net; stepping aside for the real `workspace-wallpapers`; the end of a session. With Desktop Cube and Blur my Shell beside it too.
- **Tried in the test VM** (2026-12-24, the figures in facts.md): an update from 0.7.0 with a picture chosen by hand; logging in from another workspace than the first; swipes of three fingers with `tests/vm/touchpad.py`; a theme from the third workspace; picks and pairs; Blur my Shell's bar after three locks; `lock.sh calm`, `fast` and `odd` beside those of 0.7.0; a rollback, in the same session and after a restart, and the update again; a removal after those three, and one by 0.7.0 itself after going back to it; who had the original off (one picture everywhere, until one was chosen in Seasons), and who turns it on again (it is in charge, also after another update and the next login); a first install, which does not download it.
- **Not tried**: a real card (NVIDIA loses its memory in a suspend: mutter reads the pictures again by itself, `gl-video-memory-purged`, read); a real second screen; a real hand.
- **Looked at, and not taken**: keeping them only while sliding (the first slide after a while would have the empty panels again); one `Meta.Background` that changes its file (all those who draw it change at once); copies of the size of the screen (spec, Out of scope).

## 9. Traps
- The test VM starts with GNOME's animations off: `St.Settings.get().uninhibit_animations()` before looking at a slide by keys.
- `Main.sessionMode.connect("updated", …)` left on by a trial that failed brought an old copy back at each lock: `finally`, always.
- Colours are read at a place without windows (`Shell.Screenshot.pick_color`; its answer's last value is the colour), and a locked screen gives black.
- `gjs` does not load a module twice from the same address: a new name for each copy.
- **In the test VM an empty workspace may jump back to the first one**: Ubuntu's desktop icons (`ding@rastersoft.com`) do it, and all that is looked at after it seems wrong. They are turned off before looking.
- The test VM has 8 GB: of four pictures of 5120x2880 three fit (AC13), and the fourth is empty in the first frame of a slide. To measure AC12, pictures of 3840x2160.
