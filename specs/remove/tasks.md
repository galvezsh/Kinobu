# `kinobu remove` — tasks

In order; each one leaves Kinobu working and `bash tests/run` green. Read [spec.md](spec.md) and [plan.md](plan.md). The list ([../installed/](../installed/tasks.md)) must be done.

- [x] T1: APT never takes more than it is asked (AC10)
  - Files: `system/apt.py`, `blocks/apps.py` (`remove_unneeded`, `cleanup`), `tests/unit/{fake,test_core}.py`
  - Does: plan.md "APT". `FakeApt` gets `needs: dict[str, set[str]]` (package → what goes with it) and `manual: set[str]`.
  - Check: `yelp` with `ubuntu-desktop-minimal` depending on it stays, with the reason; `geary` with only automatic ones goes; two packages that only together take a third; an `autoremove` that would take `gdm3` is not run.
- [x] T2: One thing put back (AC5, AC6, AC7, AC14)
  - Files: `undo.py`, `system/files.py`, `tests/unit/test_undo.py` (new)
  - Check: one test for each row of the table and each rule of the settings, with what the person changed afterwards; paths refused: `/`, `/usr`, `/etc/passwd/..`, `/home/other/x`, the home itself; a `~/.bashrc` with lines before and after the block is byte for byte the one from before.
- [x] T3: The theme engine takes its files out
  - Files: `apps/theme.py`, `tests/desktop/themes-apply.sh`, `tests/unit/test_desktop.py`
  - Check: in the private session, a home with a `gtk.css` and an icon folder of its own: `set`, two `pick`, `remove` → the same files as before, byte for byte; `own` prints the theme made with `new` and not the factory's wallpapers.
- [x] T4: The steps (AC8, AC9, AC11, AC12, AC13)
  - Files: `blocks/remove.py`, `blocks/__init__.py`, `engine/step.py`, `ui/term.py`, `blocks/finish.py`, `tests/unit/{world,test_remove}.py`
  - Does: plan.md "The steps". `world.py` answers `gpasswd`, `snap remove`, `unmask`, `start`, `npm config delete`, `userdel`, `kinobu-theme own`.
  - Check, on the simulated Ubuntu (which has things of the person's own from the start):
    - install, remove with everything ticked → `snapshot()`, packages, snaps, units, groups and settings equal to the ones before the install, but for `~/.local/state/kinobu`, the packages of `gone`, the account picture and Handy's own settings (each exception written in the test with its reason).
    - install, remove with the default answers → Chrome, VS Code and Handy are there with their sources, the udev rule and ydotool.
    - stopped at each block in turn (a step that raises) and run again → the same end. No download in any of them.
    - `REMOVE_USER` → nothing outside the home changed, no root command, `removed` is there.
- [x] T5: The command (AC1, AC2, AC3, AC4, AC15, AC17, AC18)
  - Files: `cli.py`, `check.py`, `removal.py`, `tests/unit/{test_core,test_remove}.py`
  - Check: `parse` with every form; the items of the question and which are ticked, with sure and not sure programs; Q in the question and in the screen → nothing written and code 4; without a terminal; full disk and no internet → it goes on; `remove user` without `system_dir` → it works; `plan remove` writes nothing; with a list from a lost file (AC15); install → remove → a setting
    changed → install → remove → that setting as it was changed.
- [ ] T6: Who left is left alone (AC16)
  - Files: `tools/launch.py`, `blocks/finish.py`, `cli.py` (the note of `update`), `tests/unit/test_apps.py`
  - Check: with the mark, `user-setup` opens nothing and `sound login` plays nothing; `kinobu user` deletes it.
- [ ] T7: The whole thing in the test VM
  - Does, from `v050`: a second user with their own login; a wallpaper, a shortcut and a package of the person's own.
    1. `kinobu remove user` as the second user → their login is Ubuntu's, also after logging in again; the first one keeps Kinobu.
    2. `kinobu remove` as the first, default answers; restart → Ubuntu's login, start-up screen and desktop (screenshots); Chrome and Handy work; `grep -ril kinobu /etc /usr/local ~ --exclude-dir=.local/state` finds only what the spec says stays.
    3. From `v050` again: everything ticked; restart → the desktop starts, `systemctl --failed` is empty, `apt-get check` is fine.
    4. From `v040`: `./kinobu remove` from the pushed folder.
    5. The power cut while APT removes (`virsh destroy`), start, `kinobu remove` again → it finishes.
    6. `kinobu install` after 2 → no warnings.
- [ ] T8: The documents
  - Files: `README.md` (the command; "Undoing things" becomes: to leave Kinobu, `kinobu remove`; the rows that undo one thing stay), `AGENTS.md` (§3, §4: "what Kinobu adds must be able to go: a new kind of change brings its `undo` and passes T4's test"), `specs/rebuild/core.md` §2, §5, `files/skills/kinobu-system/SKILL.md`, `specs/ideas.md`, `CONTEXT.md`
