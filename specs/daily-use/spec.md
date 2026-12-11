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
        100 %, 125 % and 150 %: the same size with Catppuccin, macOS and Yaru. Not checked: Spotify itself
        (the same library), snaps.

## Improvements
- [x] **I1 An app for the touchpad's gestures: Ripple** (a new app, next to Seasons).
      - Three and four fingers; left or right, up, down: each its own action (change window, songs, the
        desktop, maximise, close, the quick settings, an app, nothing…). What is not chosen is GNOME's
        own gesture, with its animation; one button goes back to all of them. Nothing changes until the
        user chooses.
      - How: Ripple writes `~/.config/kinobu/ripple.json`; Kinobu's GNOME extension (`gestures.js`) takes
        a chosen swipe before GNOME sees it. One swipe changes one window; going on (3 cm) changes another.
        In the overview, on the lock screen and in dialogs the gestures are always GNOME's.
      - Checked in the test VM with a touchpad that does not exist (`tests/vm/touchpad.py`): without
        choices every swipe does the same as without the extension; the author's example (3 fingers change
        window, 4 change workspace); the desktop, minimise, maximise, close and both panels.
        **By hand**: how the gestures feel on a real touchpad.
- [ ] **I1b The speed of two-finger scrolling**: the author finds it more than twice as fast as Windows.
      GNOME has no setting for it, and an extension cannot change it before the apps get it.
- [ ] **I1c The mouse's extra buttons**: GNOME has no setting, and an extension does not see them over
      windows. They already go back and forward in browsers and Files.
- [x] **I2 The theme's colours in GNOME's own panels**: the top bar, the notification centre with the
      calendar, and the quick settings, which were plain grey. Design and why it is safe: "GNOME's panels"
      in [themes.md](../themes.md) §2. On by default, with a switch in Seasons (Themes).
      - Checked in a private session: dark and light themes, the quick settings' dark-style button, and
        off (`tests/desktop/scenes/panels.sh`); the text's contrast in every palette (`TestShellCss`).
- [ ] **I3 Notices Windows gives and Ubuntu does not**: a slow charger first (**by hand**: depends on
      what each computer's firmware reports). Propose others; only useful ones, never repeated, each
      with its switch.

## Open questions
- Geary opens its "add an account" window at every login until there is an account: keep it, or
  start it only once there is one (recommended)? Asked on 2026-12-11.
