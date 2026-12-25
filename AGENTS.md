# AGENTS.md — Kinobu

For AI agents working on this repository. People: read [README.md](README.md). The state of the work
is in `CONTEXT.md` (local to the author's computer, never in git); designs, decisions and verified
facts are in [specs/](specs/).

## 1. What this is

**Kinobu** by **Alberto Gálvez**, AGPL-3.0-or-later: one command, `kinobu`, that turns a fresh
**Ubuntu 26.04 LTS desktop (GNOME on Wayland, amd64)** into an agentic workstation, and keeps it up
to date from its GitHub releases (none before 1.0). It is a **customisation layer over Ubuntu, not an operating
system or a distribution**: never call it one. Python 3 standard library only for the installer and its tools;
GTK 4 + libadwaita (`gi`) only in the apps. It must stay **generic**: no dependency on specific
hardware, on files of the author's computer or on personal data.

The design is in [specs/rebuild/](specs/rebuild/): `spec.md` (requirements and decisions), `core.md`
(architecture), `blocks.md` (what each block does), `testing.md`. Each later feature has its own folder in `specs/`.

## 2. Working with the author

- Talk to them in **Spanish**; **everything in the repository is in English**.
- **Step by step**: explain, propose and wait for a go-ahead before anything beyond a small change.
- Kinobu is for people **new to Linux and the terminal**: plain words on screen, a tidy output.
- **Private data never goes to GitHub**: nothing from the author's computer or from your work
  context in commits, specs, tests or requests. Anything specific to this computer goes in
  `CONTEXT.md` (git-ignored) and the specs point there. Never put an e-mail address or other
  personal data in a request, a `User-Agent`, a test or a log.
- They sign commits themselves (GPG): commit only when asked, never push.
- **One branch, `dev`** (the author, 2026-12-19): everything is built there, in small versions (0.6.1, 0.6.2…), Willow too. The branches of before
  (`willow`, `willow-inside`, `review`) are merged.
- **Never run `kinobu install`, `kinobu update`, `kinobu user`, `kinobu remove`, `kinobu rollback` or a block against the author's
  computer.** `kinobu check` and `kinobu plan` only read and are safe there. Use the tests (§6).
- Verify facts (URLs, formats, paths) against official sources; record them in
  [specs/facts.md](specs/facts.md) with the date and how they were checked.
- **Keep the documents current with every change, unasked**: `README.md` (what Kinobu offers, how
  to use it), this file (layout, rules, tests), the specs (a design or decision changes, a fact is
  verified), `files/skills/*/` (what an agent on an installed computer must know) and
  `CONTEXT.md` (the state; rewrite it, do not append). Tell the author which were updated. Release
  notes are written on GitHub at release time; there is no changelog or roadmap file (ideas for
  later: [specs/ideas.md](specs/ideas.md)).

## 3. Layout

| Path | Purpose |
|---|---|
| `kinobu` | The launcher (sh): runs `src/kinobu/__main__.py` with `python3 -I -X utf8` |
| `src/kinobu/cli.py` | Commands (`install`, `update`, `user`, `rollback`, `remove`, `plan`, `list`, `check`, `version`, `help`), the modes, the run |
| `src/kinobu/engine/` | `Block`, `Step`, `Ctx`, `Change`; the `Runner` (check → apply → check again) |
| `src/kinobu/system/` | The **only** code that runs commands or writes files: `proc`, `files`, `net`, `apt`, `dconf`…; `ledger` is the list of what they did |
| `src/kinobu/{adopt,listing}.py` | That list rebuilt from the computer when it is missing, and without what is gone; `kinobu list` |
| `src/kinobu/{removal,undo}.py`, `blocks/remove.py` | `kinobu remove`: the question and the screen; one thing of the list put back; the steps |
| `src/kinobu/rollback.py` | `kinobu rollback`: the version to go back to and the hand-over to it (`update --restore`) |
| `src/kinobu/blocks/` | One module per block (`kinobu`, `apt`, `apps`, `ai`, `voice`, `drivers`, `gaming`, `face`, `services`, `shell`, `desktop`, `own`, `look`, `branding`, `shortcuts`, `context`, `finish`) |
| `src/kinobu/face.py`, `blocks/face.py`, `files/face/` | Face unlock: Howdy repacked on the computer as `kinobu-face`, with its own PAM profile |
| `src/kinobu/catalogue.py` | The software menus (data) and the vendors' sources with their key fingerprints |
| `src/kinobu/ollama.py` | Ollama put, renewed and served without its installer |
| `src/kinobu/apps/` | The GTK apps (Grove, Willow, Sprout, Trail, Gate), the window that repairs a drive (`repair.py`) and the reader of the screen's text (`screen_text.py`: no window). A big one is in several files: `willow_*.py` |
| `src/kinobu/apps/grove.py` | Grove (specs/grove/), the one window of all the settings: a section for each `Page` (`page.py`), in modules named after the four apps that they were until 0.8.0: the look (`seasons*.py`), the notices (`echo.py`), the touchpad (`ripple*.py`), face unlock (`iris.py`); and what opens at the login (`startup_page.py`, and `startup.py`, with no window) |
| `src/kinobu/look/` | The theme engine and `kinobu-theme` (`command.py`), without a window: a module for each part, none asks for one that is below it, and what the apps use is in its `__init__.py`. In a test, `tests/unit/engine.py` has them all as one |
| `src/kinobu/willow/` | Willow without its windows (the talk, `talk.py`, that decides, and its parts; settings, prompt, Claude Code, hearing, speaking; its tools, the desk that decides which ask first, and the MCP server that brings the calls): no GTK, tested alone |
| `src/kinobu/tools/` | `kinobu-launch`, `kinobu-do`, `kinobu-notify`, `kinobu-login-screen`, `kinobu-boot-splash`, `kinobu-face` |
| `src/kinobu/unseen.py` | The signs of a text that nobody sees, or that turn it round: written as their number (`written`), or out (`without`) |
| `src/kinobu/sheet.py` | The sheet of the keys, with those that the person has now: for Trail and for Willow, no window |
| `src/kinobu/whole.py` | A file of the person's written whole or not at all: what the apps and Willow keep (the installer's own way is `system/files.py`) |
| `src/kinobu/run.py` | What the `$PREFIX/bin` wrappers run: `run.py <tool or app> ARGS`. A window that cannot open is told by it, with a notice (`WINDOWS`) |
| `src/kinobu/selfupdate.py` | `kinobu update`: the latest GitHub release, checked, unpacked, handed the run |
| `files/extension/` | Kinobu's GNOME Shell extension (the theme's colours in GNOME's panels, its other mode when "Dark Style" is pressed (`modes.js`), the touchpad's gestures (the hand that closes and opens is `pinch.js`), the notices about the computer, the blur behind Desktop Cube kept in place, a quicker lock and unlock, a wallpaper for each workspace (`wallpapers.js`, with its rules in `rules.js`), the marking of the screen's text (`marker.js`), Willow's capsule in its place and its door to GNOME, with the windows and the text), installed for every user |
| `files/scroll/` | The small C library behind the touchpad's scroll speed, built on the user's computer |
| `files/` | Static files, read in place from the active version or rendered (`@NAME@` marks only in text files) |
| `tools/` | Generators of the branding (logo, wordmark, splash frames, login background, the session's and the agents' sounds) and `release.py` |
| `tests/` | `run` (all checks), `unit/` (fake system, whole runs), `desktop/` (real GNOME sessions), `vm/` (the test VM), `evals/` (what Willow does with the real model: by hand, it spends the plan) |
| `specs/` | `rebuild/`, `themes.md` (the look's design), `trust.md` (what each thing that runs as root, listens or comes from outside believes: a new one gets its line), `facts.md`, `ideas.md` |

Installed: `$PREFIX/share/kinobu/versions/<X.Y.Z>/` (a whole release, two kept) with a `current`
link, `skills/`, `data/shortcuts.tsv`, `login/`, `version`; eight 2-line wrappers in `$PREFIX/bin`.
Per user: `~/.config/kinobu/`, `~/.local/share/kinobu/`, `~/.local/state/kinobu/` (core.md §2).

## 4. Conventions

- A block yields steps. Each step has a **check** (returns a `Change` or `None`) and an **apply**;
  after apply the check runs again and must return `None` (`E-VERIFY`). Flags: `optional` (a
  failure is a warning, which starts with its `failed`: "X could not be installed"), `always` (an action, not checked again), `root` (skipped in user runs).
  Steps must be repeatable: check before acting, write only on change, keep what is the user's.
- **What the person changed stays changed, and what they took out stays out** (blocks.md, its own section): another value is theirs in an update
  and in an install (`ctx.sys.dconf.theirs`, `ledger.undone`); what is not there any more, only an install puts back (`ctx.left_out`, `unless_out`);
  what is only a beginning is for a user's first time (`ctx.first`). A new step says which of the three it is, with its line in `TestTakenOut`.
- Blocks never import `subprocess` or write files: they go through `ctx.sys`. `except Exception`
  only in the runner and at the top of each app or tool.
- **Everything that changes the computer goes through `ctx.sys`, which writes it down** (`installed.json`,
  specs/installed/): never a bare `apt-get`, `snap`, `systemctl`, `usermod` or `dconf` from a block. A new kind of
  change needs its kind in the list (and in `KINDS`, which list may hold it) and its lines in `adopt.py`; a setting a block writes goes in its `keys()`.
  It is written down **before** the command starts (`ledger.announced`, `files.noted`): a run that is cut must know it.
- **A question that fails is not "nothing"**: what is there is asked with `proc.ask`, which stops when the command cannot say it.
- **What Kinobu adds must be able to go**: a new kind of change brings its `stays` and `undo` (`undo.py`) and passes
  `test_remove.py`, which installs, removes and compares the whole computer. A list is never trusted with a path: `undo.checked`.
- **A version must be able to read what the next one writes** (`kinobu rollback`): in configuration files and in the list, new
  keys are added, the known ones keep their meaning, the unknown ones are ignored and kept. A change that cannot be read back
  says so in its spec, and raises `ROLLBACK_FROM` (`rollback.py`).
- Every download goes through `system.net` (curl with timeouts and retries) and anything run or
  installed as root or as code is verified: a pinned SHA-256, a GitHub digest, or a vendor key
  checked by fingerprint (specs/facts.md lists them).
- What an update must take out or convert has a step of its own in its block, deleted once every computer has passed it;
  `UPDATES_FROM` (`__init__.py`) then names the oldest version that can still update, and `UPDATES_FROM_COMMIT` its last commit, where an older computer is sent. `ROLLBACK_FROM` rises with it. No general migrations mechanism.
- **What the person says yes to is what will be done, whole and letter by letter** (Gate's `notify.asked`; Willow's cards): never a text made shorter, nor the agent's own words for it.
  What nobody would see in it (`unseen.py`, one list for all) is written so that it is in Gate, and taken out of all that goes in or out of Willow.
- **What opens a session or gives root never goes into `common-auth` without a gate of its own** (`files/face/`): Howdy's own profile would
  approve an agent's `sudo` because the person is sitting there. Only `pam-auth-update` writes `common-auth`, never Kinobu.
- The author's camera is never read in a test: face unlock is tried with a pretend one (the test VM's `v4l2loopback`).
- **There must always be a login screen** (`tools/login_screen.py`, blocks.md): what touches its theme ends by asking whether somebody who is not root can read it.
- What goes to a system folder is root's, never the user's (`files.put`, `install_tree`): root runs part of it. Root never reads in a folder of the person's: what it
  installs is handed to it by its input (`proc.feed`, `stdin=`), because a link left in its place would take it to what only it can see.
- Dozens of GNOME settings written one by one just after extensions go off can stop GNOME Shell for ever (facts.md): `with ctx.sys.dconf.together()`.
- A file just written is empty after a power cut in the next half a minute. What cannot be empty (the list, a version of Kinobu) is on the disk
  before it takes its place: `files.put_lasting`, `install_tree`.
- Type hints, a one-line docstring on every function and class; frozen dataclasses for data.
  The installer must run on Python 3.12 and later.
- On screen: `ui.step`, `ok`, `info`, `warn`; command output goes to the log. Words for someone
  who has never used Linux.
- Never touch disks, partitions or GRUB. Never add the user to the `docker` or `libvirt` groups.
  Never change the agents' permission settings (the read-only subagent's `permissionMode: auto`
  is the one exception).
- Do not kill processes by a pattern your own command contains (`pkill -f`), and never stop test
  apps by name: keep their PIDs.

## 5. Common changes

- **Offer an app**: a line in `CATALOGUE` (`catalogue.py`); a new vendor source also needs `REPOS`
  (with its key fingerprint) and its file in `files/apt/`.
- **A package Kinobu itself needs**: in `PROGRAMS` (`catalogue.py`), installed only the first time, not by an update; one
  an update must bring goes also in `ELSEWHERE` and in the block that uses it, with `packages_step`.
- **A shortcut**: `SHORTCUTS` in `blocks/shortcuts.py`, at its end if it is a `launch:`, and keeping to the rule that Trail teaches (its comment); a `launch:<x>` also needs a case in
  `tools/launch.py`; a clash with a GNOME default goes in `RELEASES`; its text, as it is, in `trail` of `files/i18n/*.json`.
- **A text or a language**: `files/i18n/<language>.json` (`en.json` has every key). Which one is used is said in one place, `i18n.language` (and `texts.js` in the extension): the first of the person's that Kinobu speaks.
- **A setting for the person to change**: a row in its section of Grove (`apps/`), whose words are also what somebody types to find it (`Keywords` of `files/apps/grove.desktop`); a new section goes in `SECTIONS` (`grove.py`), `tools/do.py` and `willow/settings_tools.py`.
- **An app of Kinobu's own in the overview**: its `.desktop` and its icon in `files/apps/`, put by its block, and its name in `APPS` (`blocks/own.py`), or a list made again does not know it.
- **A block**: its module in `blocks/`, then `ORDER` and the modes in `blocks/__init__.py`.
- **An agent**: `CATALOGUE` and `AGENT_TOOLS`, `blocks/ai.py`, `blocks/context.py`
  (`AGENTS`), its name in `tools/notify.py`, a row in `files/skills/kinobu-system/agents.md`.
- **The voices' packages**: their versions and the date in the head of `apps/tts_worker.py`, then `uv lock --script src/kinobu/apps/tts_worker.py`, and hear both engines.
- **The logo or wordmark**: `python3 tools/branding.py`, `python3 tools/logo.py`.
- **Oh My Bash**: read what is new since `OMB_COMMIT` (`blocks/shell.py`; github.com/ohmybash/oh-my-bash/compare/OLD...master) before raising it, with its date (`OMB_TIME`). To be looked at in each release.
- **A release**: `VERSION` in `src/kinobu/__init__.py`, tests green, the author commits and tags,
  `kinobu rollback` tried in the test VM from it to the one before,
  then `python3 tools/release.py` builds `dist/` (signed, once `files/release-key.asc` is there: only the author puts it) and prints the `gh release create` line.

## 6. Tests

`bash tests/run` must stay green: ruff, compile, ShellCheck on the shell scripts, the unit tests.
`KINOBU_TEST_WINDOWS=1 bash tests/run` also opens Gate for a moment on the real desktop.

- **Unit tests** (`tests/unit/`) run on `FakeSystem` (`fake.py`): files under a temp root, commands
  answered by rules, nothing real runs. `world.py` simulates a fresh Ubuntu for **whole runs**
  (install, again, plan, update, user) in `test_blocks.py`.
- **The real settings database must never be touched.** `test_desktop.py` applies themes on a
  private GNOME session: a fake `HOME` and every `XDG_*` folder set **before** `dbus-run-session`
  (`env -i …`), because the services it starts take the bus's environment, not the script's; the
  real `dconf dump /` is compared before and after. A dconf database for tests needs
  `DCONF_PROFILE=<file with user-db:kinobutest>` **and** `XDG_CONFIG_HOME`; its name has letters
  only (a dash breaks D-Bus paths and `Gio.Settings.sync()` hangs). Never `dconf reset -f /`.
- **No unit test reaches the computer of whoever runs it** (`tests/unit/__init__.py`, before anything else; `test_willow_borders.py` looks at it): the home and
  the session are nobody's (no bus, no screen, no sound), and of the computer's programs only those in its list start, that read or work in a temporary
  folder. The rest are made up: a program of the test's, or a patch. One wrote over the author's `voice.json` (2026-12-22), another put their theme again
  (2026-12-23). A test that needs a session makes its own, and says so with `PRIVATE`.
- **Never play a test sound with a volume of its own** (`canberra-gtk-play --volume`) on a real desktop: PipeWire remembers it for
  every system sound, and they all go silent (2026-12-12). To check a sound without hearing it, use the test VM.
- **Willow's borders** (`test_willow_borders.py`; specs/willow/plan.md, "Kept easy to change"): no window in `willow/`, the moment of the talk written only by `Conversation.see`,
  programs started only by `process.py`, no class over the guide without its reason, what is Claude Code's own only in
  `claude.py`, and each tool with its row and its level in plan.md.
- **Willow's evals**: `python3 tests/evals/willow.py [automatic | orders | hidden | languages]` after a change of its prompt, of a tool's text or of a
  model; nothing is done on the computer. What passes, and what each run gave: [specs/willow/evals.md](specs/willow/evals.md).
- **The windows opened for real with no screen** (`test_windows.py`, 7 s): `tests/desktop/windows.sh SCRIPT CASE[,CASE…]` gives each case GTK's own server (Broadway, which Ubuntu has with GTK), in a session and a home of nobody's;
  what somebody does in each app is a function of `tests/desktop/windows.py`, which can also leave pictures of it in a folder. A new window, or a fault of one, goes there.
- **Looking at the desktop**: `bash tests/desktop/shots.sh SCENE OUT_DIR` runs a headless GNOME
  Shell with a fake home and takes screenshots (`tests/desktop/scenes/`). Willow's capsule in each of its moments, with nothing real behind:
  `scenes/willow.sh`, or `python3 tests/desktop/willow_scene.py SCENE` on any desktop. What the extension does with the person's text, when it goes wrong: `scenes/hands.sh`; GNOME's "Dark Style": `scenes/dark-style.sh`. The wallpaper of each workspace: `scenes/wallpapers.sh` (its `wallpapers.txt`, every line `ok` and the last `END`; its parts at once, with `KINOBU_PARTS`, a minute). With another extension: its folder in `KINOBU_EXTENSIONS`. With Ubuntu's dock on two screens: `KINOBU_SCREENS="1280x800 1600x900"` and
  `scenes/willow-dock.sh` (its `places.txt`). Grove, page by page, with no camera looked for: `scenes/grove.sh`. How quick and how light Willow is: `scenes/willow-figures.sh` (its
  `figures.txt`; `KINOBU_LEAKS=100` opens and closes it so many times first), to be compared before and after a change inside.
- **A clean computer**: the test VM of testing.md §5 (Ubuntu's own ISO, autoinstall, snapshots).
