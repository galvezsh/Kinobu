# Face unlock — tasks

In order; each one leaves Kinobu working and `bash tests/run` green. Read [spec.md](spec.md) and [plan.md](plan.md). [../installed/](../installed/tasks.md) and [../remove/](../remove/tasks.md) must be done.

- [x] T1: The camera and the menu (AC1, AC2)
  - Files: `system/camera.py`, `catalogue.py`, `menus.py`, `tests/unit/{fake,test_core}.py`
  - Check: with the answers of `ioctl` pretended: a colour camera, one greyscale, one with no formats, no permission to open it; the menu with a camera (ticked), without one (not ticked, its other text) and with `howdy` installed (not there); no terminal → it is chosen only where there is a camera.
- [x] T2: The package (AC6, AC11, AC12, AC13)
  - Files: `face.py`, `blocks/face.py`, `blocks/__init__.py`, `files/face/`, `tests/unit/{world,test_face}.py`
  - Check: a download with another SHA-256 stops the block with nothing installed; the folder given to `dpkg-deb -b` has none of Howdy's scripts nor its PAM profile; an update with the same version builds nothing, with another Python it builds, without the package it does nothing; without a camera it installs and `device_path` stays `none`; `kinobu remove` takes it out.
- [x] T3: It opens the lock screen and nothing else (AC3, AC4, AC5)
  - Does, in the test VM: `v4l2loopback-dkms` and `ffmpeg` give a public-domain portrait as `/dev/video10` (it is not greyscale: the test sets `device_path` by hand), and the block is run. Add to `tests/vm/` the script that does it.
  - Check: locked, a key → open in 3 s; another portrait → the password, typed at once; the login after `loginctl terminate-session` asks for the password and GNOME's keyring opens; `sudo` in a terminal of the desktop and a `pkexec` leave no line of `pam_howdy` in the journal; then without `gate`, without
    `pam_howdy.so`, without dlib, without the camera and with `device_path = none`, one at a time: the password opens. `apt purge kinobu-face` → `common-auth` is byte for byte the one from before, and `/etc/howdy` is gone.
- [x] T4: Iris (AC7, AC8, AC9, AC10)
  - Files: `apps/iris.py`, `tools/face.py`, `run.py`, `blocks/kinobu.py` (`TOOLS`), `files/apps/iris.*`, `files/i18n/*.json`, `apps/welcome.py`, `tests/unit/{test_apps,test_face}.py`
  - Check: each answer of `kinobu-face` with its text; without `PKEXEC_UID` it refuses; a second user of the VM adds and deletes their own and not the first one's; screenshots of both states in the VM, light and dark.
- [ ] T5: On a real computer (**the author**)
  - Done (2026-12-12): the install, Iris and Super+L, with an infrared camera. Left: a suspend, with and without glasses, a dim room with the new limit, and the two photos.
  - Does: `kinobu install` with `Face unlock` ticked, Iris, Super+L, a suspend; in the dark, with and without glasses; a photo of them on a phone and printed.
- [x] T6: The documents
  - Files: `README.md`, `AGENTS.md` (§1 and §3: the apps; §4: "what opens a session or gives root never goes into `common-auth` without its own gate"), `files/skills/kinobu-system/`, `specs/rebuild/blocks.md`, `CONTEXT.md`
