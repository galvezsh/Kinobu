# Face unlock (Howdy)
Status: **built** and tried in the test VM with a pretend camera (2026-12-12); T5, on a real one, is the author's. How: [plan.md](plan.md), [tasks.md](tasks.md).

## Goal
On a computer with an infrared camera like the ones of Windows Hello, looking at the screen opens the locked session. Kinobu ticks it only where it can work, and the password always works too.

## User stories
- As someone with such a laptop, I come back from a suspend or a Super+L, look at the screen and go on working.
- As someone new to Linux, I add my face in a window, without a terminal.
- As someone who will buy such a camera, I can leave it installed already.
- As someone with an ordinary webcam, I am not left with something that a photo could fool.

## Acceptance criteria
### Offering it
- AC1: The menu `Extra tools` always has `Face unlock`. With an infrared camera it is ticked; without one it is not, and its line says that none was found. The person can change either.
- AC2: Installed without a camera it does nothing and breaks nothing. When one is plugged in later, Iris finds it without installing anything again. An ordinary webcam is never used. Where the person already installed Howdy by themselves it is not offered, and theirs is not touched.
### Using it
- AC3: With a face added, on the lock screen a key or the mouse is enough: the session opens in about two seconds.
- AC4: With another face, nobody in front, the lid closed, the camera covered or Howdy broken or missing, the password opens the session as always. It can be typed at once, without waiting for the camera.
- AC5: Logging in after turning the computer on or logging out asks for the password, and so do `sudo`, the windows that ask for an administrator, `su` and remote sessions: the camera is not even used.
- AC6: Until a face is added nothing changes: installing it is harmless.
### The app, Iris
- AC7: Iris shows what the infrared camera sees, adds a face, adds another look of the same person (glasses, beard), tries it and deletes it. Adding and deleting ask for the person's own password.
- AC8: When it fails, it says why in plain words: too dark, no face, the camera is in use, no camera.
- AC9: Each person of the computer adds and deletes only their own face.
- AC10: Iris says, before the first face, that this is quicker than a password but not safer.
### Underneath
- AC11: Everything that is downloaded is checked against a SHA-256 written in Kinobu before it is unpacked or built.
- AC12: The faces are kept as numbers (no pictures), only on this computer, and only root can read them. They go when face unlock is taken out.
- AC13: `kinobu update` renews it when Kinobu brings a newer one or Ubuntu's Python changes, and keeps the faces.

## Out of scope
- Turning on an infrared light that Linux leaves off (some laptops need `linux-enable-ir-emitter`): Iris says that the picture is too dark. See ideas.md.
- Ordinary webcams, fingerprints, Howdy's own window (`howdy-gtk`).

## Decisions
- D1: **Only the lock screen.** Howdy's own package turns it on for everything that asks for a password, `sudo` included. On a computer with AI agents that is dangerous: an agent's `sudo` would be approved just because the person is sitting there.
- D2: **Not after turning on.** GNOME's keyring (browser passwords, mail accounts) is opened with the password typed there. With a face it stays closed and asks for it a moment later, which is worse.
- D3: Howdy 3 (MIT), the version its author packages, repacked by Kinobu on the computer as one package, `kinobu-face`. Why not the original: its install script downloads and builds code as root without checking it, installs it into Ubuntu's Python and turns D1's everything on; and its
  repository does not offer it to computers with Ubuntu's `amd64v3` packages. Slimbook Face has no version for Ubuntu 26.04 and is based on Howdy 2.
- D4: An app of Kinobu's own, in GTK 4. Howdy 3 has a window too (`howdy-gtk`), but it runs whole as root, in GTK 3, and installing it brings code from PyPI without checking it. Its name, **Iris**, is a flower and a part of the eye.

## Open questions
None.
