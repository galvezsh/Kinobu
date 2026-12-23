# Willow, rebuilt inside — tasks
One commit each, `bash tests/run` green, and a Willow that works after it. A fault: its test first, seen to fail.

## Look and think
- [x] T1. The script of the figures (`tests/desktop/willow_figures.py`, its scene) and those of before; the whole reading; plan.md and this file.

## Correct
The first one is of 0.6.2 itself, so it goes to `dev`, and comes here from there.
- [x] F1. The voice is loaded when Willow opens: `quiet`, just after, threw that away now and then, and the first answer waited for it (`dev`).
- [x] F2. The microphone's button: `wpctl` with a limit, not on the window's thread for ever.
- [x] F3. Who may be waited for has a limit, and none is left as a zombie: Claude Code told to end, `pw-record`, `pw-play`, the voices' program, Gate. Here comes `W/process.py`.
- [x] F4. The voice: a program that does not answer is not "speaking" for ever; its threads end; each recording goes once it has sounded; a line that is not an answer does not leave them one behind.
- [x] F5. Handy's answer without a text ("null") left it writing down for ever.
- [x] F6. A `voice.json` with a value of another kind, written by hand, is not taken; and it is written whole or not at all.
- [x] F7. `mail.known`: an address of few letters passed as said because its pieces were somewhere in what was said.
- [x] F8. An appointment in a zone with a name that nobody knows ("Brussels/Madrid") could not be moved.
- [x] F9. Files: with something inside a folder just made, the reason was lost; a note on a full disk was left cut in half.
- [x] F10. Closed, it goes on being drawn; Settings leave their style behind each time that they are opened.
- [x] F11. With an API key in the environment, asking Claude Code who pays could stop the window for 10 s.
- [x] F12. The extension: an app that has the clipboard and does not answer; what was to be written came late, by itself. (`tests/desktop/scenes/hung-clipboard.sh`.)

## Lighter
- [x] L1. At rest, half of the frames (D8); the wave, only when a bar changes.
- [x] L2. `W/sound.py`: told, and not asked.

## Rebuild
- [x] R1. `Now` and the moment in `W/states.py`; the talk uses them. Every mix, and every event in every moment, tested.
- [x] R2. `held`, by its names.
- [x] R3. `W/loop.py` (the window's thread, its clock), `W/gate.py`, `W/asking.py`.
- [x] R4. `W/voice.py`.
- [x] R5. `W/ears.py`.
- [x] R6. `W/done.py`, `W/mind.py`.
- [x] R7. `W/talk.py`: what is left of the talk; `A/willow_talk.py` goes. And the talk under things in any order (`test_willow_any_order.py`).
- [x] R8. `W/hear.py`: `Cutter` and `Listener`; a recording that cannot be written ends it, and is not a traceback.
- [x] R9. `W/claude.py`: `Account` and `Talk`.
- [x] R10. `Desk`: `Names` and `Deeds`.
- [x] R11. The capsule in its parts: `Words`, `Typing`, `Bar`, and `Capsule` with the keyboard and the frames. Its 56 pictures, the same but for what moves (the clock, the orb, the bars).
- [x] R12. `test_willow_borders.py`, stricter: who writes the moment, who starts a program, the size of each class against the list of plan.md.

## Close
- [x] C1. The figures of after, beside those of before; what goes over the guide, with its reason (plan.md).
- [x] C2. The evals whole (../willow/evals.md).
- [x] C3. The VM: each moment, the keyboard, the calendar with its pretend account, a lock, a suspend, 0.6.2 → 0.6.3 → rollback → 0.6.3. All of it; the outputs, in the notes of this computer.
- [x] C4. The review of the whole change against each criterion; `VERSION`, README, AGENTS.md, the specs of Willow; `Status: built`.
- [ ] `[author]` They try it, and merge the branch.
