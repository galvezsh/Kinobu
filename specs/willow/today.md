# Willow today (0.5.1) — what it is, what it reaches, where it falls short

Read from the code and measured on 2026-12-13 on a laptop with integrated graphics (Claude Code 2.1.346, Handy 0.10.3, no sound
played, no microphone used). The base for [spec.md](spec.md).

## How a turn works
`pw-record` → silence of 0.9 s ends the sentence → Handy writes it down → a headless `claude -p` answers → Kokoro or Piper reads it aloud,
sentence by sentence. One agent process per talk (`Agent`), with a prompt of its own and none of the person's settings, skills or memory.

| Step | Time | Why |
|---|---|---|
| Knowing that the person finished | 0.9 s | Fixed silence (`Listener`) |
| Writing it down | 1.2 s | Handy starts and loads its model each time (0.5 s); the work itself is 0.3 s |
| First words of the answer | 0.7 s talking, 2.2 to 2.6 s with one command | Haiku at low effort and Sonnet at medium take nearly the same |
| First sentence spoken | 0.8 s | Kokoro; its first use also loads for 2 s, while the window opens |
| **From silence to voice** | **about 3.6 s talking, 5 s with a command** | |

## What it can do
| Area | Reach |
|---|---|
| Talk | Short answers; knows Kinobu, its shortcuts, the time zone and the weather city |
| Look | About 50 read-only commands, the web (`WebSearch`, `WebFetch`), the screen when asked (`kinobu-do screenshot`) |
| Open | An app, a web page, a folder |
| Do (`kinobu-do`) | Volume, microphone, brightness, night light, Do Not Disturb, dark or light, theme, music, a Settings page, Wi-Fi, Bluetooth, reminders in N minutes |
| `[[background: …]]` | One check at a time on Sonnet, read-only; its answer is read aloud when it comes |
| `[[delegate: …]]` | Opens a terminal in the home folder with `claude "task"`; Willow hears no more of it |

## Where it falls short
- **L1. It hands over nearly everything useful.** "Sort the photos in Downloads by date" ends in a terminal, for someone who came to talk.
- **L2. After handing over it is blind and mute.** It does not know how the task goes, cannot answer the agent's questions, always starts in the home folder (never in the project).
- **L3. It does not know what the person has in front of them**: not the active window, nor the selected text, nor the open project. Only a whole screenshot.
- **L4. It cannot move a window**, change workspace, close an app, write text anywhere or use the clipboard.
- **L5. Files**: it can look with `ls` and `grep`, but not search well, read a PDF or a document, move, rename or create.
- **L6. Reminders** only in minutes (1 to 999: under 17 hours), lost on a restart; cancelling takes them all. No days, repeats or calendar. **This is why the author stopped using it.**
- **L7. It forgets everything** when the window closes, and the window closes itself after 60 s of silence.
- **L8. The person chooses the model** (quick, smart, strong) for the whole talk; changing it starts the talk again.
- **L9. Without internet it does nothing**, not even the volume.
- **L10. One thing at a time**: it cannot be interrupted by voice, and cannot do two checks at once.
- **L11. Voices in Spanish and English only**, though Kinobu speaks six languages.
- **L12. It does not let the person think aloud**: 0.9 s of silence ends what they say, and at 30 s it is cut in any case (`Listener`). The author develops by dictating for minutes at a time.
- **L13. It does not know that the text is dictated**: a misheard name ("Cloud Code") goes on as it is.

## Faults found while reading it
- [x] **B1. It could not read its own guide** (fixed on 2026-12-13, `TestWillow.test_guide`). `SKILL_DIR` (`willow.py`) still said `skills/kinobu`, renamed `kinobu-system` in 0.4.0. Tried: "the file is not in
      the path I have". Willow and its background checks answered about this computer from general knowledge since then.
- [x] **B2. What it reads could leave the computer** (closed in 0.6 on 2026-12-13, T14 and T3a: no shell, no files, the web apart, and what goes out asks first). `grep`, `head` and `ls` are allowed on any file of the person (tried with a made-up key in a hidden folder: it read
      it), and in the same talk it may fetch or open any web address. A web page with instructions hidden in it has both halves: something private to read and a way to send
      it. The first half was tried; the second is what the rules allow, not tried. It matters more the more Willow can do: solved in the design (spec.md, "Safety"), not with a patch.
- [x] **B3. Gate opened for a question of Claude Code as if it were a permission**: `kinobu-notify permission` does not look at which tool asks. "Allow" answers nothing (the question goes on waiting in the terminal) and "Deny" throws it away
      (both answers tried on 2026-12-13 without Gate; that Gate opens is read in the code). The same with a plan. Fixed on 2026-12-13 (`TestNotify.test_questions_and_plans_are_not_permissions`): a notice
      says the question, and it is answered in the terminal until V2.
- [x] **B4. Gate stayed open after a yes given in the terminal**, up to its 45 s: Claude Code does not tell the hook (facts.md). Fixed on 2026-12-13 (`TestNotify.test_gate`): while Gate is open, the state of that session
      (`claude agents --json`, 0.1 s) is read each second. Tried with a real session: it goes in less than a second.

## What was tried for 0.6
All with throwaway scripts, outside Willow. Facts in [facts.md](../facts.md), "Willow 0.6".

| Question | Answer |
|---|---|
| Can a window of ours drive the full agent, with no terminal? | Yes: its questions and its permissions arrive as messages, and our answer goes back (`--permission-prompt-tool stdio`) |
| Can the talk have real tools instead of commands and `[[marks]]`? | Yes: a small MCP server of our own; with `--tools ""` there is no shell at all. A window request took 1.3 s to reach the tool |
| Can the model change halfway, keeping the talk? | Yes (`set_model`): Haiku to Sonnet in the same talk |
| Can it be interrupted, and the talk go on? | Yes (`interrupt`) |
| Can the person change their mind while the agent works? | Yes: a message sent while it made the first of three files changed the third, without stopping it |
| Can it be picked up in a terminal later? | Yes (`claude --resume ID`) |
| Can an AI on the computer take Claude's place? | The doors exist (llama.cpp and Ollama speak Claude's language). Quality and speed here: **not measured** |
