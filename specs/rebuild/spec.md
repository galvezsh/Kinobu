# Kinobu rebuild — requirements
Status: approved (owner, 2026-12-11). Architecture: [core.md](core.md). Blocks: [blocks.md](blocks.md).
Tests: [testing.md](testing.md). Work order: [tasks.md](tasks.md). Facts: [../facts.md](../facts.md).
What only served the step from 0.3.3 (AC17, D4) was taken out in 0.5.0: [../cleanup/](../cleanup/spec.md);
what served the versions before 0.7.0, in 0.7.1: [../cleanup-070/](../cleanup-070/spec.md); before 0.8.0, in 0.8.1: [../gaming/tasks.md](../gaming/tasks.md), T0.

## Goal
One command turns a fresh Ubuntu 26.04 LTS desktop (GNOME on Wayland, amd64) into Kinobu's
agentic workstation, keeps it up to date from Kinobu's GitHub releases, and never leaves the
system half-configured. The installer is rebuilt in Python because the Bash 0.3.3 one worked
but could not be made safe enough for many people: it had no real update channel, untested
whole runs, unverified downloads run as root and a list of language traps every change risked.
The rebuild puts **safety** (verified downloads, fail-safe system changes, nothing lost) and
**stability** (re-runs safely, fails loudly and in plain words, tested whole in a VM) before
features. The GTK apps (Seasons, Willow, Gate, Sprout, the cheat sheet) are kept: they are the
product and already Python.

## Why (findings of the 0.3.3 review, 2026-12-11)
- F1 `kinobu --update` ran the installed copy, which only reinstalled itself: no update ever
  reached a computer without the git folder.
- F2 No whole run was ever made on a clean computer (all tests used stubs).
- F3 Downloads installed as root without any check: Handy's latest .deb, Chrome's and LM
  Studio's .deb, the GraalVM tarball (empty checksum), llama.cpp and the voice models; APT signing
  keys were downloaded without checking their fingerprint.
- F4 One failed download from extensions.gnome.org stopped the whole setup.
- F5 A kernel installed by the system upgrade was never reported as needing a restart.
- F6 Two runs at the same time were possible (the login entry's `kinobu --user` and a manual one).
- F7 The "never downgrade" guard read the user's version instead of the system's.
- F8 The error screen always said `--install`, also for `--update` and `--user`.
- F9 Code of the apps was filled in by text replacement (`@SYSTEM_DIR@`): fragile, untestable.
- F10 The login-screen theme was rebuilt by an apt hook on every dpkg run; a stale copy after a
  GNOME Shell upgrade could break the login screen (Kinobu removed or the hook skipped).
- Small: wrong "changed" report of kinobu-notify, a stale comment on the boot splash, unused
  imports, `kinobu-do volume 08` (Bash octal), `CONTEXT.md` missing.

## Users
- People new to Linux and to the terminal: one command, plain words, nothing to configure.
- Other users of a computer already set up: their part at their first login, no password.
- The owner and contributors (often through AI agents): a codebase that is easy to change
  safely, with tests that catch mistakes before a VM run.

## User stories
- As a new user, I want to see what Kinobu will change before it changes anything, so that I
  trust it with my computer.
- As a new user, I want a failed or interrupted run to be fixed by running it again, so that a
  cut in the internet never leaves my computer broken.
- As a user, I want `kinobu update` to bring me the latest published Kinobu, checked, so that I
  never need git or the command line beyond that.
- As a user, I want my look, my settings and my own files kept on every update.
- As another user of the computer, I want my part set up at my first login without a password.
- As the owner, I want every change of the installer covered by tests that run in seconds, and
  whole runs in a VM before a release.

## Acceptance criteria
Command line
- AC1: `kinobu` (a small launcher) runs `python3 -I -X utf8` on Kinobu's code; commands:
  `install`, `update`, `user`, `check`, `plan`, `version`, `help` (no option = help). The 0.3.3
  options (`--install`, `-i`, `--update`, `-u`, `--user`, `--check`, `-c`, `--version`, `-v`,
  `--help`, `-h`) keep working as aliases; `--manual` is gone (it says so and points to `plan`).
- AC2: Must be run as the normal user from the GNOME session; root is refused, with a
  plain message. `check` and `plan` change nothing and never ask for a password.
- AC3: `plan` lists, block by block, every change `install` (or `update` on a computer already
  set up) would make now, without downloading packages or asking for sudo.
Running
- AC4: Blocks run in a fixed order; each step checks, changes only what differs, then checks
  again: a change that did not hold stops the run with E-VERIFY (or a warning when the step is
  optional). A second run right after a successful one reports no changes, apart from the
  always-run actions (apt update/upgrade, snap refresh).
- AC5: One run at a time: a lock (system lock for runs that write the system, a user lock
  otherwise) stops a second run with a plain message (E-LOCK).
- AC6: sudo is asked once, at the start, only when the run writes the system; it is kept alive
  and never asked in the middle of a command. `user` never asks for a password.
- AC7: Every command's output goes to the run's log (`~/.local/state/kinobu/<run>.log`); the
  screen shows one live line. On failure: the block, the step, the last log lines, the log's path
  and the exact command to try again for the mode that failed.
- AC8: An interrupted run (Ctrl-C, power cut, a cut in the internet) is fixed by running the same
  command again; partial downloads resume; nothing half-unpacked ever looks installed.
- AC9: A warning never stops the run: vendor downloads, extensions, agent installers and the
  look fail with a warning and a hint; only the base (bootstrap, apt) and Kinobu itself are fatal.
- AC10: The end shows warnings, reboot reasons (drivers, new extensions, `adm` group, and
  `/var/run/reboot-required` after the upgrade) and next steps, as 0.3.3 did.
Safety
- AC11: Every download that runs or installs as root or as code is verified: a pinned SHA-256
  in the code (GraalVM, the Nerd Font, the look packs, Willow's models), GitHub's asset digest
  read at install time (Handy: no digest, not installed), or the vendor's signed APT repository.
  APT keys are checked against pinned fingerprints before they are written. A mismatch skips
  that software with a warning. Exceptions, accepted by the owner: Google Chrome's and LM
  Studio's `.deb` files have no published checksum (they change in place); they are installed
  only when `dpkg-deb` reads the expected package name, and Chrome's then comes from Google's
  signed repository on later updates. APT gets a copy of root's of each `.deb`, compared with what was checked. The vendors' installers (Claude Code, uv) are run as
  the user, never as root, from the vendor's HTTPS site, as the vendors document. Ollama, which is for the whole computer, is
  its release on GitHub, checked as Handy's is, and not its installer, that would be root's. Oh My Bash
  is brought at one commit that the code names (since 2026-12-24, at the author's word): git checks it by its checksum. GNOME's extensions
  (which GNOME updates) come from extensions.gnome.org, only by HTTPS: it publishes no checksum.
- AC12: No secret, e-mail or personal data in requests, logs or the repository.
- AC13: Kinobu never touches disks, partitions or the boot loader, never adds the user to the
  docker or libvirt groups, and never changes the agents' permission settings (the one exception:
  the read-only subagent's `permissionMode: auto`).
- AC14: System changes that could keep the computer from starting or logging in are fail-safe:
  the login screen theme and the boot splash fall back to Ubuntu's own when their sources change
  and cannot be rebuilt (details: blocks.md "Look").
Updates
- AC15: `kinobu update` asks GitHub for the latest release; when it is newer than the installed
  one it downloads the release archive, checks its SHA-256 (and its signature once the release key
  exists), unpacks it as a new version next to the current one, switches to it, and the new
  version runs the update. The previous version is kept for `kinobu rollback`.
- AC16: Without internet or a newer release, `update` re-applies the installed version and says
  so. Run from a git checkout, `update` installs that checkout (developer mode) and says so.
- AC17: A computer set up by 0.3.3 is updated in place: the old files Kinobu owned and no longer
  uses are removed (the list is in blocks.md "Kinobu itself"), the user's look, voice settings
  and Claude Code settings are kept.
Users
- AC18: The login entry opens `kinobu user` in a terminal when the system's Kinobu version and
  the user's differ; `user` sets up (or updates) only the user's part, with the same blocks code.
Apps
- AC19: The apps run from the installed version's package with no text replacement in code; the
  paths come from one module (`kinobu.paths`). Every app text exists in every language file.
- AC20: Willow keeps Kokoro and Piper; Qwen3-TTS and llama.cpp are gone (a config that chose
  `qwen` falls back to Kokoro; the leftover model files are removed from the user's data).
Quality
- AC21: `tests/run` passes before every commit: ruff, compileall, the unit tests (a fake system:
  no real command runs) and the isolated integration tests (fake HOME, own prefix, own dconf
  database; the real settings compared before and after).
- AC22: Before a release, whole runs pass in the test VM: a clean install, an update from 0.3.3,
  a second user, and a desktop in English (testing.md).

## Out of scope
- Other distributions or Ubuntu versions (a newer Ubuntu gets a warning, not a refusal, as now).
- Agents other than Claude Code (the code keeps one list per agent so they can be added back).
- The "Willow drives the full agent by voice" feature and `kinobu-assets` (after the rebuild).
- The bugs the owner found in daily use of 0.3.3: collected after the rebuild (CONTEXT.md).

## Decisions (owner, 2026-12-11)
- D1: Python 3 (Ubuntu's own; 3.14 on 26.04), standard library only for the installer; the apps
  keep python3-gi (GTK 4, libadwaita), which the installer installs. No pip, no venv for Kinobu.
- D2: Desired-state engine: block → steps; check never changes anything; apply is
  followed by check again. Blocks never run commands themselves: only `kinobu.system` does.
- D3: Updates through GitHub releases: archive + SHA-256 (+ signature once the owner adds the
  release key). Installed versions side by side under `$PREFIX/share/kinobu/versions/`, the active
  one through the `current` link; one previous version kept.
- D4: Qwen3-TTS (and llama.cpp) and `--manual` are removed. `plan` replaces part of `--manual`.
- D5: The login-screen theme stays, applied fail-safe: no apt hook; a system service before the
  display manager checks the built theme against Ubuntu's current one at every boot, rebuilds it
  or falls back to Ubuntu's; a path unit rebuilds it when Ubuntu's theme changes while running.
- D6: Documentation: README.md (people), AGENTS.md (agents: layout, rules, tests; short),
  CONTEXT.md (state; local, git-ignored), specs/ (designs, decisions, facts). CHANGELOG.md,
  ROADMAP.md, GUIDE.md and docs/ are removed (open ideas kept in specs/ideas.md); release
  notes are written on GitHub at release.
- D7: Everything else behaves as 0.3.3 did (blocks.md says where it changes). The decisions of
  0.3.3 still hold (AGENTS.md §6 of dev, now in blocks.md "Carried-over decisions").
- D8: Private data: nothing about the owner's computer or work in the repository; specs are
  generic and point to CONTEXT.md for anything local.
