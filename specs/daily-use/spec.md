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
- [ ] **F2 A tiny mouse cursor in some apps.** With Catppuccin Mocha Dark the cursor is several times
      smaller in Spotify and VLC, and right in Files or Disks. The pack has sizes 12 to 72, so it is
      probably not the pack. To check, not proven: both run through XWayland and
      `xwayland-native-scaling` is on. Reproduce it in the test VM with a scaled screen, also with
      other packs and sizes, before touching anything.
      - The same size in Wayland, X11, snap and Flatpak apps, at 100 %, 125 %, 150 % and 200 %.

## Improvements
- [ ] **I1 An app for the mouse and the touchpad** (a new app, next to Seasons):
      - What each gesture does (3 and 4 fingers, each direction): change workspace, change window,
        overview, show the desktop, nothing… Example: 3 fingers change window, 4 change workspace.
      - What the mouse's extra buttons do.
      - The speed of two-finger scrolling: the author finds it more than twice as fast as Windows.
        GNOME has no setting for it (its touchpad keys checked on GNOME 50): find a safe way first.
      - Back to GNOME's behaviour with one button. **By hand**: how the gestures feel.
- [ ] **I2 The theme's colours in GNOME's own panels**: the top bar, the notification centre with the
      calendar, and the quick settings, today plain grey. This changes the decision "No GNOME Shell
      theme" of [themes.md](../themes.md) §1, whose reason stands: a broken Shell is the worst failure.
      So: colours only, over the Shell's own style, off by itself if the Shell's version is not a
      tested one, and a switch in Seasons.
- [ ] **I3 Notices Windows gives and Ubuntu does not**: a slow charger first (**by hand**: depends on
      what each computer's firmware reports). Propose others; only useful ones, never repeated, each
      with its switch.

## Open questions
- Geary opens its "add an account" window at every login until there is an account: keep it, or
  start it only once there is one (recommended)? Asked on 2026-12-11.
