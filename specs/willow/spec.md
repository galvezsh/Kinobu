# Willow, the hands and the voice of the computer (0.6)
Status: **the design is agreed (2026-12-13); not yet ready to build**. Still to write: the acceptance criteria (here), [plan.md](plan.md) (begun: what to find out
first), `tasks.md` and `evals.md`. Where it starts from: [today.md](today.md).

## Goal
Today Willow helps who is starting, and the author stopped using it: it could not even set a reminder for next week. It must be what anyone, professionals
included, uses because it is quicker than doing it by hand: it knows what is in front of the person, does it, and develops with them by voice from the idea to the result.

## User stories
- As a programmer, I think aloud for two minutes about what I want, Willow asks me what is missing, writes the spec, and builds it while I go on with my things.
- As a programmer, I change my mind halfway ("the third one, call it something else") and it takes it in without starting again.
- As someone working, I say "the browser on the left and the terminal on the right" and go on.
- As someone who writes, I select a paragraph and say "make this more formal", and it changes there.
- As someone busy, I say "remind me on Thursday of next week at ten", and it is in my calendar.
- As someone with papers everywhere, I say "find the electricity bill of October and tell me how much it was".
- As someone new, I say "I have no sound": it looks, finds the cause and repairs it after my yes.
- As someone careful, I see what it is about to do before it does it, and "undo that" works.

## One window, two ways of being
| | **Talk** | **Work** |
|---|---|---|
| For | Questions, the desktop, files, the calendar | Developing with the person: ideas, specs, code, long tasks |
| Who thinks | A quick model, which costs almost nothing; a stronger one only when the request asks for it | The full agent, with the person's own settings, skills and `CLAUDE.md`, in the project's folder |
| The window | Small, out of the way | Big: the conversation on one side, the work on the other |
| The microphone | Opens by itself after each answer, as today; a setting turns that off | Closed until the person opens it, and what was said is sent when they say so (W1) |

**Who is being spoken to** is never guessed: it is the one in front, and the window says its name. In Work, the words go to the agent as they were said, without anybody
summing them up. A click, or saying "Willow" first, goes back to Talk while the work goes on.

### Work, in detail: the heart of 0.6
| | What |
|---|---|
| W1 | **Thinking aloud, with one key.** Super+Shift+Space opens the microphone, from any window, and pressed again closes it and sends. In between there is no limit of time: what is said is written in the window pause by pause, and nothing is sent. Esc closes it without sending and leaves the text there, to correct it or go on; Enter sends it. Opening it silences Willow's voice. An open microphone is always in sight. |
| W2 | **Dictated words.** The agent is told that the text is dictated, and that names may be wrong ("Cloud Code" is Claude Code). Handy's list of words helps a little and only with some names (facts.md), so the agent is who puts them right; a name that keeps failing can be taught ("remember that Oyama is Ollama", D7). |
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

## Talk: what it could do
### A. The desktop
| | What | Through | When |
|---|---|---|---|
| A1 | Know the active window, the open ones and the workspaces; move them, go to them, close them | Kinobu's own GNOME extension, with a small D-Bus door | 0.6 |
| A2 | Read the selected text or the clipboard; replace it, or write where the cursor is | The extension; paste with `ydotool`, already there for Handy | 0.6 |
| A3 | Several things in one sentence ("working mode: no notices, dark, editor and terminal") | It comes with the tools | 0.6 |
| A4 | Click and type inside any app, as a person would | No ready way on GNOME; Claude's own is only for macOS | Later, its own spec |

### B. Files
| | What | Through | When |
|---|---|---|---|
| B1 | Find by name, content, kind and date | `localsearch`, already in Ubuntu | 0.6 |
| B2 | Read and sum up PDF, documents, spreadsheets, pictures | `pdftotext` and the agent's reader | 0.6 |
| B3 | Create a note, move, rename, sort a folder, compress; throw away, always to the trash | Tools of our own that write down what they did, so it can be undone | 0.6 |

### C. Time: what made the author stop using it
| | What | Through | When |
|---|---|---|---|
| C1 | Read and write GNOME Calendar, any day: appointments, all-day, repeated, with their notice; move and cancel one | Evolution Data Server, already running in GNOME; `gir1.2-ecal-2.0` (95 kB) to install | 0.6 |
| C2 | Timers and reminders for any day and hour, that survive a restart and are cancelled one by one | Short ones, a timer; from tomorrow on, the calendar | 0.6 |
| C3 | "Every Monday, sum up the week's changes": the agent working on its own at an hour | | Later |
| C4 | Mail: read it, write it, send it | Private and cannot be undone | Later |

### E. The computer
| | What |
|---|---|
| E1 | Find the cause of a problem (`kinobu check`, logs) and repair it after a yes |
| E2 | Install, remove or update an app: says exactly what, and GNOME's own window asks for the password |

### F. The talk itself
| | What | When |
|---|---|---|
| F1 | Willow chooses how hard to think, in the same talk. "Power" becomes a ceiling, so the person decides the most it may spend | 0.6 |
| F2 | Quicker: writing down while the person speaks, and tools without a shell. Aim: voice in 2.5 s | 0.6 |
| F3 | The talk goes on if the window is opened again within a while; the work, always | 0.6 |
| F4 | Remembers what it is asked to, in a text file that the person can read and edit | 0.6 |
| F5 | Interrupting it by voice (PipeWire's echo cancelling is already installed); voices in the other four languages | If time is left |
| F6 | Waking up when it hears its name: a microphone always open | No |

## Safety: what it may do, and who decides
The level belongs to each tool, **in the code, never in the prompt**: whatever the model says or a web page tells it, the tool asks.

| Level | What | Who decides |
|---|---|---|
| 1 Look | Windows, files, computer, web, calendar | Willow alone |
| 2 Do and tell | What is seen and undone at once: volume, windows, opening, a reminder, a new note, the clipboard | Willow alone |
| 3 Ask | Moving or changing files, throwing away, changing or cancelling an appointment, writing inside another app, closing an app, and all that the full agent asks for | The person, on a card with the exact action |
| 4 Administrator | Anything that asks for root | The person types the password in GNOME's window. Willow never sees it, nor asks for it |
| 5 Never | Deleting for good, disks and partitions, passwords and keys, paying, sending in the person's name, changing its own limits or the agent's permissions | Nobody: there is no tool for it |

- **The full agent never runs with its permissions off**, and Willow has no switch for it.
- **Who reads the web does not touch files.** Pages are read by a separate helper without files or tools, which gives back a summary; the talk has no way to send anything to an address. Closes B2 of today.md.
- **A project folder that the person has not trusted yet asks first.** Without a terminal, Claude Code runs the hooks and the servers that a project brings without asking (facts.md): Willow asks in its place, once per folder.
- **Folders that Talk never reads**: keys, keyrings, browsers' profiles, `.env` files. In Work, what the person's own settings of the agent say.
- **"Undo that"** works for all of level 2 and for the files of level 3, during the talk.

## What it needs
| Piece | Choice proposed | Not |
|---|---|---|
| Willow's tools | A small MCP server of our own, standard library only: typed, each with its level, no shell. `kinobu-do` stays for people and scripts, on the same code | More commands and more `[[marks]]` in the answer |
| Driving the agent | `claude -p` as a child, with questions and permissions in our window | `claude --bg`: lives on its own, but Willow would only see its state. Only for W9 |
| Approving | A card in Willow; Gate when its window is closed | Always Gate |
| Windows, selection | A D-Bus door in `shell@kinobu.os`, only for windows and text: any program of the session can knock on it | `org.gnome.Shell.Eval`, closed for good reason |
| Other agents later | All that is Claude's in one module, behind what the window needs (text, step, question, permission, end) | A layer of plugins that nobody uses yet |
| The code | `willow.py` (1,397 lines) split before adding: window, talk, work, tools, voice | One file more than twice as long |
| Tests | The levels, one by one; a written list of orders in Spanish and English with what each must do (`evals.md`); a web page with hidden orders that must get nothing | Only trying it by hand |

## Order proposed
Each part leaves a Willow that works and can be tried.
1. **Ground**: split the file, the tools with their levels, B1 and B2 of today.md solved, quicker (F1, F2).
2. **Work** (W1 to W12): the heart, so it comes as soon as its ground is ready.
3. **The calendar and the hands** (C, A, B), with undo.
4. **The computer** (E) and what is left of F.

## Risks
- `--permission-prompt-tool stdio` is what Anthropic's own SDK uses, but the documentation of the command does not describe it: an update of Claude Code could change it. A test that fails loudly, and the terminal as a way out.
- What is said near the microphone can be taken for a yes: D6, and in Work the microphone is closed (W1).
- A badly heard order: level 3 always shows the exact action, never only the sentence.
- An `ANTHROPIC_API_KEY` in the environment may be charged in place of the person's plan. To check in the plan.

## Out of scope
A4, C3, C4, F6, an AI on the computer, agents other than Claude Code, phones, and doing things on its own without being asked.

## Decisions
The author, 2026-12-13:
- D1: Real work happens inside Willow, as a conversation to develop with the agent in an advanced way; not handed over to a terminal. A native window, not a web page.
- D2: Safety comes first: more responsibility only with its limits set.
- D3: Claude Code only. Codex and Antigravity CLI when their time comes.
- D4: The everyday talk stays cheap, as from the start: hours of it must cost next to nothing.
- D5: Files: looking and reading alone; every move, change or throw away shows the list first and asks once for all of it.
- D6: The yes of level 3 by voice when it can be undone; with a click or a key when it cannot.
- D7: Memory: only what it is told to remember, in a file the person can read, empty at the start.
- D8: Installing and repairing by voice, always with GNOME's password window.
- D9: No AI on the computer in 0.6. Ollama and LM Studio already have a window to chat; what they lack is Willow's hands, and 0.6 builds those apart from who thinks, so it can come later. What is lost: Willow without internet.
- D10: 0.6 goes for the hard part, Work. What turns out to be missing comes later, each with its own spec.

- D11: The microphone in Work is closed until one key opens it, and the same key sends (W1). Not always open, because it would hear other talks and the noise of the room; not sent by silence, because noise
  would keep it open and a pause to think would send half an idea.
- D12: Going back to past works (W13) and changing model and effort halfway (W14), both asked for by the author.

## Open questions
None about the design. Those that come up while writing the criteria and the plan are asked to the author, never guessed.
