# The list of what Kinobu installed — tasks

In order; each one leaves Kinobu working and `bash tests/run` green. Read [spec.md](spec.md) and [plan.md](plan.md).

- [x] T1: The list itself (AC2, AC3, AC6, AC8, AC9)
  - Files: `system/ledger.py`, `paths.py`, `tests/unit/test_ledger.py` (new)
  - Does: `Item`, `merge`, `Ledger`; `Paths.system_list`, `Paths.user_list`, `Paths.own`.
  - Check: an item recorded twice keeps `was` and `version` and takes the new `now`; `merge` with the user adding and removing items between two runs of Kinobu leaves only Kinobu's in `added`; a run without system writes
    does not touch the system's file; a file with `[]`, with broken text or with `"format": 99` → `open` gives it as missing and the file ends as `installed.json.broken`; closed, `record` does nothing.
- [x] T2: The programs with names
  - Files: `catalogue.py`, `blocks/apps.py`, `tests/unit/test_core.py`
  - Does: `Program`, `PROGRAMS`, `base_packages`, `program_of`, `program_name`, `program_desc`; `APT_PACKAGES = base_packages()`.
  - Check: the set of packages is the one of today (written in the test); no package is in two programs; every package any block installs has a program.
- [x] T3: `system/` writes it down (AC1 to AC6)
  - Files: `system/{__init__,files,apt,dconf}.py`, `engine/{step,runner}.py`, `apps/theme.py` (`SETTINGS_KEYS`), every block that runs `apt.get("install"|"remove"|"purge")`, `snap install`, `systemctl`, `usermod`, `xdg-settings set`, `npm config set`
    (`common`, `apps`, `ai`, `services`, `branding`, `context`, `desktop`, `shell`, `look`, `drivers`), `tests/unit/{fake,world}.py`, `test_blocks.py`
  - Does: plan.md "Interfaces". The unit `kinobu-logout-sound.service` goes through `System.unit("enable", …, scope="global")`. `shell.install_font` and `omb_step` record their folder as `tree`; `extension_step` its uuid.
    `world.py` starts with one program of the menus, one extension, one setting and one `~/.bashrc` of the user's own.
  - Check: `TestLedger.test_everything_is_written_down`: files, packages, snaps, units, groups and settings before and after a whole install; every difference is in the list or under `Paths.own`, and what the user had is not. Out of it, each with its reason in the test: Handy's settings, the account picture and
    what each vendor's installer leaves in `~/.local/bin` (it is the `tool`). After a step that
    raises halfway, the list on disk has what it did. `grep -rnE '"(snap|usermod|systemctl|xdg-settings)"' src/kinobu/blocks` only finds reads.
- [ ] T4: Keeping it true, and rebuilding it (AC7, AC8)
  - Files: `cli.py` (`apply`), `adopt.py`, `blocks/{desktop,shell,own,shortcuts}.py` (`keys`), `tests/unit/test_ledger.py`
  - Check: install, delete both lists, `adopt` → the same `(kind, name)` as the recorded ones for `file`, `tree`, `link`, `block`, `json`, `extension`, `unit`, `choice` and `setting`, and the same `was` in the settings; programs are not sure; a package marked automatic is not in it.
    Remove a package and a file by hand → the next run takes them off. A fresh computer with `gimp` and `claude` of the person's own → neither is in the list after the install.
- [ ] T5: `kinobu list` (AC10, AC11, AC12)
  - Files: `listing.py`, `cli.py` (`COMMANDS`, `usage`, `parse`: `all` is only for `list`, `run_command` before the banner), `tests/unit/test_ledger.py`
  - Does: the help's line: `list       Show what Kinobu has put on this computer ("kinobu list all": every file and setting)`.
  - Check: after an install in the simulated Ubuntu the sections and one line of each; without Kinobu; without the list; no command run as root and no file written.
- [ ] T6: The whole thing in the test VM
  - Does: from `clean`: install, `kinobu list`, `kinobu list all`. From `v040`: update, `kinobu list`.
  - Check: on `clean`, the packages of the list are the ones facts.md names for a fresh install, and none of those that were in Ubuntu; on `v040` the programs are under "may be older than Kinobu"; a package removed with `apt` by hand
    leaves the list after `kinobu update`. Keep the first one as the snapshot `v050`.
- [ ] T7: The documents
  - Files: `README.md` (the table of commands), `AGENTS.md` (§3 layout; §4: "everything that changes the computer goes through `ctx.sys`, which writes it down; a new kind of change needs its kind in the list, its `undo` and its line in `adopt`"; §5: a package goes in
    `PROGRAMS`), `specs/rebuild/core.md` §1, §2, §6, `files/skills/kinobu-system/SKILL.md` and `software.md` ("What Kinobu installed: `kinobu list all`; what is not there was the user's or Ubuntu's"), `CONTEXT.md`
