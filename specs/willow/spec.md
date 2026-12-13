# Willow, the hands and the voice of the computer (0.6)
Status: **the strategy is the author's since 2026-12-13: Talk first, the Work window on hold** ([debate.md](debate.md), [work.md](work.md)). **Not yet ready to build.** Still to write: the acceptance
criteria (here), [plan.md](plan.md) (begun: what to find out first), `tasks.md` and `evals.md`. Where it starts from: [today.md](today.md).

## Goal
Today Willow helps who is starting, and the author stopped using it: it could not even set a reminder for next week. It must be what anyone, professionals included, uses because it is
quicker than doing it by hand: it knows what is in front of the person, does it, and says it. Quick and cheap, as from the start.

**What it has that others do not.** Other assistants talk better, and two of them also write in a calendar (Claude and ChatGPT, each with its own sign-in). Willow is at home: windows, the selected
text, files, settings, sound, and every account that the person already has in GNOME, all in one sentence and with the same "undo that". What is already done well elsewhere is not built again here.

## User stories
- As someone working, I say "the browser on the left and the terminal on the right" and go on.
- As someone who writes, I select a paragraph and say "make this more formal", and it changes there.
- As someone busy, I say "remind me on Thursday of next week at ten", and it is in my calendar, on my phone too; and "move it to Tuesday" moves it.
- As someone with papers everywhere, I say "find the electricity bill of October and tell me how much it was".
- As someone new, I say "I have no sound": it looks, finds the cause and repairs it after my yes.
- As someone careful, I see what it is about to do before it does it, and "undo that" works.
- As a programmer with several things going, I hear what each Claude Code asks or has finished while I look at something else, choose an answer or tell it in my own words, and go on.

## Talk: what it could do
### A. The desktop
| | What | Through | When |
|---|---|---|---|
| A1 | Know the active window, the open ones and the workspaces; move them, go to them, close them | Kinobu's own GNOME extension, with a small D-Bus door | 0.6 |
| A2 | Read the selected text or the clipboard; replace it, or write where the cursor is | The extension; paste with `ydotool`, already there for Handy | 0.6 |
| A3 | Several things in one sentence ("working mode: no notices, dark, editor and terminal") | It comes with the tools | 0.6 |
| A4 | Click and type inside any app, as a person would | No ready way on GNOME; Claude's own is not on Linux | Later, its own spec |

### B. Files
| | What | Through | When |
|---|---|---|---|
| B1 | Find by name, content, kind and date | `localsearch`, already in Ubuntu | 0.6 |
| B2 | Read and sum up PDF, documents, spreadsheets, pictures | `pdftotext` and the agent's reader | 0.6 |
| B3 | Create a note, move, rename, sort a folder, compress; throw away, always to the trash | Tools of our own that write down what they did, so it can be undone | 0.6 |

### C. Time: what made the author stop using it
| | What | Through | When |
|---|---|---|---|
| C1 | Read and write GNOME Calendar, any day: appointments, all-day, repeated, with their notice; move and cancel one. The calendars of the accounts the person has in GNOME (Google and others) too, with no sign-in of ours | Evolution Data Server, already running in GNOME; `gir1.2-ecal-2.0` (95 kB) to install | 0.6 |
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
| F1 | **Model and effort in sight, changed in one click**, without losing the talk. "Automatic", the one it starts with (below), or always the same: Quick (Rápido), Balanced (Equilibrado) or Deep (Profundo), shown as one, two or three steps of intelligence, with what each is for. Or the fifth, **Custom** (Personalizado), with a star in the accent colour: only then the exact model and effort appear, from the list that Claude Code gives, so nobody has changed them without knowing | 0.6 |
| F8 | **The microphone is muted at any moment**: a button in both windows and Super+Alt+K from anywhere, as today; it is the system's, so nothing hears, and Willow goes grey and says it. Different from Esc, which only drops what is being said | 0.6 |
| F7 | **What is spent of the person's plan, in sight**: the 5 hours and the week, each with its percentage, and when it starts again with the pointer over it. Without a plan of that kind, or if Claude Code does not say it, nothing is shown | 0.6 |
| F2 | Quicker: writing down while the person speaks, and tools without a shell. Aim: voice in 2.5 s | 0.6 |
| F3 | **Past talks** (next section) | 0.6 |
| F4 | Remembers what it is asked to, in a text file that the person can read and edit | 0.6 |
| F5 | Interrupting it by voice (PipeWire's echo cancelling is already installed); voices in the other four languages | If time is left |
| F6 | Waking up when it hears its name: a microphone always open | No |

### Automatic: how it decides (D16)
1. **It always starts quick** (Haiku, low effort): nearly everything is an order or a short question.
2. **It goes up to Balanced by itself** in two cases: the kind of work says so, by a rule in the code (finding the cause of a problem, summing up a long document, rewriting a text), or the quick model sees that
   it is beyond it and passes it on with a tool it has for that. No extra question to a model to classify each sentence: it would cost time and plan every time.
3. **When that is answered, it comes back to quick.** The top of the window always says who is thinking.
4. **It never goes up to Deep by itself**: only if the person asks ("think it over well") or chooses it.
5. With little of the plan left (from 90 % of the 5 hours), it stays quick and says so.

### Past talks: kept, and still cheap (D13)
What costs is what the model reads, not what is written on the disk. So:
- **Every time it opens, the talk starts empty**, as today: nothing of the ones before is sent.
- What was said and what was done is kept as text on this computer. Seeing the list, searching it and reading a talk costs nothing: no model is asked.
- Only "Go on with it" (or "go on with yesterday's, the one of the bill") gives that talk to the model, and only its words, not the documents or the pages it read.
- The talk goes on by itself if Willow is opened again within a few minutes.
- A talk may tell private things: only the person can read the files, they go after 30 days, one or all are thrown away with a click, and a setting stops keeping them.

## The voice of Claude Code (V)
Claude Code stays where the person has it, a terminal or Claude Desktop. Willow is the quick go-between: it says what happens there and takes the answer back, so that who has several things going need not look at each
terminal. Through the hooks that Claude Code documents and that Gate and `kinobu-notify` already use. **It depends on a trial** (plan.md, F1): what does not work well there is not built.

| | What |
|---|---|
| V1 | When a session ends or waits, one or two spoken sentences with what matters. A setting; the notice stays as today |
| V2 | Its questions are read aloud, one at a time, with the options as buttons: answered by voice, with a click, or with anything else in the person's own words |
| V3 | Its permissions are announced by voice, with the exact action on screen. The no can be said; the yes is a click or a key |
| V4 | In doubt, or with no answer, the session asks as always. Answering there closes Willow's card |
| V5 | "Open the shop in Claude Code", "go on with yesterday's work on the shop": opens the terminal in that project, found by its name, and not in the home folder as today. "How are my agents doing?" says it |
| V6 | **Speaking to it directly.** When it finishes, the person says what comes next from Willow's card, with no need of that terminal in front. The words go as they were said, nobody sums them up; they are seen before they go, and the key sends them (long thoughts too: no silence ends them). Saying something while it works, the same way if the trial allows it |
| V7 | Several at once: one card at a time, which says the project's name and how many more wait |

- **Who is being spoken to is never guessed**: the card names the project, and it is the one that gets the words.
- **What Claude Code says is read aloud, never obeyed**: its text does not reach the talk that has the tools.
- With no card in front, dictating to the terminal stays with Handy, as now.

## The rest of Kinobu (K)
Willow uses what Kinobu already has, with the same code and never a copy: a function that both call, or the app itself. Only where calling it costs more than doing it, Willow does it on its own, and the plan says why.

| | What | With |
|---|---|---|
| K1 | Willow's questions (level 3) are on its own card while it is in sight, which has the exact list. If it is not (closed, working on something), **Gate** opens. Never both | `gate.py`, as `kinobu-notify` opens it |
| K2 | **The sounds** of finished, failed, answer and permission, the same as the agents', so that they are known without looking. Not while Willow is speaking; Echo's switch and Do Not Disturb count | `kinobu-notify` |
| K3 | **The notices** when a long task ends or fails and Willow is not in sight; a click brings it | `kinobu-notify` |
| K4 | Themes, wallpapers, icons and fonts (**Seasons**), what a swipe does and the scroll speed (**Ripple**): changed by voice, level 2 | `kinobu-theme`, the functions of each app |
| K5 | "Which key does…?" answered from the list of **Trail**; opening any of Kinobu's apps, the tour too (**Sprout**); what the notices about the computer mean (**Echo**) | `shortcuts.tsv`, `kinobu-launch` |
| K6 | The state of Kinobu (`kinobu check`, `kinobu list`), which only reads | The command |

- **Iris** (the face that unlocks the screen) is only opened: Willow neither turns it on nor off, nor reads the camera.
- What changes Kinobu itself (`install`, `update`, `rollback`, `remove`) is never run by Willow: it says which command and what it does.

## The look
Kinobu's style, light and dark, with the style of the drawn Work window, which the author liked. Drawn (`CONTEXT.md` says where); any change is drawn before the code.

| Screen | What it has |
|---|---|
| **The capsule**, what opens with the key | 620 wide, at the bottom centre, above the dock. Below, the orb, what is happening and the level of the voice; above, what was heard (small), what Willow says (large) and one card: the result with Undo, or the question with its exact list and Yes and No. The microphone opens by itself after each answer, as today; a setting turns that off |
| **The same capsule with Claude Code's voice** | Who asks and in which project, how many more wait, the question large, its answers as buttons, and "Answer in the terminal". When it has finished: what it did, large, and below the words for it as they are written down, with an edge in the accent and the project's name |
| **Opened large**, from the capsule or by voice | 1300 wide. Above: at the left, next to the button of a new talk, the model with its effort, which opens the five choices of F1; "Willow" in the very centre of the window; at the right, the two bars of the plan ("5 h" and "7 d", written alike), which say when they start again with the pointer over them, and nowhere else; the menu; and the buttons of the window that the person has in GNOME, on their side. Left: the past talks by day, with a search. Centre: the talk, with what was said aloud large with a speaker, the detail small below, and its cards. Right: what Willow has done, each with its undo, and what comes next in the calendar. Either side can be hidden. Here the microphone waits for the key, because one reads and writes |
| **The menu** of both windows (D17) | Answer aloud and Voice for Claude Code, both to turn on and off; What I remember about you; Throw away the talks; What you can ask me; Settings (the voice and its engine, the microphone that opens by itself, its manner, whether talks are kept) |
| **A past talk** | Reading it is free; at the bottom, "Go on with it", "New talk" and the bin |

## Safety: what it may do, and who decides
The level belongs to each tool, **in the code, never in the prompt**: whatever the model says or a web page tells it, the tool asks.

| Level | What | Who decides |
|---|---|---|
| 1 Look | Windows, files, computer, web, calendar | Willow alone |
| 2 Do and tell | What is seen and undone at once: volume, windows, opening, a reminder, a new note, the clipboard | Willow alone |
| 3 Ask | Moving or changing files, throwing away, changing or cancelling an appointment, writing inside another app, closing an app | The person, on a card with the exact action |
| 4 Administrator | Anything that asks for root | The person types the password in GNOME's window. Willow never sees it, nor asks for it |
| 5 Never | Deleting for good, disks and partitions, passwords and keys, paying, sending in the person's name, changing its own limits or the agent's permissions | Nobody: there is no tool for it |

- **Who reads the web does not touch files.** Pages are read by a separate helper without files or tools, which gives back a summary; the talk has no way to send anything to an address. Closes B2 of today.md.
- **Inviting someone to an appointment sends them a mail**: it counts as sending in the person's name (level 5) until it has a design of its own.
- **Folders that Willow never reads**: keys, keyrings, browsers' profiles, `.env` files.
- **Claude Code's permissions are never turned off nor changed**; Willow only carries the person's answer to one question.
- **What goes to a session of Claude Code is only what the person said or chose**, never something Willow's model wrote.
- **"Undo that"** works for all of level 2 and for the files and the appointments of level 3, during the talk.

## What it needs
| Piece | Choice proposed | Not |
|---|---|---|
| Willow's tools | A small MCP server of our own, standard library only: typed, each with its level, no shell. `kinobu-do` stays for people and scripts, on the same code | More commands and more `[[marks]]` in the answer |
| Windows, selection | A D-Bus door in `shell@kinobu.os`, only for windows and text: any program of the session can knock on it | `org.gnome.Shell.Eval`, closed for good reason |
| Claude Code's voice | Its documented hooks, through `kinobu-notify` | Running it ourselves |
| Other agents later | All that is Claude's in one module, behind what the window needs | A layer of plugins that nobody uses yet |
| The code | `willow.py` (1,397 lines) split before adding: window, talk, tools, voice | One file twice as long |
| Tests | The levels, one by one; a written list of orders in Spanish and English with what each must do (`evals.md`); a web page with hidden orders that must get nothing | Only trying it by hand |

## Order proposed
Each part leaves a Willow that works and can be tried.
1. **Ground**: split the file, the tools with their levels, the capsule with its cards and undo, Gate, the sounds and the notices (K1 to K3), B2 of today.md solved, quicker (F1, F2).
2. **Time** (C): what made the author stop using it.
3. **The hands** (A, B) and Kinobu's apps (K4 to K6).
4. **The large window** with the past talks (F3) and the memory (F4).
5. **The voice of Claude Code** (V), as far as the trial allows. The author values it a lot: with the trial done first, it may go before 3 or 4 if they ask.
6. **The computer** (E) and what is left of F.

## Risks
- What is said near the microphone can be taken for a yes: D6.
- A badly heard order: level 3 always shows the exact action, never only the sentence.
- Two cards asking the same, Gate's and Willow's, or Willow's and the session's: the trial F1.
- An `ANTHROPIC_API_KEY` in the environment is charged in place of the person's plan, without a word (tried, F10): Willow starts Claude Code without it.
- Claude Code changes nearly every day. Willow rests only on what it documents, and says it in plain words when something fails.

## Out of scope
The Work window ([work.md](work.md)), A4, C3, C4, F6, an AI on the computer, agents other than Claude Code, phones, and doing things on its own without being asked.

## Decisions
The author, 2026-12-13:
- D1: **Talk first; the Work window is on hold, not cancelled.** It was close to what Claude Desktop and others already do, and keeping it up with Claude Code is too much for one person. It takes the place
  of "real work happens inside Willow", decided the same day before the debate. A native window, not a web page, stays.
- D2: Safety comes first: more responsibility only with its limits set.
- D3: Claude Code only. Codex and Antigravity CLI when their time comes.
- D4: The everyday talk stays cheap, as from the start: hours of it must cost next to nothing.
- D5: Files: looking and reading alone; every move, change or throw away shows the list first and asks once for all of it.
- D6: The yes of level 3 by voice when it can be undone; with a click or a key when it cannot.
- D7: Memory: only what it is told to remember, in a file the person can read, empty at the start.
- D8: Installing and repairing by voice, always with GNOME's password window.
- D9: No AI on the computer in 0.6. Ollama and LM Studio already have a window to chat; what they lack is Willow's hands, and 0.6 builds those apart from who thinks, so it can come later. What is lost: Willow without internet.
- D10: Talk looks like the drawn Work window, which the author liked a lot.
- D11 and D12 were about the Work window: work.md.
- D13: Past talks are kept 30 days as text, and are sent to the model only when asked ("Past talks"): Willow stays as cheap as when it kept nothing.
- D14: Model, effort and what is spent of the plan (5 hours and week) are above in the large window, to change them quickly: the model beside the button of a new talk, the plan at the other end, and nothing said twice.
- D15: For Claude Code, Willow is a go-between and not a place to work: it tells, gives the options to choose from, and the person can also speak to it directly (V6).
- D16: How Automatic decides, and Custom as a fifth choice with its star.
- D17: What the menu has.
- D18: Willow uses Gate, the sounds, the notices and the rest of Kinobu's apps, with no code written twice (K).
- D19: The microphone has its button and its key to mute it, as today (F8).
- D20: What the person says to a session of Claude Code (V6) is **written in its terminal**, which Willow brings to the front: the only way in which Claude Code takes it as theirs (plan.md, F1b). Not through hooks.
- D21: **Paid with the plan or with an API key**, as the person has Claude Code; both are fine. With a plan and a key at once, the plan, and a setting changes it: a key has no limit, it charges what is used. With the key, where the two bars
  of the plan are, the window says what has been spent in this talk and this month.
- D22: **Appointments go to the calendar of the account that the person has in GNOME**, so that they reach the phone, and the answer says which one. With no account, to the one of this computer. With several accounts it asks once, and
  Settings changes it. (GNOME's own "default" is always the one of this computer: F2.)

## Open questions
None. Those that come up while building are asked to the author, never guessed.
