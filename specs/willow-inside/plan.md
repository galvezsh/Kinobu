# Willow, rebuilt inside — how
What [spec.md](spec.md) asks for, from what the first part found (2026-12-22). `W` = `src/kinobu/willow/`, `A` = `src/kinobu/apps/`.

## What the look gave
**Figures of before** (AC8): `bash tests/desktop/shots.sh tests/desktop/scenes/willow-figures.sh OUT_DIR`, the real app in a private GNOME session with everything that it starts made up, so
that what is measured is Willow's own. On the author's laptop, plugged in, 1440×900 at 60 Hz:

| | Before | To reach |
|---|---|---|
| Key → capsule, cold | 251 ms | no worse |
| Key → capsule, warm | 34 ms | no worse |
| End of the sentence → voice (0.9 s of them are the silence that ends it) | 930 ms | no worse |
| Memory at rest, and after ten questions | 52 and 62 MB | no worse |
| Processor, listening: Willow | 17 to 19 % of one, some 145 million cycles in a second | **half** |
| Programs that it starts while listening | 6 in a second, some 10 ms of processor each | **none** while nothing changes |
| Processor, closed | 0.8 to 1.2 % | **0** |
| After 100 times opened and closed | 13 threads, 43 files, 2 programs, 62 MB: nothing grows | the same |

**Figures of after** (2026-12-22, C1): the same script, the same evening, the version of before and this one in turns, `KINOBU_LEAKS=100`:

| | Before | After |
|---|---|---|
| Key → capsule, cold | 247 ms | 247 ms |
| Key → capsule, warm (70 times each, in turns) | 34 and 29 ms | 30 and 34 ms: the same, a frame is 17 |
| End of the sentence → voice | 916 ms | 920 ms |
| Memory at rest, and after ten questions | 50 and 60 MB | 48 and 59 MB |
| Processor, listening: Willow | 145 to 226 million cycles in a second (11 to 15 % of one) | **77 (8 %)** |
| GNOME Shell meanwhile, which has to draw it | 7 to 9 % | **4.4 %** |
| Programs that it starts while listening | 6 in a second | **0**; one more stays while it is open (`pw-dump`) |
| Processor, closed | 0.8 % | **0** |
| After 100 times opened and closed | 13 threads, 44 files, 3 programs | 13 threads, 43 files, 2 programs |

What was heavy without need: each frame that is drawn, which costs the same however little has moved in it (3 to 4 ms of a slow core; the orb's outlines in Python are 0.1 of them,
though a profiler says otherwise), and there are 60 in a second with nobody speaking; `wpctl`, asked three times each half second whether something is muted; and the capsule, which goes
on being drawn while it is closed. The part of a processor misleads, for one with little to do goes slower: it is measured in cycles too.

**The faults**: 20, none serious. Each one is a task of its own in tasks.md. Read and found right, with nothing to correct: `desk`, `server`, `tools`, `web`, `windows`, `languages`,
`memory`, `prompt`, `settings_tools`, `agenda`, `calendars`, `files`, `projects`, `documents`, `computer`, and the extension's `door.js` and `rules.js`.

**Seen, and left as it was**:
- The orb's colours are made again at each frame (13 times): 0.05 ms of the 3 or 4 of a frame, not worth a cache that has to know when the theme changes.
- The first time after the graphics driver changes, Mesa makes its shaders, and 140 MB stay in the process until it ends (5 minutes after it is closed). It is Mesa's, once for each driver.
- `think()` may wait up to a second, the first time, for what is left of the plan. It is on the tool's thread, and without it Automatic would spend a plan that is nearly over.
- Drawing the orb is still what costs most while it listens. In another language it would cost a tenth less, for the rest is GTK's and the graphics': it does not pay (for the whole review).

## The new shape
The talk goes to `W`, for it has no window. It becomes one class that decides, and parts that do; no part knows another, nor the talk: each one tells what happened by the function that it
was given.

| Module | What it has | From |
|---|---|---|
| `W/states.py` | The table, as today, and **`Now`**: what is going on, in values that cannot contradict each other, and the moment that it is | `moment()` |
| `W/talk.py` | `Conversation`: what happens → the table → what its parts do. The only one with signals | `A/willow_talk.py` |
| `W/ears.py` | `Ears`: what the person says, from the microphone to the text. One value says where it is: nothing, being said, sent, being written down | `ear`, `words`, `awaiting`, `writing`, `listening` |
| `W/sound.py` | `Sound`: what the system has muted or has not got, told when it changes | `look`, `look_apart`, `misses`, `mic_muted`, `sound_muted` |
| `W/voice.py` | `Voice`: what Willow says aloud, sentence by sentence (a line of a list is one: it has no full stop), and `Answer`, the text that it takes them from | `aloud`, `say`, `speak_ready`, `env`, `tongue` |
| `W/loop.py` | What is done in the window's thread, at once (`post`) or in a while (`Clock`), and the time | `later`, `cancel`, `post`, `now` |
| `W/asking.py` | `Asking`: the question that waits for its yes, in the capsule or in Gate, and its time | `asked`, `card_ear`, `card_note`, `comes` … `choose` |
| `W/gate.py` | `Gate`: the question in a process of its own | `A/willow_cards.py` |
| `W/done.py` | `Shown`: which thing is shown as done, and what came of its undo | `seen`, `before`, `deed`, `undone`, `by_hand` |
| `W/mind.py` | `Mind`: Claude Code with this talk's tools, and what it has not been told yet | `agent`, `calls`, `desk`, `known`, `agent_*`, `timed`, `told_with` |
| `W/process.py` | `start`, `end`, `bury`, `last`: the programs that stay for a while, with one owner, one way to end and a limit | `Popen` in six places |
| `W/hear.py` | `Cutter`, which only cuts (a frame in, what happened out), and `Listener`, which only has the microphone | `Listener.run`, 73 lines |
| `W/speak.py` | `Worker` (the voices' program: 30 s for a sentence, and 0.13 more for each letter of it) and `Speaker` (its two threads, which end) | `Speaker` |
| `W/claude.py` | `Account` (who pays, what is gone, the models), `Talk` (the turn) | `Talk` |
| `A/willow_capsule.py` | `Words` (above), `Bar` (below), `Typing` (the entry and its keys), and `Capsule`, which puts them together | `Capsule` |

**How the moment is known (AC4).** What makes it up is truly several things at a time: it may be speaking while Claude Code goes on writing and a tool ends. So it is not a machine that three
threads push, which would have to be right in each order of them, but one value worked out of `Now` in **one** function, kept in **one** attribute, `Conversation.state`, that **one** method
writes (`see`; `test_willow_borders.py` looks at it). `Now` is frozen and has six values, each one of a part, that says only one thing at a time: where it is seen (open, away, closed), what
the person's words are at (four), what the microphone is (on, off, muted, not there), whether there is a card, whether it speaks, and what Claude Code does (nothing, answers, looks, changes
something). What could be written wrong before cannot be now: "sent" and "not being written", "listening" while locked, a card with nothing that waits for it. The test goes through all of
them, and through each event in each moment.

**`held`** was a number that two places kept right. Now it is the set of the names of what is open ("menu", "window"): to say it twice, or to close what is not open, changes nothing.

**What takes time (AC6).** Every program goes through `W/process.py`: `end()` asks it to end, waits `GRACE` (2 s) on a thread of its own and then kills it, and always waits for it, so that none is left
as a zombie; whoever reads from it has a limit. Every thread belongs to a part, and its part's `close()` ends it. `Conversation.end` closes the parts, and there is no other place.

**The sound (figure of the 6 programs).** `pw-dump --monitor` (of `pipewire-bin`, where `pw-record` is) tells each change; only after one of a device, a stream or the default ones is it
asked again what is muted. Without that program, or when it ends, it is asked each half second, as before. What does not come from there stays on its clock: closing by itself, and whether
the microphone went away. (`pactl subscribe`, the first idea, is of a package that Ubuntu's desktop does not bring; `pw-mon` does not tell another default device: facts.md.)

## Decisions
- D6: The outer face of the talk (its signals, `happens`, `order`, `told`, `level`, …) stays as it is: the capsule, the menu and Settings do not have to change for the talk to be rebuilt, and each
  task leaves a Willow that works (AC9).
- D7: `desk.py` stays, but for its names (`Names`) and for what was done and its undo (`Deeds`), each with its own lock today. It is the wall (AC2), and it was found right.
- D8: At rest (listening to nobody, paused, muted) the orb is drawn 30 times in a second, and 60 as soon as somebody is heard or something begins; the wave, only when a bar changes. The outline
  moves 1 px in a second then: 0.03 px from one frame to the next. Its shape, its colours and its pace are the same ones, to the pixel. Its outlines stay in Python: tables of sines gave a fifth
  of a tenth.
- D9: `A/willow_talk.py` goes. What a trial or a test took from it is taken from where it is now.

## What goes over the guide of AC5, and why
The guide: 250 lines, 20 methods and 15 attributes. `test_willow_borders.py` reads this table: a class over it that is not here, or that grows over what is said here, does not pass.

| Class | Most | Why |
|---|---|---|
| `Conversation` | 570 lines, 53 methods, 28 attributes | It is the one that decides: a method for each thing that may happen, called by its name from the table of `states.py`, and one for what each part tells. Half of them have two or three lines. What had a subject of its own has gone (it had 814 lines, 69 methods and 56 attributes); to cut the rest would be by its length, and two classes would decide |
| `Talk` | 268 lines, 22 methods, 16 attributes | One process that speaks one language, with one lock: each message changes what the next one means. Who pays has gone to `Account` |
| `Desk` | 138 lines, 13 methods, 18 attributes | It is the wall (D7). The marks of the talk (private, outside, whose words they are, which order it is) have to be seen in one place, where it is decided what asks first |

## Risks
- **A race that the tests do not see**: the parts are tried with their real threads in a test of their own, a hundred times, and in the VM at the end.
- **`pw-dump` says too much**, and whoever asks is told too, as a client: that kind does not count, or it would ask for ever. One look answers all the changes that come together.
- **A trial that takes names that have moved** (`drafts/willow-trials/`): they are changed when they are used, in the last part.
