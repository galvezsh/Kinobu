# Kinobu rebuild — architecture (core)
Part of [spec.md](spec.md). Everything here is decided; what is open is marked **Open**.

## 1. Layout of the repository
```
kinobu                      launcher (sh): exec /usr/bin/python3 -I -X utf8 <dir>/src/kinobu/__main__.py "$@"
src/kinobu/
  __init__.py               NAME, APP_ID, VERSION, UPDATES_FROM (the oldest it can update), SUPPORTED_UBUNTU
  __main__.py               puts src/ on sys.path (python3 -I drops it), runs cli.main()
  cli.py                    argument parsing, the modes, exit codes
  errors.py                 KinobuError(code, message, hint); codes E-…; tests assert codes
  paths.py                  Paths: every place Kinobu reads or writes (system and user)
  catalogue.py              the software menus (data): SOFTWARE, MENUS, REPOS, BROWSERS
  selfupdate.py             GitHub releases: find, download, verify, unpack, hand the run over
  ui/term.py                colours, wordmark banner, status lines, step/ok/info/warn, live line
  ui/checklist.py           the full-screen checklist (raw terminal), menus of the software
  engine/step.py            Change, Step, Block, Ctx
  engine/runner.py          the run: lock, log, sudo, blocks → steps → check/apply/verify, summary
  system/                   the ONLY code that runs commands or writes files
    proc.py                 run commands (log + live line), sudo session, background launch
    files.py                write system/user files only on change, managed blocks, JSON edits
    net.py                  downloads (curl with the 0.3.3 options), resume, SHA-256, JSON GET
    apt.py                  locks, wait, install, candidates, upgrade, keys with fingerprints
    dconf.py                dconf read/write/reset/dump/load, many changes as one (together), GVariant string arrays
    ledger.py               the list of what all of them did to the computer (../installed/)
    __init__.py             System: the parts above, snaps, units, groups, the default browser, npm's folder
  sheet.py                  the keys as the person has them now, for Trail and Willow
  adopt.py, listing.py      the list rebuilt from the computer and kept true; `kinobu list`
  blocks/                   what to do, one module per block; each returns a Block
    kinobu.py  apt.py  apps.py  ai.py  voice.py  drivers.py  services.py  shell.py
    desktop.py  look.py  branding.py  shortcuts.py  context.py
  apps/                     the programs installed for every user (GTK 4 + libadwaita)
    seasons*.py  wallhaven.py  willow*.py  tts_worker.py  welcome.py
    keys.py  gate.py (approval window)  notice.py  screenshot.py  i18n.py
  look/                     the theme engine and kinobu-theme, without a window (../themes.md)
  willow/                   Willow without its windows (../willow/plan.md)
  tools/                    commands that are not GUI apps, run through bin/ wrappers
    launch.py (kinobu-launch)  do.py (kinobu-do)  notify.py (kinobu-notify)
    login_screen.py (kinobu-login-screen)  boot_splash.py (kinobu-boot-splash)
files/                      static files installed as they are or rendered (@NAME@ marks are
                            allowed in text files only: .desktop, .service, .md, .list...)
tests/run                   every check (testing.md §1)
tests/unit/                 unittest + fake.py (FakeSystem) + world.py (a simulated Ubuntu)
tests/desktop/              private GNOME sessions: themes applied, screenshots, Gate's focus
tests/vm/                   the test VM's helpers (testing.md)
tools/                      branding generators (unchanged), release.py (builds a release)
specs/                      designs and decisions; themes.md, facts.md, ideas.md
```
0.3.3's `files/apps/*.py` and Bash helpers are now `src/kinobu/apps` and `src/kinobu/tools`;
`kinobu.sh`, `lib/` and the Bash tests are gone (the dev branch keeps them).

## 2. Installed layout (computer)
- `$PREFIX` = `/usr/local` (or `KINOBU_PREFIX`, tests). `SYSTEM_DIR = $PREFIX/share/kinobu`.
- `SYSTEM_DIR/versions/<X.Y.Z>/` = a whole release (launcher, `src/`, `files/`, LICENSE),
  read-only for users. `SYSTEM_DIR/current` → the active version (relative link). Two
  versions are kept: current and the previous one (rollback). One that is newer (an update left at its question) is
  neither counted nor taken out.
- What Kinobu installed: `SYSTEM_DIR/data/installed.json` (the computer's) and `~/.local/state/kinobu/installed.json`
  (each user's): ../installed/plan.md.
- Generated system data: `SYSTEM_DIR/data/shortcuts.tsv`, `SYSTEM_DIR/skills/<name>/` (rendered),
  `SYSTEM_DIR/login/` (built GDM theme), `SYSTEM_DIR/version`. Static files are read in place from
  `current/files/` (themes, i18n, fastfetch logo, taglines, sounds, plymouth frames, login
  background).
- `~/.config/kinobu/removed`: left by `kinobu remove user`; the login then neither sets that user up nor plays sounds.
- `$PREFIX/bin/`: `kinobu`, `kinobu-launch`, `kinobu-notify`, `kinobu-theme`, `kinobu-do`,
  `kinobu-login-screen`, `kinobu-boot-splash`, `kinobu-face`: each a 2-line sh wrapper
  `exec /usr/bin/python3 -I -X utf8 $SYSTEM_DIR/current/src/kinobu/run.py <tool> "$@"` (Ubuntu's Python always, `paths.PYTHON`:
  the first one of the PATH may be a virtualenv's, without `gi`) (run.py puts the
  version's src/ on sys.path and dispatches). The names stay those of 0.3.3, so hooks in the
  users' `~/.claude/settings.json` and their shortcuts keep working across the update.
- Per user: `~/.config/kinobu/` (version, agent, look.toml, voice.json, themes/, `software`: what they chose the last time),
  `~/.local/share/kinobu/` (voice models, wallpapers, sounds), `~/.local/state/kinobu/` (logs,
  dconf backups, terminal accents, lock).

## 3. paths.py
`Paths(prefix: Path, home: Path)` frozen dataclass with every location above as a property;
`Paths.from_env()` reads `KINOBU_PREFIX` and `HOME`. Apps and tools call
`paths.installed()` which derives `SYSTEM_DIR` from their own file location when they run from
`versions/<v>/src` and from `KINOBU_PREFIX`/`/usr/local` otherwise (the repository, tests).
`paths.files()` = the `files/` folder of the running version (repository or installed).
No code is ever rendered.

## 4. The engine
```python
@dataclass(frozen=True)
class Change:        # what a check found different, one line for the user (plan and done)
    text: str

@dataclass
class Step:
    id: str                                  # "apps.vscode-repo": unique, stable (tests, logs)
    title: str                               # plain words, shown on success
    check: Callable[[Ctx], Change | None]    # never changes anything; None = as wanted
    apply: Callable[[Ctx], None]
    optional: bool = False                   # failure → warning + hint, the run goes on
    failed: str = ""                         # optional steps: what could not be done, in place of title in the warning
    hint: str = ""                           # what the user can do when it fails (optional)
    always: bool = False                     # an action run every time (apt update): no verify
    root: bool = False                       # needs sudo: skipped with a note in `user` mode

@dataclass(frozen=True)
class Block:
    name: str; title: str; desc: str         # as 0.3.3's BLOCK_TITLE / BLOCK_DESC
    steps: Callable[[Ctx], Iterable[Step]]   # a generator: later steps see earlier results
    update_desc: str = ""                    # the description in an update run
    extra: bool = False                      # nothing after it needs it: what fails in it is a warning (AC9)
```
`Ctx`: `paths`, `sys` (the System facade, §6), `ui`, `mode` (install | update | user-setup |
user-update | plan), `chosen` (software ids), `hw` (Hardware facts), `run` (warnings,
reboots, next steps, log path, temp dir), `system_writes` (False in user modes).

Runner per step: `change = check()`. None → `ok(title)`. In plan → print `change.text`, count.
Else `apply()`; if not `always`, `check()` again: still different → `VerifyError(E-VERIFY)`
(optional step: warning). Exceptions: from an optional step → warning, `failed:
message (hint)`; from a mandatory one → a warning too when its block is `extra`, which are all but `kinobu`, `apt`, `apps` and `finish`; there, or
without the password, or with the disk full, the run stops (error screen, AC7): a folder of the person's left as root's by a `sudo` must not leave them
without the rest. An error that nobody thought of is the same, with its details in the log. `KeyboardInterrupt`
→ "Stopped: run the same command again to finish" (exit 130), temp files removed, the screen
restored.

Blocks are a fixed list; `install` runs all, `update` runs the update list, `user` runs the
user list (as 0.3.3's PLAN in kinobu.sh `main`). A block whose steps are all `root` is skipped
in user modes with one note.

## 5. The run (runner.py) — order, as 0.3.3's run_plan
1. Parse args → mode. `help`/`version` print and exit. Every other command but `check` stops here (E-TOO-OLD) when
   `SYSTEM_DIR/version` is older than `UPDATES_FROM` or cannot be read as a version (left empty by a power cut, the version is the one `current` points
   at; it is written with `put_lasting`). One of Kinobu's own errors before step 6 is one plain line and exit code 1; one that nobody thought of too, never a
   traceback: the details go to a log. The window of the terminal closed, or the session ended (SIGHUP, SIGTERM), is a Ctrl+C: what was done is in the list.
2. Banner, system check (`check_system`, blocks.md "Check"): failures listed, exit 1.
3. Self-update (only `update`, AC15): may switch version and re-exec the new one.
4. Menus (install, first `user`): software checklist (as 0.3.3's choose_software). The first time, what Kinobu proposes comes ticked; later, what is on the
   computer and what was chosen and could not be put (`paths.software`), not what they refused or took out. `plan` takes what comes ticked without asking;
   the plan of an update names no software. Who may not use sudo, on a computer that is set up, gets the check and the plan of their own part.
5. Confirmation screen: the blocks with their descriptions, the mode's note, Enter / Q.
6. Lock (AC5): `fcntl.flock` on `~/.local/state/kinobu/run.lock`, always, and in a system run on `/run/lock/kinobu.lock` too, because it also writes
   the person's part (`runner.only_one`); held until exit. The second is in a folder of everybody's: it is opened without `O_CREAT` when it is there, or the
   kernel refuses another person's (`fs.protected_regular`), and never through a link. The self-update holds it while it puts a new version in its folder.
   While it runs the computer does not go to sleep by itself (`gnome-session-inhibit --inhibit suspend`, which ends with Kinobu); the screen locks as always.
7. Log + temp dir; downgrade guard against `SYSTEM_DIR/version` (F7); sudo session when
   system writes; dconf backup (the first for good, and the last 10); bootstrap (`curl ca-certificates gnupg` when missing; jq is no longer needed); Kinobu itself.
   `remove` (../remove/plan.md) has its own steps 2 to 5: a check without disk space or internet, which programs go, and
   the screen of what goes and what stays. Its copy of the settings is `removed-<run id>.ini`.
8. Blocks in order. 9. finish (app grid, welcome tour, versions, next steps). 10. Summary.

Exit codes: 0 ok, 1 error, 2 usage, 3 check failed, 4 cancelled, 130 interrupted.

## 6. The System facade (system/)
One object `System` with sub-objects (`proc`, `files`, `net`, `apt`, `dconf`, `ledger`), created once per run. Tests replace it with `FakeSystem` (records
calls, keeps files in a temp root, answers from fixtures). Rules:
- What changes the computer is written down by the method that does it (`files.put`, `apt.install`, `dconf.write`,
  `unit`…), before a package, snap or tool starts installing and after the rest; the runner saves the list after each step.
- What is asked again and again is asked whole and once, until the file it comes from is another one (`files.stamp`): the packages (dpkg's `status`
  and `updates`) and GNOME's settings (`~/.config/dconf/user`, which dconf writes anew at each change). `kinobu plan update`: 234 commands and 1.9 s before, 31 and 0.75 s after.
- Commands are argv lists, never `shell=True`; output to the log; `env` passed explicitly.
- `proc.run(argv, root=False, live=True, check=True, input=None, env=None) -> Result` — `root`
  prefixes `sudo -n`; `live` shows the spinner with the last log line (when stdout is a tty). Nobody answers a command (its input is `input` or nothing);
  what it says that is not UTF-8 comes back as it is; one that cannot be started ends with 127 or 126, one that takes too long with 124.
- `proc.sudo_start()` — `sudo -v` with the terminal as stdin, then a daemon thread `sudo -n -v`
  every 50 s; `sudo_stop()` at exit.
- `files.put(path, data: bytes|str, mode=0o644) -> bool` — system file: compares, writes with
  `sudo -n install -D -m MODE /dev/stdin PATH` when the target is not writable (the content goes by the input, never
  through a file of the person's that something else could change), no-op when `system_writes` is False. `files.put_user(path, data) -> bool` — user file. Both return
  whether they changed something (no global CHANGED).
- `files.put_lasting(path, data, mode, user=…)` — for what a power cut must not leave empty (the list): on the disk
  before it takes its name. `files.install_tree` does the same with a `sync -f` (only the disk where it is) before the swap. The rest does not need it:
  each step compares what there is, so an empty file is written again by the next run.
- `files.block(path, begin, end, content) -> bool` — managed block, `.kinobu.bak` on change.
- `files.edit_json(path, fn) -> bool` — parses (a file with comments is left alone with a
  warning), applies `fn(dict) -> dict`, compares sorted, writes on change in the order and with the indentation it had, `.kinobu.bak`.
- **A file of the person's changed in place** (these two and what `kinobu remove` takes out of them; `change_theirs`): every byte that is not ours stays, also what is not UTF-8
  (`as_text`, `as_bytes`) and the ends of the lines; one that is there and cannot be read is `E-FILE`, never an empty one; a link of theirs stays a link and its file changes; the
  copy is as private as the file; a block whose end mark is missing takes nothing with it.
- `files.temp_dir()` — what is only for now, in `/var/tmp` (`/tmp` is memory, and an unpacked Java is a gigabyte of it); it goes after each step, and one that a
  power cut left goes in a run of another day. `files.beside(path)` — for a command that makes a folder of the user's by itself (`git clone`): next to its place,
  and there only whole and on the disk.
- `net.download(url, dest, sha256=None, resume=False)` — curl with `-q --proto =https -fsSL
  --connect-timeout 20 --speed-limit 10240 --speed-time 60`; without the person's `~/.curlrc` and never without HTTPS, also where a site sends it; `.part` + rename;
  SHA-256 checked and the disk waited for before the rename; mismatch → `KinobuError(E-CHECKSUM)`; it returns the SHA-256 of what arrived.
  **Tried four times, 5 s apart, by Kinobu and not by curl's `--retry`** (which does not try again a connection that is cut, obeys a `Retry-After` of an hour, and with
  `--retry-max-time` ends with 0 and no file): what passes by itself (`CUT`, `BUSY`), each time from where it was (`-C -`). Only 33 and a 416 begin again. Once nothing
  answers, each of the ones that follow asks once: an update without internet does not wait 15 s for each.
- `net.get_json(url)` — small API calls (GitHub, extensions.gnome.org), the same way.
- `check.online` knocks at Ubuntu's servers, or at the proxy of `https_proxy`/`all_proxy` when there is one.
- `apt.there(package)` is not `apt.installed(package)`: one that a cut left unpacked or half configured is there, and `apt.repair` ends it before anything else is
  asked of APT; the list of what was installed keeps it.
- `apt.wait_idle()` — 0.3.3's lock holder from /proc/locks, plain messages, 60 min limit.
- `apt.get(*args)` — `sudo -n env DEBIAN_FRONTEND=noninteractive apt-get -y -q -o
  DPkg::Lock::Timeout=600 -o Dpkg::Options::=--force-confdef -o
  Dpkg::Options::=--force-confold`; `apt.installed(pkg)`, `apt.candidate(pkg)`,
  `apt.reboot_required() -> list[str]` (`/var/run/reboot-required.pkgs`).
- `apt.key_file(url, fingerprints)` — downloads a maker's key and refuses it when it holds any that is not pinned; `apt.key_bytes` gives it as APT wants it. Every `gpg`
  runs with a folder of the run's own (`--homedir`): with the person's it would make them one.

## 7. Terminal UI (ui/)
Same look as 0.3.3 (lib/ui.sh): accent from the theme engine's `terminal-<mode>` file or GNOME's
accent, wordmark from `files/branding/wordmark.txt` with `$1 $2 $3` ring colours, random
tagline; `section`, `line ok/fail/warn/fact`, `note`, `step →`, `ok ✔`, `info ·`, `warn !`;
progress dots per block; the live line (spinner ⠋⠙⠹… + last log line or "N MB downloaded").
`checklist(title, text, step, items) -> (result, picked)`: same keys (↑↓ j k, Space, A, Enter,
B/← back, Q/Esc quit), alternate screen, restored on any exit. Without a terminal: preselected.
`NO_COLOR` and a non-tty stdout disable colours and the live line.

## 8. Self-update (selfupdate.py)
- Source: `https://api.github.com/repos/galvezsh/Kinobu/releases/latest` (no token; on HTTP 403
  rate limit: warning, re-apply installed; on 404, there is no release yet and this one is the latest). Release assets: `kinobu-X.Y.Z.tar.gz`,
  `SHA256SUMS`, and later `SHA256SUMS.asc`.
- Newer = `X.Y.Z` > installed (tuple compare; pre-releases are ignored).
- Verify: the archive's SHA-256 against `SHA256SUMS` and against the asset's `digest` field
  when the API gives one. Signature: when
  `files/release-key.asc` exists in the running version, `SHA256SUMS.asc` must verify with
  `gpgv` against it, else stop (E-SIGNATURE). The key file is added by the owner (it holds the
  owner's key UID; never added by an agent). From then on `tools/release.py` signs with that key and no other, and checks
  the signature as a computer will before it says how to publish.
- Install (built): download to the run's temp folder with the SHA-256, unpack with tarfile's
  `data` filter, check the single top folder holds `src/kinobu/__init__.py` with that version,
  ask sudo, `install_tree` it into `versions/X.Y.Z`, **compare root's copy, file by file, with what the checked archive has
  inside** (its bytes are read once; the folder it is copied from is the person's), then `os.execv` `sh versions/X.Y.Z/kinobu
  update --continued`. The new version's own `kinobu` block switches `current`, rewrites the
  wrappers and prunes old versions, so a run cancelled before that leaves the old one active.
- Only an installed copy updates itself (`installed_prefix() == paths.prefix`): a git checkout
  or an unpacked release run by hand is the version the person chose and is applied as it is.
  `plan` never downloads.
- `kinobu rollback` (../rollback/): the newer version makes the one before it the active one and hands over with `sh
  versions/<older>/kinobu update --restore`, an update without Ubuntu, the apps and the agents, at the end of which what
  only the newer one had added goes. `data/skipped` remembers the version left: `update` asks before bringing it again.

## 9. Errors
`KinobuError(code, message, hint="")`; the codes are in `errors.py`. What the check at the start finds wrong (root, another Ubuntu,
no space, no internet) is a list of plain sentences, all told at once. Messages are plain English for people
new to Linux (0.3.3's texts are the reference). Tests check codes, never texts.

## 10. Rules (AGENTS.md repeats them)
- Python 3.14 on the computer; code must also run on 3.12 (tests use the system Python).
  Standard library only in `kinobu` (installer, tools); `gi` only inside `apps/`.
- Type hints; one-line docstring on every function and class; frozen dataclasses for data.
- Blocks never import subprocess or open files for writing: only `system/`.
- `except Exception` only in the runner (per step) and at the top of each app/tool.
- No secrets or personal data in requests, `User-Agent` (curl's default) or tests.
