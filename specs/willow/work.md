# Willow: the Work window (on hold)
Status: **on hold since 2026-12-13, not cancelled** (the author). It is not part of 0.6 and nothing here is built. Why: [debate.md](debate.md). What Willow is meanwhile: [spec.md](spec.md).

## What would bring it back
- Real use shows, again and again, something about working with Claude Code by voice that neither the terminal, nor Claude Desktop, nor Willow's voice for it (spec.md, V) can do.
- Then, the smallest window that does that, with its own spec; not all of this at once. First look again at what Claude Desktop does on Linux.

## The idea
Developing with the agent by voice, from the idea to the result, in a window of Willow's, with no terminal: the full agent, with the person's own settings, skills and `CLAUDE.md`, in the project's folder.
The words go to it as they were said. Claude Code runs underneath as a child (`claude -p`, with its questions and permissions in our window).

| | What |
|---|---|
| W1 | **Thinking aloud, with one key.** Super+Shift+Space opens the microphone, from any window, and pressed again closes it and sends. In between there is no limit of time: what is said is written in the window pause by pause, and nothing is sent. Esc closes it without sending and leaves the text there, to correct it or go on; Enter sends it. Opening it silences Willow's voice. An open microphone is always in sight. |
| W2 | **Dictated words.** The agent is told that the text is dictated, and that names may be wrong ("Cloud Code" is Claude Code). Handy's list of words helps a little and only with some names (facts.md), so the agent is who puts them right; a name that keeps failing can be taught ("remember that Oyama is Ollama", D7): from then on it is put right in the window itself, underlined, before it is sent. |
| W3 | **The voice tells, the window shows.** One or two spoken sentences per turn. Code, commands and lists are shown, never read aloud. |
| W4 | **The work side**: the steps and which one is going, the files changed with their differences, and what the agent is doing now. |
| W5 | **Its questions** are read aloud, one at a time, with the options as buttons: answered by voice or with a click. |
| W6 | **Its permissions** are a card with the exact action. Nothing is approved by default, and time running out is a no. |
| W7 | **Changing course**: speaking while it works reaches it at once; "stop" stops it, and the talk goes on from there. |
| W8 | **From the idea to the result** with the skills the person already has (`kinobu-dev`): questions, spec, yes, build, one notice per finished piece. |
| W9 | **Several works at once.** Closing the window leaves them going; a notice says when one ends or needs something. "How are my agents doing?" counts the ones in terminals too. |
| W10 | **"Open in terminal"** goes on with the same session there, at any moment; and back. |
| W11 | **The project** is found by its name among the person's folders with git or a `CLAUDE.md`; in doubt, it asks. A new one asks where. |
| W12 | **What is spent** of the person's plan is in sight. |
| W13 | **Going back to a work.** A list of the past works by project, with their title, date and how they ended, the ones done in a terminal too; by voice, "go on with yesterday's work on the shop". The conversation is picked up where it was. If it is no longer there (Claude Code deletes them after 30 days), or the person prefers to start clean, a new one begins by reading the project's own files (`CONTEXT.md`, the spec, the next task). |
| W14 | **Model and effort**, in sight and changed at any moment, by voice ("think harder") or with a click, without losing the conversation. Three ready profiles, Think, Build and Light, and the exact choice behind them; it starts with what the person has in Claude Code. The models on offer are the ones Claude Code says, never a list of ours. Willow may suggest a change (a hard task, the final review); it never raises it by itself. |

### Decisions taken for it (the author, 2026-12-13)
- A native window, not a web page.
- The microphone is closed until one key opens it, and the same key sends (W1). Not always open, because it would hear other talks and the noise of the room; not sent by silence, because noise
  would keep it open and a pause to think would send half an idea.
- Going back to past works (W13) and changing model and effort halfway (W14), both asked for by the author.

## The look
The author liked it a lot: Talk takes its style (spec.md, "The look"). The pictures are kept (`CONTEXT.md` says where).

| Screen | What it has |
|---|---|
| **Work: the workshop** | Three columns. Left (252): the works, Now, Before and In the terminal, with a dot: green working, amber waits for you. Centre: the conversation; what was said aloud is large with a speaker, the detail small below. Right (420): steps, changed files, the difference; at the bottom, Open in terminal and Stop. Either side can be hidden |
| **Work: the header** | Talk and Work in the middle; on the right, what is spent of the plan, and the profile with its model and effort, which opens the three profiles and the exact choice |
| **Work: dictating** | The text box grows, with an edge in the accent: the orb, "Microphone open", the time, the text as it comes, and what each key does |
| **Work: where to go on** | What opens with no work in front: a card per past work with how it ended and its button (Answer, Go on where it was, Start clean, Pick up from the spec) |
| **Work: focus**, another way of seeing the workshop | The orb large in the middle, the last sentence large, the answers as buttons, the steps as a line below. Proposed only if time is left |

Besides what Talk uses, it needs GtkSourceView 5 for code and differences (`gir1.2-gtksource-5`, 94 kB; its library comes with GNOME's Text Editor).

## Known, and still to find out
What was proven is in [facts.md](../facts.md), "Willow 0.6", and in [today.md](today.md), "What was tried for 0.6". **The weak point**: `--permission-prompt-tool stdio`, what all of it stands on, is not
documented (what is documented is the same flag with an MCP tool).

| | Question | Why it matters |
|---|---|---|
| K1 | With the person's own settings, Kinobu's hooks also fire in Willow's agent: `PermissionRequest` opens Gate at the same time as our card, and `Stop` sounds and notifies. How is it told that Willow is listening (a variable of the environment that `kinobu-notify` respects)? | W6, W9: two windows asking the same |
| K2 | Which folders count as trusted, and where it is written; what `--permission-mode` the session gets when the person has none set | W11, Safety |
| K3 | `ExitPlanMode`, questions with several answers and free answers, through `can_use_tool` | W5, W8 |
| K4 | Which events give the steps (the task tools), the changed files with their differences, and the subagents | W4 |
| K5 | A session of hours: compaction, the plan's limit reached, the network cut, Claude Code updating itself | W9, W12 |
| K6 | Leaving for the terminal and back: our process must end before `claude --resume`; what happens if both are open | W10 |
| K7 | Super+Shift+Space a second time, with another window in front: does it reach Willow without taking the focus from it? | W1 |
| K8 | Writing down pause by pause: several `handy -f` in a row or at once, and how much worse short pieces are than the whole | W1, F2 of spec.md |
| K9 | Listing past works, those of the terminal too. The SDK has `listSessions()`, which is not in the command; the files are in `~/.claude/projects/` but their format is internal. Our own list for what Willow starts, and how little of those files is enough for the rest (folder, date, title), failing in silence if they change | W13 |
| K10 | Changing the model halfway reads the whole conversation again: what it costs in a long one, and when to say so | W14 |
