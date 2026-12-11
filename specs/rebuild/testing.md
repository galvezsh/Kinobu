# Kinobu rebuild — tests
Part of [spec.md](spec.md). `tests/run` must pass before every commit (AC21).

## 1. tests/run (seconds, no real system change)
1. `ruff check src tests tools` (rules E9, F, B, the project's pyproject.toml selection).
2. `python3 -m compileall -q src tools tests`.
3. Unit tests: `python3 -m unittest discover -s tests/unit -t .` with the system Python.
4. Whole runs (§3) and themes on a private desktop (§4), skipped with a note when
   `dbus-run-session`, `dconf` or `gsettings` is missing.
5. Data checks carried over from the Bash suite (`tests/unit/test_texts.py`): every key of
   en.json in every language; the skills name no versions, plans or removed commands; word
   limits (note.md ≤ 220, kinobu SKILL.md ≤ 600, kinobu-dev SKILL.md ≤ 1000, kinobu-council
   SKILL.md ≤ 900); nothing says Orkestr; no removed agent named; `shellcheck -x -S style` on
   the shell files (`kinobu`, `tests/run`, `tests/desktop/*.sh`, the scenes).
6. With `KINOBU_TEST_WINDOWS=1` and a display: Gate opens for a moment and no button may start
   with the keyboard focus (`tests/desktop/gate-focus.py`).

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

## 3. Whole runs (tests/unit/test_blocks.py, built)
Whole `install`, a second `install`, `plan`, `update` and `user` runs of every block, with the
real engine and blocks on `tests/unit/world.py`: a FakeSystem that simulates a fresh Ubuntu 26.04
(os-release, groups, systemctl, snap, gnome-shell, gnome-extensions, the installers, apt, the
vendors' keys, release JSON and archives as fixtures). Checked: the second run repeats only
`always` steps; `plan` writes nothing and runs no root command; user runs touch only the home;
no `@MARK@` is left in a written file; the safety cases (a wrong key, an unverified Handy, a bad
GraalVM checksum). This replaced the Bash suite's stubs (`tests/stubs`, removed): nothing real
runs, so no settings database is involved.
Menus: keys are fed to the checklist in `test_core.py`; `tests/pty-run.py KEY... -- COMMAND`
types into a real terminal (for the VM).

## 4. The apps on a real desktop
- `tests/unit/test_desktop.py` runs `tests/desktop/themes-apply.sh` once in a private GNOME
  session: `env -i` with a fake `HOME` and every `XDG_*` folder **before** `dbus-run-session`,
  `KINOBU_TEST_HOME` (the script refuses to run without it), `KINOBU_NO_DOWNLOAD=1`; it applies
  themes, palettes, picks, Papirus' folders and sounds and checks what GNOME and the files got.
  The real `dconf dump /` is compared before and after; the test fails if it changed.
- `tests/unit/test_apps.py`: the theme engine (validate, terminal contrast, stylesheets, own
  themes in a temp home), Wallhaven's query, Willow's links, `kinobu-do` refusals,
  `kinobu-launch user-setup`, the translations.
- By hand when the look changes: `bash tests/desktop/shots.sh SCENE OUT_DIR` (headless GNOME
  Shell, screenshots; scenes in `tests/desktop/scenes/`).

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
