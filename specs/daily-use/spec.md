# Daily use — fixes and improvements after the rebuild

Reported by the author on 2026-12-11 from weeks of using 0.3.3. Order: the two fixes, then the
improvements, once T12 of [the rebuild](../rebuild/tasks.md) is done (the author's word: start as soon
as the rebuild ends). One signed commit per item, so each can be undone alone. Nothing is installed on
the author's computer: what needs a real touchpad or charger is marked **by hand**.

## Fixes
- [x] **F1 Willow talks while it listens.** When a background answer arrives (a web search handed to a
      subagent) with the window listening, Willow reads it aloud with the microphone open, hears itself,
      sends its own voice as a question and the talk breaks. Cause (read in the code):
      `VoiceWindow.on_background` queues the sentences without marking the window busy, so the
      `Listener` goes on recording.
      - The microphone never records while Willow speaks, whatever started the speech.
      - A background answer that arrives while the person is talking or Willow is thinking waits for
        its turn; nothing is lost or cut. After it is read, Willow listens again.
      - Tests for each order of events (listening, talking, transcribing, thinking, speaking, closed).
      - Done: everything Willow says is a turn (`read_background`, `try_voice`), so the microphone is off;
        background answers wait in `to_read`; `Listener.talking` says when a person is speaking. Two
        more ways to the same fault found and fixed: the voice sample in the settings, and the end of a
        sentence noticed after the next one was queued. Tests: `TestWillowTurns`.
- [x] **F2 A tiny mouse cursor in some apps.** With a cursor pack of Kinobu's, the cursor is several
      times smaller in Spotify and VLC, and right in Files or Disks. It was not the pack nor GNOME's
      scaling: X11 apps load the cursor with libXcursor, which on Ubuntu only looks in `~/.icons`,
      `/usr/share/icons` and `/usr/share/pixmaps`. Kinobu's packs are in `/usr/local/share/icons`, linked
      from `~/.local/share/icons`, so it found none and drew X11's built-in 10x16 arrow (5x8 on a scaled
      screen). Every pack was affected except Yaru and Adwaita.
      - Done: the cursor in use is also linked from `~/.icons` (`link_into_home`), removed with the next
        change like the other links; a person's own folders are never touched.
      - Checked: the real library in `test_x11_cursor`; VLC through XWayland in a private session at
        100 %, 125 % and 150 %: the same size with Catppuccin, macOS and Yaru. Not checked: snaps.
      - **Spotify is still small when it opens by itself at login** (the author, 2026-12-12; VLC is
        right). Not the same cause: Spotify (Chromium inside) reads the cursor's size once, when it starts,
        and at login that is before GNOME has given X11 apps the final one. Measured in a private session at
        125 %: opened before GNOME's X11 settings, 24x24; opened after, 64x64, the same as VLC and Audacity. Closing
        it and opening it again puts it right (confirmed by the author). For whoever opens it at login,
        a wait in its autostart entry is enough: `Exec=sh -c "sleep 10 || exit; exec spotify"`. Kinobu does not do it by itself.

## Improvements
- [x] **I1 An app for the touchpad's gestures: Ripple** (a new app, next to Seasons).
      - Three and four fingers; left or right, up, down: each its own action (change window, songs, the
        desktop, maximise, close, the quick settings, an app, nothing…). What is not chosen is GNOME's
        own gesture, with its animation; one button goes back to all of them.
      - **What it starts with** (the author, 2026-12-23, after trying it; until then nothing changed until the user chose): three
        fingers move, as on a Mac (to the sides the desktops and up the windows, GNOME's own; down, the windows aside and
        back); four handle the window in use (to the sides another one, up maximise or restore, down minimise). Since
        0.7.1 also the Mac's pinch: closing the thumb and three fingers shows the apps, and opening them the desktop
        (specs/pinch). Not taken from it: the windows of one app, which GNOME does not have.
        Written once (`own.touchpad`), by the first install and for each new user; with `ripple.json` there, everything is
        the person's, and an update brings nothing.
      - How: Ripple writes `~/.config/kinobu/ripple.json`; Kinobu's GNOME extension (`gestures.js`) takes
        a chosen swipe before GNOME sees it. One swipe changes one window; going on (3 cm) changes another.
        In the overview, on the lock screen and in dialogs the gestures are always GNOME's, except the pinch in the overview.
      - Checked in the test VM with a touchpad that does not exist (`tests/vm/touchpad.py`): without
        choices every swipe does the same as without the extension; the author's example (3 fingers change
        window, 4 change workspace); the desktop, minimise, maximise, close and both panels.
        **By hand**: how the gestures feel on a real touchpad.
- [x] **I1b The speed of two-finger scrolling**: the author finds it more than twice as fast as Windows.
      A slider in Ripple, from 25 % to 200 % of GNOME's speed. It starts at 50 % (the author, 2026-12-23), written with the gestures and only on a
      computer with a touchpad; until then it was GNOME's own until the user moved it.
      - Why this way: GNOME 50 has no setting, its extensions cannot change a scroll before the apps get
        it, and Ubuntu's libinput is built without the plugins that could. What is left is a small library
        inside GNOME Shell (`files/scroll/kinobu-scroll.c`) that multiplies the one distance libinput
        answers for the fingers; mouse wheels ask another function.
      - Kept safe: built on the computer, root's, and loaded only for a user with a speed of their own, the first one included (a drop-in of
        `org.gnome.Shell@.service` in their home, from the next login on). It acts only inside GNOME Shell,
        the apps it opens never load it, and anything odd in the file means GNOME's speed. Back at 100 %
        nothing is left. If a new GNOME stops asking that function, the slider has no effect, nothing more.
      - Checked: `tests/unit/test_scroll.py`, and in the test VM. **By hand**: which speed feels right.
- **I1c The mouse's extra buttons**: left out (the author, 2026-12-12). GNOME has no setting, an extension does
  not see them over windows, and the only way left changes the system as root. They already go back and
  forward in browsers and Files.
- [x] **I2 The theme's colours in GNOME's own panels**: the top bar, the notification centre with the
      calendar, and the quick settings, which were plain grey. Design and why it is safe: "GNOME's panels"
      in [themes.md](../themes.md) §2. On by default, with a switch in Seasons (Themes).
      - Checked in a private session: dark and light themes, the quick settings' dark-style button, and
        off (`tests/desktop/scenes/panels.sh`); the text's contrast in every palette (`TestShellCss`). In
        the test VM with the whole desktop, where Blur my Shell covered part of the colours: fixed.
- [x] **I3 Notices Windows gives and Ubuntu does not**, each with its switch in Echo's new window, told
      once each time it happens. Kinobu's GNOME extension gives them (`notices.js`; the decisions, apart, in
      `rules.js`), from what GNOME and UPower already announce: no new program runs.
      - **A charger that is not enough**: three minutes after plugging one in, if the battery goes down in
        every reading of the last two (UPower, on any computer).
      - **A fast USB drive in a slow port**: it says it is USB 3 (its BOS descriptor) and works at USB 2
        speed, because of the port or the cable.
        - Fixed (the author, 2026-12-12): a USB 2 card reader in an adapter with a USB 3 hub was told it can go faster, the
          hub's data taken for its own (`usbDevice` in `rules.js`). Checked with that adapter: quiet now.
      - **A drive unplugged without ejecting it**, the usual way of losing files.
      - Looked at and left out: battery low, disk full, updates waiting, a program that does not answer
        (GNOME and Ubuntu already tell); a microphone in use (GNOME shows it in the bar).
      - Checked in the test VM: a USB drive ejected and pulled out, and a pretend battery
        (`tests/vm/upower.py`) with a slow, a good and a too small charger. **By hand**: a USB 3 drive in a
        USB 2 port.
      - **A slow charger is not told** (the author, 2026-12-12): it was, by how long the battery would need, and a real
        phone charger got no notice. How fast a battery fills says nothing sure about the charger: taken out
        ([../notices/spec.md](../notices/spec.md)).
- [x] **F3 A real window showed behind the cube** when changing workspace, until the next login.
      - Why (Blur my Shell 78, Desktop Cube 35): Blur my Shell hides the windows behind the cube with the
        blurred wallpaper. It turns off with power saving (on purpose: kept) and on again after it, over
        Desktop Cube's change; after the lock screen Desktop Cube puts back the older one, without the cover.
      - Kinobu's extension (`cube.js`) looks each time an extension starts or stops and, when the cover is
        lost, has Blur my Shell put it back. Without either extension, or if they change inside, it does nothing.
      - Checked in the test VM: the fault first, then power saving and locking in every order, three times,
        and the cube turned off and on; the decision in `test_extension.py`.

## Decided
- Geary at login stays as it is (the author, 2026-12-12): with an account it starts in the background and
  tells of new mail; without one it opens its window so that the user can add it.
