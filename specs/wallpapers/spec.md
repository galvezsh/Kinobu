# The wallpaper of each workspace, in Kinobu's own extension
Status: **built and tried in the test VM** (2026-12-24, for 0.7.1); W8, by hand, is the author's: done on a laptop with Intel graphics, left on one with an NVIDIA card. Agreed by them that day, after the review of the original's code that they asked for. How it is built: [plan.md](plan.md); in what order: [tasks.md](tasks.md). It undoes D1 of [../quick-lock/](../quick-lock/spec.md), which looked only at the time of a lock.

## Goal
Each workspace keeps its wallpaper without the extension `workspace-wallpapers`: one author, one version, for GNOME 50 alone. It is built better than the original, not copied. A theme is put on in half the time, and the faults of the original (below) are not brought along.

## What was found (2026-12-24)
- Its code is **not lost**: the address in its metadata answers 404, but it is in `github.com/jonathan-lambrechts/gnome-workspace-wallpapers`, the same file as the installed one, last touched on 2026-07-25. Licence **GPL-2.0-or-later**: it can go into Kinobu (AGPL-3.0-or-later) as GPL-3.0-or-later, with its author and its licence named.
- Putting on a theme takes 2.7 s in the test VM and 1.3 without it: `PausedExtension` turns it off and on, because it takes any change of `picture-uri` for a pick of the person's.
- **Its code was reviewed line by line beside GNOME 50.1's, and each suspicion tried in the test VM** (four pictures of 5120x2880; figures and causes in facts.md, "A wallpaper for each workspace, from the inside"). So Kinobu takes the idea and the places that it changes, not the way. "Seen": reproduced, or only read in the code.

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
| Two screens with workspaces only on the first: the second changes too | read | the second keeps that of the first workspace |
| Turned off, it puts back GNOME's functions as they were when it started, over whoever changed them later | read | `InjectionManager`, and GNOME's own order |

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
- AC12: Once the pictures are ready, no frame of a slide has a panel without its own, and from the second slide on the longest stop is of 30 ms or less in the test VM (the first one draws them: some 110). A hundred changes of workspace in a row write the setting once.
- AC13: The pictures kept ready take a 32nd part of the computer's memory at most (256 MB with 8 GB: four of 3840x2160, or three of 5120x2880); what does not fit is read when it is needed, the nearest workspaces first.
- AC14: Timed wallpapers, pictures with transparency and a file that changes on the disk are seen the same on the desktop, in the slide and in the overview.

## Out of scope
- Another way of choosing the pictures: Seasons and GNOME's Settings, as today.
- Not writing `picture-uri` at all: a picture chosen again when it is already the one written gives no signal (tried), so GNOME's setting has to follow the workspace in use. It does it when it rests.
- Smaller copies of the pictures, to take less memory: whoever has pictures of 4K has a computer for them (the author, 2026-12-24), and AC13 looks after the rest.
- `org.gnome.desktop.screensaver picture-uri`, which the engine writes: GNOME Shell 50 does not read it (the lock shows the desktop's). It does no harm and stays.
- The other extensions: they cost nothing and are well looked after (facts.md, "A pinch on the touchpad, and what each extension costs").

## Decisions
| | Decided | Why |
|---|---|---|
| D1 | The pictures of the workspaces that there are stay in memory (AC13) | It is what takes the stops and the empty panels away. 170 MB more than the original at rest, 90 less than it in use, with four of 5120x2880. The author agrees with the price |
| D2 | One place decides which picture is drawn, for everybody who draws one | The original changes three, and whoever makes one in another way (another change of the settings, a screen that comes, Blur my Shell) loses it |
| D3 | GNOME's own `Background` draws them, not a bare `Meta.Background` | It brings the colour behind, the timed ones, the file that changes, the time zone and the return from a suspend, without a line of ours |
| D4 | GNOME's setting is written when it rests, not at each change | It wakes up everybody who follows it and writes the whole file of the settings. Never writing it is not possible (Out of scope) |
| D5 | The list is Kinobu's file, not a setting | The engine and the extension share it, and a schema of ours would have to be compiled and taken out |
| D6 | Only files of this computer | An address of the net would be opened at each login, by GNOME, without a question |
