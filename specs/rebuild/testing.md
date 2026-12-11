# Kinobu rebuild — tests
Part of [spec.md](spec.md). `tests/run` must pass before every commit (AC21).

## 1. tests/run (seconds, no real system change)
1. `ruff check src tests tools` (rules E9, F, B, the project's pyproject.toml selection).
2. `python3 -m compileall -q src tools tests`.
3. Unit tests: `python3 -m unittest discover -s tests/unit -t .` with the system Python.
4. Integration tests (§3), skipped with a note when `dconf` or a session bus is missing.
5. Data checks carried over from the Bash suite (`git show dev:tests/run.sh`, "Syntax and lint"):
   translations are valid JSON and every key of en.json is in every language; the skills name
   no versions or plans; word limits (note.md ≤ 220, kinobu SKILL.md ≤ 600, kinobu-dev SKILL.md
   ≤ 1000, kinobu-council SKILL.md ≤ 900); nothing says Orkestr; no removed agent named;
   `shellcheck -S style` on the shell files left (`kinobu`, `files/shell/bashrc.sh`).

## 2. Unit tests (tests/unit, FakeSystem)
`tests/unit/fake.py`: `FakeSystem` with the same interface as `kinobu.system.System`:
- files under a temp root (system paths mapped inside it), `put`/`put_user` record writes;
- `proc.run` records argv and answers from a table `{argv prefix: (code, stdout)}`;
- `apt` with sets of installed packages and candidates; `dconf` as a dict; `net.download`
  writes fixture bytes (or fails on request); `hw` facts set by the test.
What to cover, at least:
- engine: check→apply→check; plan prints and applies nothing; optional failure = warning;
  E-VERIFY; always-steps; KeyboardInterrupt handling; lock (second run → E-LOCK).
- cli: modes, legacy aliases, `--manual` refused with its hint, help, version, root refused.
- each block: a fresh computer → the expected changes; a second run → no changes (idempotent);
  user mode → no root steps; the 0.3.3 behaviours listed in blocks.md (one test per bullet
  where it can be checked without the real desktop).
- safety: a checksum mismatch skips with a warning; a key with another fingerprint is refused;
  an unverified Handy (no digest) is not installed; downgrade refused against the system file.
- selfupdate: newer/older/equal, checksum mismatch, offline, developer mode, versions kept (2).
- login screen: stale stamp → rebuild; failed build → alternative removed; missing resource →
  removed.
- the apps' pure logic (theme engine: validate, contrast, palettes, look file; Willow: marks,
  config fallback from qwen to kokoro; notify: event parsing) without GTK.

## 3. Integration tests (tests/integration)
A whole `install` and `update` with the real Python code, real dconf/gsettings on their own
database, and stubs for the system: as the Bash suite did (AGENTS.md §7 rules still hold):
fake `HOME=$(mktemp -d)`, its own prefix (`KINOBU_PREFIX`), `DCONF_PROFILE` with
`user-db:kinobutest` **and** `XDG_CONFIG_HOME` set to the real `~/.config` (dconf's rule),
everything started under `env -i … dbus-run-session` with the fake HOME set **before** the bus.
Stubs (`tests/stubs`, first in PATH): sudo (records, runs nothing… except `install`/`mkdir`/
`ln` inside the prefix), curl, gdbus, git, systemctl, gnome-extensions, xdg-settings, pkill,
pgrep, setsid, fc-list, claude, uv, gpg, update-alternatives. The real settings database is
dumped before and compared after; the test fails if it changed. Never `dconf reset -f /`.
Menus: `tests/pty-run.py KEY... -- COMMAND` (kept from 0.3.3).

## 4. The apps on a real desktop (kept from 0.3.3, paths updated)
`tests/themes-apply.sh`, `tests/desktop-shots.sh SCENE OUT_DIR` (headless GNOME Shell),
`KINOBU_TEST_WINDOWS=1` for Gate's focus check. Run by hand when the apps change.

## 5. The test VM (tests/vm) — AC22
Host: the owner's computer, system libvirt (`qemu:///system`, the user is in the libvirt group).
VM `kinobu-test`: UEFI (OVMF, Secure Boot off), 4 vCPU, 8 GB RAM, 60 GB qcow2 under
`~/VMs/Kinobu-test/`, NAT network `default`, virtio GPU, the official Ubuntu 26.04 Desktop
amd64 ISO (checked against Ubuntu's SHA256SUMS), installed unattended (autoinstall; how it is
fed to the desktop installer is recorded in facts.md once verified).
Test user in the VM: a generic name and password kept in `tests/vm/private.env` (git-ignored)
or generated; ssh key access from the host; GDM autologin so a GNOME session exists.
Helpers `tests/vm/vm.sh`: `create`, `start`, `off`, `snap NAME`, `revert NAME`, `ssh [cmd]`,
`push` (rsync the working tree to `~/kinobu` in the VM), `session CMD` (runs CMD as the test
user inside the GNOME session: `XDG_RUNTIME_DIR=/run/user/<uid>`,
`DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/<uid>/bus`, `WAYLAND_DISPLAY=wayland-0`,
`XDG_CURRENT_DESKTOP=ubuntu:GNOME`, `XDG_SESSION_TYPE=wayland`) under a pty that types the
answers (Enter, the sudo password) with `tests/pty-run.py`.
Snapshots: `clean` (fresh desktop, autologin, ssh), `v033` (clean + Kinobu 0.3.3 from `dev`).
Runs (each from its snapshot; the log copied back to the host for review):
1. clean → `kinobu install` (default software) → reboot → `kinobu plan` shows no changes but the
   always-steps; the login screen, the boot splash, the session sounds, Willow's window open.
2. v033 → this version's `kinobu update` (developer mode) → the 0.3.3 leftovers are gone, the
   look is kept, `kinobu plan` clean.
3. clean + install → a second user created → their login runs `kinobu user` → their part set.
4. clean with the desktop in English → install.
5. Fault injection: cut the network during a download (`virsh domif-setlink … down`), then run
   again → resumes; kill the run during apt → `kinobu install` again finishes.
6. Login-screen fail-safe: replace Yaru's gresource with a changed copy and reboot → rebuilt;
   make the build fail (remove `glib-compile-resources`) and reboot → Ubuntu's login screen.
