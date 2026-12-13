# Locking and unlocking without the wait (0.5.1)
Status: **approved** (the author, 2026-12-13). The unlock (T1) is built; the rest is not. Small: the tasks are here.

## Goal
Super+L and the password answer at once, close to a plain Ubuntu, without taking out anything the person uses.

## What was measured (test VM, 2026-12-13; median of 10, how long the desktop does not answer)
| | Lock | Unlock |
|---|---|---|
| Ubuntu as it comes | 0.25 s | 0.3 s |
| Kinobu 0.5.0 | 1.6 s | 2.0 s |
| with `restyle.js` (committed) | 1.6 s | 1.0 s |
| and without User Themes and the two searches | 1.2 s | 0.75 s |
| and without weather and wallpapers | 1.1 s | 0.75 s |
| and without the three menus | 0.75 s | 0.7 s |
| **everything kept but User Themes and the searches, and the look changed at once when locking (a prototype)** | **0.7 s** | 0.85 s |

So the number of extensions is not the problem: how many times the look is worked out is. Login: Kinobu's extensions add 1.1 s to it.

As built, 24 of each in one session, the change on and off in turns: the lock from 1.6 to 0.6 s, the unlock from 1.9 to 0.9 s.

## Acceptance criteria
- AC1: In the VM a lock takes 0.8 s or less and an unlock 1 s or less, with everything Kinobu installs turned on.
- AC2: Nothing looks different: the lock screen and the desktop after it are the same as in 0.5.0 (screenshots), and the stylesheets are in the same order.
- AC3: It is as robust as GNOME alone: every trial of [testing.md](../rebuild/testing.md) §5, compared with 0.5.0. If it fails one, T2 does not go in and the rest does.
- AC4: The menus Applications, Places and removable drives, the weather and the wallpapers stay as they are.
- AC5: User Themes is not turned on by Kinobu any more. The update turns it off, only when no theme is chosen in it: nothing is seen, and it is 0.3 s of each lock and unlock. Seasons colours GNOME's panels as before: it never used it.
- AC6: The search of the web and of Snap apps in the overview is off with a new install. An update leaves it as it is: it costs no time, and an update touches only what it needs (the author, 2026-12-13).
- AC7: `kinobu remove` puts the three back as they were.

## How
- **The lock**: GNOME takes the stylesheets away one by one and works out the whole look after each. Just before it starts, Kinobu's extension puts in a new `St.Theme` with only the stylesheets that stay on the lock screen: the look is worked out once, and taking a stylesheet from a theme that does not have it costs nothing. Nothing is freed early: the widgets keep the old theme alive while they point into it (what crashed the first version of the unlock cannot happen).
  - Where: a wrapper of `Main.sessionMode.pushMode`, for `unlock-dialog` only, put back in `disable()`. Not the signal `updated`: GNOME's own handler comes first.
  - A stylesheet goes when its extension does not name `unlock-dialog` in its `session-modes`; also the one of Seasons' colours (`colours.js` must know that it went).
  - Locked and unlocked before the extensions had stopped: at the end of the unlock, an active extension whose stylesheet is missing gets it back, in order.
- **The lists**: `SYSTEM_EXTENSIONS` without the three; the two searches go to `disabled-extensions` (Ubuntu's session turns them on by itself). User Themes goes with a step of the block `own` (`own.user-themes`), which updates run too, deleted when every computer has passed 0.5.1. With `kinobu remove` Ubuntu's come back even if the extensions stay.

## Decisions
- D1: Weather O'Clock and Workspace Wallpapers are not taken into Kinobu's extension: 0.1 s at most, nothing with T2, and their upkeep would be ours.
- D2: Another `kinobu install` turns Kinobu's own extensions on again and leaves the person's as they are, as today: an install sets Kinobu up whole (the author, 2026-12-13). An update does not touch them.
- D3: It is 0.5.1: no new function, only corrections. Willow's big step is 0.6.

## Tasks
- [x] T1: The unlock works out the look once (`restyle.js`), commit `45c7205`
- [x] T2: The lock, the same (AC1 to AC4). Tried against 0.5.0: 60 locks and unlocks, at once, every 50 ms to 2 s, with the password, as in a suspend, and what happens while it is locked
- [x] T3: User Themes and the two searches (AC5 to AC7)
- [ ] T4: The login: whether the same can be done while the extensions start (1.1 s at most to win). Only looked into; it goes in if it passes AC2 and AC3
- [ ] T5: Version 0.5.1: an update from 0.5.0 and a `kinobu rollback` to it, in the VM
- [ ] T6 (the author's): how long a lock and an unlock take on their laptop
