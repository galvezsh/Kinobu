# The screen turning off does not lock the session
Status: **built** and tried in the test VM (2026-12-12; the author asked for it on 2026-12-12). Small: the tasks are here.

## Goal
Someone who leaves for three minutes finds their desktop by moving the mouse, as in Windows. The password is asked after a suspend and after Super+L.

## Acceptance criteria
- AC1: When the screen turns off by itself after the idle time, moving the mouse or pressing a key shows the desktop, without a password.
- AC2: When the computer wakes up from a suspend (by itself, with the power button or by closing the lid), it asks for the password.
- AC3: Super+L locks at once, as today.
- AC4: It comes with a new install and `kinobu user`. An update does not change it: after the first install the settings of the block `desktop` are the person's. `kinobu remove` puts it back.

## How (read in GNOME Shell 50.1's `screenShield.js` and tried in the test VM, 2026-12-12; facts.md)
`/org/gnome/desktop/screensaver/lock-enabled` = `false` and `/org/gnome/desktop/screensaver/ubuntu-lock-on-suspend` = `true`. Ubuntu separates them: the idle screen looks only at the first, the suspend only at the second, and `lock()` (Super+L) at neither.

## Decisions
- D1: Both keys are written, also the one that is already `true` by default, so that the suspend always locks.
- D2: What is lost: if GNOME Shell crashes while locked, it starts again unlocked (`lockIfWasLocked` looks at `lock-enabled`). On Wayland a crash ends the session, so the login screen comes first.

## Tasks
- [x] T1: The two keys (AC1 to AC4)
  - Files: `files/desktop/dconf.ini` (a group `[org/gnome/desktop/screensaver]`), `files/skills/kinobu-system/desktop.md`, `README.md` ("A desktop you already know"), the text of the step `desktop.settings`
  - Check: the unit tests; in the test VM, `idle-delay` 15 s → the screen goes off and comes back without a password, `loginctl lock-session` and Super+L lock, `sudo systemctl suspend` and a key (`virsh send-key`) → locked.
