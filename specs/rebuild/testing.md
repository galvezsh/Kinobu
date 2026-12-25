# Kinobu rebuild — tests
Part of [spec.md](spec.md). `tests/run` must pass before every commit (AC21).

## 1. tests/run (seconds, no real system change)
1. `ruff check src tests tools` (rules E9, F, B, the project's pyproject.toml selection).
2. `python3 -m compileall -q src tools tests`.
3. Unit tests: `python3 -m unittest discover -s tests/unit -t .` with the system Python.
4. Whole runs (§3) and themes on a private desktop (§4), skipped with a note when
   `dbus-run-session`, `dconf` or `gsettings` is missing.
5. Data checks (`tests/unit/test_texts.py`): every key of
   en.json in every language; the skills name no versions, plans or removed commands; word
   limits (note.md ≤ 220, kinobu-system SKILL.md ≤ 600, kinobu-dev SKILL.md ≤ 1200, kinobu-council
   SKILL.md ≤ 1000); nothing says Orkestr; no removed agent named; `shellcheck -x -S style` on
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
- cli: modes, old options refused, help, version, a Kinobu too old to update, root refused.
- each block: a fresh computer → the expected changes; a second run → no changes (idempotent);
  user mode → no root steps; what blocks.md says of it, where it can be checked without the real desktop.
- safety: a checksum mismatch skips with a warning; a key with another fingerprint is refused;
  an unverified Handy (no digest) is not installed; downgrade refused against the system file.
- selfupdate: newer/older/equal, checksum mismatch, offline, developer mode, versions kept (2).
- login screen: stale stamp → rebuild; failed build → alternative removed; missing resource →
  removed.
- the apps' pure logic (theme engine: validate, contrast, palettes, look file; Willow: marks,
  config kept; notify: event parsing) without GTK.

## 3. Whole runs (tests/unit/test_blocks.py, built)
Whole `install`, a second `install`, `plan`, `update` and `user` runs of every block, with the
real engine and blocks on `tests/unit/world.py`: a FakeSystem that simulates a fresh Ubuntu 26.04
(os-release, groups, systemctl, snap, gnome-shell, gnome-extensions, the installers, apt, the
vendors' keys, release JSON and archives as fixtures). Checked: the second run repeats only
`always` steps; `plan` writes nothing and runs no root command; user runs touch only the home;
no `@MARK@` is left in a written file; the safety cases (a wrong key, an unverified Handy, a bad
GraalVM checksum). Nothing real runs, so no settings database is involved.
What a step says when it fails, in all those runs and in a removal: `tests/unit/test_failed.py`.
Menus: keys are fed to the checklist in `test_core.py`; `tests/pty-run.py KEY... -- COMMAND`
types into a real terminal (for the VM).

## 4. The apps on a real desktop
- `tests/unit/test_desktop.py` runs `tests/desktop/themes-apply.sh` once in a private GNOME
  session: `env -i` with a fake `HOME` and every `XDG_*` folder **before** `dbus-run-session`,
  `KINOBU_TEST_HOME` (the script refuses to run without it), `KINOBU_NO_DOWNLOAD=1`; it applies
  themes, palettes, picks, Papirus' folders and sounds and checks what GNOME and the files got.
  The real `dconf dump /` is compared before and after; the test fails if it changed.
- `tests/unit/test_windows.py` opens the windows with no screen (2026-12-23): `tests/desktop/windows.sh` starts GTK's own server
  (`gtk4-broadwayd`, of `libgtk-4-bin`, which GTK itself needs in Ubuntu) in a session and a home of nobody's, and a function of
  `tests/desktop/windows.py` for each app opens it by its own `main`, uses it and prints what it saw; what GTK complains of is seen
  too. Nobody looks at that server, so there are no frames: each thing is given its place by hand before it is drawn.
- `tests/unit/test_willow_calendars.py` runs Willow's calendar over GNOME's own (Evolution Data Server) in the same way, with a
  bus that has its two services and no other: no account of anybody's is reached. The other tests have pretend calendars
  (`pretend_calendar.py`).
- `tests/unit/test_apps.py`: the theme engine (validate, terminal contrast, stylesheets, own
  themes in a temp home), Wallhaven's query, Willow's links, `kinobu-do` refusals,
  `kinobu-launch user-setup`, the translations.
- By hand when the look changes: `bash tests/desktop/shots.sh SCENE OUT_DIR` (headless GNOME
  Shell, screenshots; scenes in `tests/desktop/scenes/`).

## 5. The test VM (tests/vm) — AC22
Host: a computer with system libvirt (`qemu:///system`) and a user in the `libvirt` group (no
sudo needed). Everything of the VM (disks, Ubuntu's image, the ssh key, the generated password
in `private.env`) lives in `$KINOBU_VM_DIR` (default `~/VMs/Kinobu-test`), never in the
repository. On a new host: Ubuntu's image and its `SHA256SUMS` go there first, and libvirt's user has to be let through the home folder,
which Ubuntu makes private (`setfacl -m u:libvirt-qemu:--x ~`: it can pass, not look; `setfacl -x u:libvirt-qemu ~` takes it back).
VM `kinobu-test`: UEFI (OVMF, Secure Boot off), 4 vCPU, 8 GB RAM, 60 GB qcow2, NAT network
`default`, virtio GPU, the official Ubuntu 26.04.1 Desktop amd64 image checked against Ubuntu's
`SHA256SUMS` (itself checked with `gpgv` against `ubuntu-archive-keyring.gpg`).
Unattended install (`tests/vm/user-data.yaml`): the image's kernel booted directly by
virt-install (`--location ISO,kernel=casper/vmlinuz,initrd=casper/initrd`) with `autoinstall
ds=nocloud`, and the autoinstall config on a `CIDATA` disc; user `tester`, ssh by key, GDM
autologin and GNOME's first-login tour skipped so a session exists.
The disks grow as they are filled (some 10 GB `clean`, 5 to 10 each snapshot): `create` asks for 25 GB free and `start` for 12.
Snapshots are qcow2 overlays, not libvirt snapshots (internal snapshots refuse UEFI VMs):
`clean.qcow2` ← `<name>.qcow2` ← `run.qcow2` (the disk the VM uses).
Helpers `tests/vm/vm.sh`: `create [LOCALE KEYBOARD]`, `start`, `off`, `ip`, `state`, `snap NAME`,
`revert NAME`, `ssh [CMD]`, `push [REF]` (the working tree, or the commit REF, to `~/kinobu`,
without `.git` or `CONTEXT.md`; with `KINOBU_VM_VERSION=X.Y.Z` the copy says it is that version), `session CMD` (CMD in the user's GNOME
session environment over `ssh -tt`, answered by `tests/vm/answer.py`: Enter at questions and
menus, the password at sudo's prompt; the output kept in `last-run.log`), `shot FILE.png`.
Hardware it does not have, as root in the VM: `tests/vm/touchpad.py 3:-40:0` swipes on a touchpad made with
`/dev/uinput` (Ripple), and `p4:1:0.4` closes the thumb and three fingers; `tests/vm/upower.py`, with `upower.service` masked, is a battery and a charger that say
what they are told (Echo); `tests/vm/fakeusb.py fast|usb2|hub|billboard`, left running, is a USB device that
`tests/vm/attachusb.py` plugs in (after `modprobe vhci_hcd`; Echo's slow port). A USB drive is a raw image plugged in with
`virsh attach-device`; an NTFS one with the dirty bit set is a drive pulled out of Windows. QEMU's `nvme` device with
`smart_critical_warning` (`qom-set`) is a failing disk: UDisks sees it at its next check, or at once with `SmartUpdate`.
GNOME keeps a notice on screen, and the next ones waiting, until the pointer moves: move it when counting them. To read GNOME
Shell's own state, a drop-in of `org.gnome.Shell@.service` in the VM starts it with `--unsafe-mode`
(`org.gnome.Shell.Eval`): never on a real computer. The idle time is set to 0 first: a locked screen turns
the extension off. Useful there: `Main.screenShield.lock(true)` and `.deactivate(false)`; power saving through
`Main.panel.statusArea.quickSettings._powerProfiles.quickSettingsItems[0]._proxy.ActiveProfile` (over ssh it is
not allowed); and a workspace switch held halfway for a screenshot, with `_switchWorkspaceBegin(tracker, 0)`,
`_switchWorkspaceUpdate(tracker, 0.4)` and `_switchWorkspaceEnd(tracker, 250, 0)` of `Main.wm._workspaceAnimation`,
where `tracker` is `{confirmSwipe() {}}`.
A change in the extension passes `tests/vm/lock.sh` before it is accepted: `prepare`, `calm 40`, `odd`, `fast 0` (60 at once, what
crashed the shell) and `fast` with 100, 250, 500, 1000 and 2000 ms, each next to the version before. Every extension must be running
with its stylesheet, the stylesheets in the same order, and no complaint at the end. A session that was broken stays so:
`restart` between trials.
Snapshots: `clean` (fresh desktop, autologin, ssh), `v071` (0.7.1), `v070` (Kinobu 0.7.0), `v064` (0.6.4, too old for an update since 0.7.1), `v040` (0.4.0, commit `49de3cb`: only through 0.7.0, commit `47551c3`).
Runs (each from its snapshot; the log copied back to the host for review):
1. clean, whose lists of packages are weeks old, as in an Ubuntu that nobody has updated (a 404 at the first `apt-get install`, on 2026-12-19: since then the lists are brought and it is tried again) → `kinobu install` (default software) → reboot → `kinobu plan` shows no changes but the
   always-steps; the login screen, the boot splash, the session sounds, Willow's window open.
2. `v071` and `v070` → this version's `kinobu update` (run from the pushed tree) → no warnings, the look is
   kept, `kinobu plan` clean; `kinobu rollback`, and again. `v064` → refused, with nothing changed.
3. clean + install → a second user created → their login runs `kinobu user` → their part set.
4. clean with the desktop in English → install.
5. Fault injection: cut the network during a download (`virsh domif-setlink … down`), then run
   again → resumes; kill the run during apt → `kinobu install` again finishes.
6. Login-screen fail-safe: replace Yaru's gresource with a changed copy and reboot → rebuilt;
   make the build fail (remove `glib-compile-resources`) and reboot → Ubuntu's login screen.
7. An install on `clean` → `kinobu remove`: the default answers, everything ticked (`KINOBU_VM_TICK=all`), as a second user
   (`remove user`), and with the power cut while APT removes (`virsh destroy`), then again → compare the packages, the
   settings (`dconf dump /`) and `grep -ril kinobu` with `clean`. After a `push`, `sync` in the VM before cutting the
   power: a copy that is not on the disk yet comes back as empty files.
   The session goes on while it works: at the end `vm.sh shot` shows the time of now and the VM turns off when asked (facts.md, "GNOME Shell 50.1 can stop").
   Try it also with Sprout open and every extension running, as an install leaves them.
8. `v070` → an update to a copy with another version (`KINOBU_VM_VERSION`) and one more shortcut and file → the route out
   deleted → `kinobu rollback`; again with a syntax error in the newer `cli.py`.
9. Willow and the calendar: `bash tests/vm/willow.sh account`, then `calendar` (written, changed, each thing undone), and `notices MINUTES` with `came`. The extension's door with real windows: `here` (this tree in the place of what is installed, and a restart), then `files` (found with GNOME's index, and read), `changes` (moved, renamed, thrown away, with two more disks), `projects` (opened in a real terminal, with a made-up Claude Code), `windows` (Willow's tools for the windows and the text), `door`.
10. The keys: `python3 ~/kinobu/tests/vm/shortcuts.py [terminal]` in the session. The text of the screen: `tests/vm/screen_text.py 1`, then `1.25`, `leaving` and, with Tesseract taken out, `missing`.
11. The hand on the touchpad: `bash tests/vm/pinch.sh [PART...]` (each criterion of specs/pinch, two minutes; every line `ok`), after `lock.sh prepare`.
12. Face unlock: `bash tests/vm/face.sh camera`, then `kinobu install`, which finds the pretend camera, and
   `bash tests/vm/face.sh checks`. When `REVISION` (`face.py`) has gone up, from the version before too, with a face added (`face.sh root 'howdy -U tester add -y Collins'`): updated,
   the face is still there and opens; and back again with `kinobu rollback`. The camera has to be put again after each start.
13. Grove, from this tree, installed or not (the shell without `LC_ALL`, which ssh takes with it: its texts are looked for in Spanish): `bash tests/vm/grove.sh [PART...]` (specs/grove; every line `ok`), after `lock.sh prepare`. `login` starts the computer again twice (a minute and a half); `camera` needs `face.sh camera` and face unlock.
14. Steam (specs/gaming): from `clean`, `KINOBU_VM_TICK=last` in front of `vm.sh session './kinobu/kinobu install'`, which ticks the last menu; opened, no terminal and no password; `kinobu remove` with
   everything ticked, compared with `clean`. NVIDIA's half with no card: `apt-get install libnvidia-gl-595` as root, then `kinobu update`; the same with another branch.
