# Notices — tasks

In order, each one leaving Kinobu working and `bash tests/run` green. The exact texts and the interfaces are in [plan.md](plan.md).
How to imitate the hardware in the test VM: the author's `drafts/notices/README.md` (only on their computer).

- [x] T0: The agents' sounds (AC10, AC12, AC13)
  - Check: `test_tools.py` `test_sounds`, `test_apps.py` `test_switches_and_notices`; Echo's window seen in `tests/desktop/shots.sh`.
- [ ] T1: The computer's notices sound like Ubuntu's (AC11)
  - Files: `notices.js`
  - Does: `_tell` gives every notification `new MessageTray.Sound(null, 'dialog-warning')`, and takes `options` (plan.md).
  - Check: in the test VM, `tests/vm/upower.py` with the battery going down → the notice, and GNOME Shell's stream in `pw-cli ls Node`.
- [ ] T2: A failing NVMe disk (N2: AC5, AC6, AC9)
  - Files: `rules.js`, `notices.js`, `echo.py`, `files/i18n/*.json`, `test_extension.py`, `test_apps.py`
  - Does: `diskFailing(warnings: string[]) → boolean`; `_watchDisks()`; the switch `disk`; texts `disk`, `disk_body` with `{name}`.
  - Like: `_watchCharger`.
  - Check: unit tests for `[]`, `["temperature"]`, `["degraded"]`, `["temperature", "spare"]`; in the VM, QEMU's `nvme` with
    `smart_critical_warning` 4 → one notice within 10 minutes, and one after logging in again.
- [ ] T3: Any fast USB device in a slow port (N3: AC7, AC8, AC9)
  - Files: `rules.js`, `notices.js`, `blocks/apps.py`, `files/i18n/*.json`, `tests/vm/fakeusb.py` and `tests/vm/attachusb.py` (from `drafts/notices/`, tidied up until ruff
    accepts them), `test_extension.py`, `specs/rebuild/testing.md`
  - Does: `slowUsb({speed, bos, class, removable}) → boolean`; `_watchUsb()`; `_slowPort` and `usbDevice` go away with `drive-connected`.
  - Check: unit tests with a hub, a fixed device, a USB 2 one and a USB 3 one at 480 and at 5000; in the VM, the pretend
    device → one notice, the same plugged in again → another, a hub → none; **by hand**, the author's adapter → none.
- [ ] T4: A Windows drive that does not open (N1: AC1 to AC4, AC9)
  - Files: `rules.js`, `notices.js`, `apps/repair.py`, `run.py`, `tools/launch.py`, `echo.py`, `files/i18n/*.json`, the tests
  - Does: `cannotOpen({type, usb, mounted, automount}) → boolean`; `_watchVolumes()`; the window of plan.md.
  - Like: `apps/gate.py` for the window.
  - Check: unit tests of the rule and of the window's three endings with UDisks answered by a mock; in the VM, a dirty NTFS
    drive → the notice in 15 s, the click, Repair, the drive opens and is written to; a LUKS one and a healthy one → none.
- [ ] T5: Documents and the whole in the VM
  - Files: `README.md`, `files/skills/kinobu-system/desktop.md`, `SKILL.md`, `specs/rebuild/testing.md`, `spec.md` (done)
  - Check: `bash tests/run`; an update in the VM → `kinobu plan` finds nothing after it.
