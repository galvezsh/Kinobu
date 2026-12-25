# Grove: the tasks
In order; each leaves the tests green. What and why: [spec.md](spec.md). How: [plan.md](plan.md).

## Asleep: the app whole, that nothing opens yet
- [x] G1: A page that lives in any window (AC3, AC7, AC11)
  - Files: `apps/page.py`, `choices.py`, `ripple.py`, `echo.py`, `iris.py`, `seasons.py`, `seasons_wallpapers.py`, `tests/desktop/windows.py`
  - Does: each app is a `Page`; its window of today is `page.Alone` around it. Nothing else changes in them but AC8 and AC9.
  - Check: the tests of the windows of today, with the same answers.
- [x] G2: What is not there (AC8, AC9)
  - Check: `windows.py`: a touchpad that comes and goes; a camera without face unlock.
- [x] G3: The entries of the login, without a window (AC12 to AC20)
  - Files: `apps/startup.py`, `tests/unit/test_startup.py`
  - Check: each odd entry of plan.md §3; and in the test VM, a session that begins with what it wrote.
- [x] G4: Its page (AC12 to AC20)
  - Files: `apps/startup_page.py`, the texts in six languages
  - Check: `windows.py`, case `startup`.
- [x] G5: The window (AC1, AC2, AC5, AC6)
  - Files: `apps/grove.py`, `run.py`
  - Check: `windows.py`, case `grove`: each page, narrow, large letters, by keyboard, a second call on another page. Pictures in the six languages.
- [x] G6: The whole in the test VM, on a real desktop, with nothing of it installed: `tests/vm/grove.sh` (every line `ok`, 2026-12-25; the four apps of today too, and a `kinobu remove` with entries in place)

## In its place: 0.8.0 (before Steam, at the author's word of 2026-12-25)
- [x] G7: The app grid, the icon, the commands and the keys (AC4, AC5): the four `.desktop` files give way to one, in an update too
- [x] G8: The line of the installer (AC10)
- [x] G9: Willow's tool, and its evals (AC21)
- [x] G10: `page.Alone`, the four commands and what is left of the four windows go
- [x] G11: The documents: README, AGENTS.md, the skills, facts.md, trust.md
- [x] G12: The whole trial in the VM (2026-12-25), all right: from 0.7.1, back and again; with face unlock and a face added; from 0.4.0 by 0.7.0, and back; a first install with everybody's files closed (umask 077); a second user; the removal of both, which leaves what 0.7.1's left
