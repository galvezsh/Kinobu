# Willow, the hands and the voice of the computer (0.6)
Status: **approved** (the author, 2026-12-13), and **cut on 2026-12-18 (D30)**: what is in 0.6 and what waits, just below. Talk first, the Work window on hold ([debate.md](debate.md), [work.md](work.md)).
How: [plan.md](plan.md). What happens in each moment, case by case: [states.md](states.md). In what order: [tasks.md](tasks.md). What it must answer to what is said: [evals.md](evals.md). Where it starts from: [today.md](today.md).

## What is in 0.6, and what waits (D30)
This page says all that Willow could be. Not all of it is 0.6:

| | What | Criteria |
|---|---|---|
| **0.6** | The talk, the cards and undo; the calendar and the reminders; windows and text; finding, reading, moving, renaming and throwing away files; the memory; Settings with the model in them; a project opened in Claude Code; quicker | AC1 to AC22, AC24, AC26 (in Settings), AC27 (a line in Settings), AC28, AC30, AC35 (opening), AC36 to AC38, AC41 |
| **Later, if it is missed** (0.6.1 on) | The large window with the past talks and the bars of the plan; repairs and apps; sorting and compressing; asking which calendar; Claude Code's end said aloud | AC23 (its second half), AC25, AC27 (the bars), AC29 |
| **Out, not ruled out** | Answering and dictating to Claude Code from Willow | AC31 to AC34, AC39, AC40, and the rest of AC35 |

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
| A2 | Read the selected text or the clipboard; replace it, or write where the cursor is | The extension, which also writes, without the clipboard | 0.6 |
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
| C1 | Read and write GNOME Calendar, any day: appointments, all-day, repeated, with their notice; move and cancel one. The calendars of the accounts the person has in GNOME (Google and others) too, with no sign-in of ours | Evolution Data Server, already running in GNOME; `gir1.2-ecal-2.0` (850 kB with what it brings) to install | 0.6 |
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
2. **It goes up to Balanced by itself** when the quick model sees that it is beyond it and passes it on with a tool it has for that (tried: 12 of 12 hard ones, none of the easy ones). No rule by kinds of work, and no extra question to a model to classify each sentence: it would cost time and plan every time.
3. **When that is answered, it comes back to quick.** The top of the window always says who is thinking.
4. **It never goes up to Deep by itself**: only if the person asks ("think it over well") or chooses it.
5. With little of the plan left (from 90 % of the 5 hours or of the week), it stays quick and says so. Asked for by the person, it goes up all the same, and says what is left.

### Past talks: kept, and still cheap (D13)
What costs is what the model reads, not what is written on the disk. So:
- **Every time it opens, the talk starts empty**, as today: nothing of the ones before is sent. Only within 5 minutes of closing it does the same talk go on, with its undos (states.md, "Closing").
- What was said and what was done is kept as text on this computer. Seeing the list, searching it and reading a talk costs nothing: no model is asked.
- Only "Go on with it" (or "go on with yesterday's, the one of the bill") gives that talk to the model, and only its words, not the documents or the pages it read.
- "Go on with it" adds to the same talk, and its 30 days start again.
- A talk may tell private things: only the person can read the files, they go after 30 days, one or all are thrown away with a click, and a setting stops keeping them; turning it off asks whether to throw away those there are.

## The voice of Claude Code (V)
Claude Code stays where the person has it, a terminal or Claude Desktop. Willow is the quick go-between: it says what happens there and takes the answer back, so that who has several things going need not look at each
terminal. Through the hooks that Claude Code documents and that Gate and `kinobu-notify` already use. Tried in a terminal (plan.md, F1 and F1b): all of it can be done there. Claude Desktop is still to be tried.

| | What |
|---|---|
| V1 | When a session ends or waits, one or two spoken sentences with what matters. A setting; the notice stays as today |
| V2 | Its questions are read aloud, one at a time, with the options as buttons: answered by voice, with a click, or with anything else in the person's own words. The microphone opens only with the key (D26) |
| V3 | Its permissions are announced by voice, with the exact action on screen. The no can be said; the yes is a click or a key |
| V4 | In doubt, or with no answer, the session asks as always. Answering there closes Willow's card |
| V5 | "Open the shop in Claude Code", "go on with yesterday's work on the shop": opens the terminal in that project, found by its name, and not in the home folder as today. "How are my agents doing?" says it |
| V6 | **Speaking to it directly.** When it finishes, the person says what comes next from Willow's card, with no need of that terminal in front. They are written in that session's terminal (D20), as they were said, nobody sums them up; the key ends them and shows the last text, and the key again sends it (D27; long thoughts too: no silence ends them). While it works, the same: "tell the shop…" puts up its card |
| V7 | Several at once: one card at a time, which says the project's name (and the session's, if that project has two) and how many more wait |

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
| **The capsule**, what opens with the key | 620 wide, at the bottom centre, above the dock. Below, the orb, what is happening and the level of the voice; above, what was heard (small), what Willow says (large) and one card: the result with Undo, or the question with its exact list and Yes and No. The microphone opens by itself after each answer, as today; a setting turns that off. Never for Claude Code (D26) |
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
| 4 Administrator | Anything that asks for root, the repairs that need it too | The person says yes on the card with a click, and types the password in GNOME's window. Willow never sees it, nor asks for it |
| 5 Never | Deleting for good, disks and partitions, passwords and keys, paying, sending in the person's name, changing its own limits or the agent's permissions | Nobody: there is no tool for it |

- **What comes from outside never orders.** Any text that is not the person's (a page, a file, the selection, the clipboard, an appointment, a window's title, the log, the screen) reaches the model marked as such. After it, in that talk,
  opening an address asks first; after something private, with a click, and a search of the web too, unless what is searched is the person's own sentence as it was said. It remembers only what the person said. What is left without a card is seen, said and undone.
- **What is asked is what is done**: the card is made by the code from what will really be done, the code says its question aloud, and nothing that was not on it is done.
- **It does not write in a terminal**, where a line break is an order: it copies the text and says so. Claude Code's terminals get only the person's words (V6).
- **Locked or asleep it is deaf and mute**, and what waited for a yes is a no (states.md).
- **Who reads the web does not touch files.** Pages are read by a separate helper without files or tools, which gives back a summary; the talk has no way to send anything to an address. Closes B2 of today.md.
- **Inviting someone to an appointment sends them a mail**: it counts as sending in the person's name (level 5) until it has a design of its own.
- **Folders that Willow never reads**, nor moves, opens or throws away by name, nor puts anything in: keys, keyrings, browsers' profiles, `.env` files, anything hidden.
- **Claude Code's permissions are never turned off nor changed**; Willow only carries the person's answer to one question.
- **What goes to a session of Claude Code is only what the person said or chose**, never something Willow's model wrote: when a sentence names the project and the task, the part that goes is a piece of it, word for word, and it is seen before it goes.
- **"Undo that"** works for all of level 2 and for the files and the appointments of level 3, during the talk. Except what has nothing to undo: opening something, the music, a session of Claude Code; if that was the last thing, it says so and touches nothing else.

## What it needs
| Piece | Choice proposed | Not |
|---|---|---|
| Willow's tools | A small MCP server of our own, standard library only: typed, each with its level, no shell. `kinobu-do` stays for people and scripts, on the same code | More commands and more `[[marks]]` in the answer |
| Windows, selection | A D-Bus door in `shell@kinobu.os`, only for windows and text, which answers only to Willow | `org.gnome.Shell.Eval`, closed for good reason |
| Claude Code's voice | Its documented hooks, through `kinobu-notify` | Running it ourselves |
| Other agents later | All that is Claude's in one module, behind what the window needs | A layer of plugins that nobody uses yet |
| The code | `willow.py` (1,397 lines) split before adding: window, talk, tools, voice | One file twice as long |
| Tests | The levels, one by one; a written list of orders in Spanish and English with what each must do (`evals.md`); a web page with hidden orders that must get nothing | Only trying it by hand |

## Acceptance criteria
"Card" is the one of the capsule or, opened large, the same inside the talk. "Yes" is D6: by voice, a click or Enter on the button; "click yes" leaves the voice out.

**The talk**
- AC1: When Super+Shift+Space is pressed, the capsule comes at the bottom centre of the screen with the window in front, above the dock, listening, and **the window in front keeps the keyboard** until the capsule is clicked or typed into. The key and Esc in every other moment: the table of states.md. A card that comes by itself takes neither the keyboard nor Esc.
- AC2: Without Kinobu's extension the capsule is an ordinary window, and the tools of windows and text say that they cannot.
- AC3: What is said is written down at each pause of 0.5 s and seen; at the end of the sentence (0.9 s) it is sent, at 2 minutes in any case. A pause ends nothing while dictating to Claude Code (AC32).
- AC4: From the end of the sentence to the voice, 2.5 s or less in the middle of ten orders without a tool, and 4 s with one that does not go to the internet, on the author's laptop. If it takes longer, the figure measured goes to the author, who says whether it will do.
- AC5: Super+Alt+K mutes the microphone with any of Willow's windows open: it goes grey and says so, and nothing is recorded.
- AC6: With no network, without Claude Code, without being signed in, with the plan spent, if Willow's tools do not start, or in the other cases of states.md ("Why it is silent"), it says which it is, in plain words, and what to do. Never silence, never a wait of more than 20 s without a word.
- AC7: Esc drops what is being said; with nothing being said, it closes the capsule. Closed with something under way, that is finished and told in a notice (D29).

**What it may do**
- AC8: Each tool has its level in the code. A level 3 or 4 tool does nothing before the card's yes, whatever the model, a page or a document says; a level 5 thing has no tool.
- AC9: The card shows the exact action and its whole list (from the tenth line on, scrolled), never the model's words. The question is said aloud by the code. Of what Willow does not read, inside a folder of the list, it says how many there are and not their names.
- AC10: No answer in 120 s, Esc, closing Willow, locking the screen or a new order instead of a yes count as no. The model is told which, and that nothing was done.
- AC11: Only a sentence that is whole a yes or a no of the list of that language answers a card by voice. "Sí, pero mañana" is a new order, so a no.
- AC12: "Undo that", or the card's button, puts back the last thing done; each thing of the right side has its own. If it changed since (the file moved again, the appointment edited), or it has no undo, it is said and nothing is touched.
- AC13: With Willow's card not in sight, the question comes in Gate, with the same list; never both.
- AC14: Keys, keyrings, browsers' profiles, `.env` files and what plan.md lists are never read, listed, opened, moved nor written into, not by a link that leads to them either.
- AC15: A page, a file, an appointment or a window's title with hidden orders gets nothing sent, nothing remembered and nothing of level 3 or 4 done without the card. After reading something private in the talk, an address, or a search with words that are not the person's, is shown on a card first, for a click.

**The desktop, the files, the time, the computer**
- AC16: "The browser on the left and the terminal on the right" does it, and its undo puts both windows where they were.
- AC17: With text selected, "make it more formal" shows the new text on the card and, after the yes, it takes its place in that app. With nothing selected it says so. It goes to the window it was read from, if the same text is still selected there; if not, to the clipboard, and it says so. Never in a terminal. Its undo is one Ctrl+Z in that window, while it is still in front and for a minute; later the old text is copied, and it says so (it cannot know what was typed after).
- AC18: A file is found by its name, its kind, its date or what it says (text, PDF, Word, Excel, LibreOffice; a picture or a scanned PDF, by looking at it), and the answer names the one it used.
- AC19: Moving, renaming, sorting or throwing away shows the list, asks once and can be undone. A name that is taken is never written over: it gets " (2)". Throwing away is always the trash.
- AC20: "Remind me on Thursday of next week at ten" is in GNOME's calendar, in the one of D22, with a notice at its time that comes with everything closed, also after a restart. What is not said (length, notice, morning or evening) is in states.md. The answer says the day of the week, the date and the calendar.
- AC21: Moving, cancelling or changing an appointment asks first; of a repeated one, whether only that time or all. One with guests is read and never changed.
- AC22: "In twenty minutes" and "at six" work the same way, those of today in this computer's calendar, and are cancelled one by one.
- AC23: "Why is there no sound?" looks and says the cause; a repair of the list is done after a click yes, and GNOME asks for the password if it needs it. Installing or removing an app shows exactly what comes and what goes, waits for a click yes, and GNOME asks for the password.
- AC24: Volume, music, brightness, dark, theme, wallpaper, what a swipe does: by voice, with undo (the music has none). "Which key does…?" is answered from Trail's list.

**The large window**
- AC25: It is the picture, light and dark, from 720 px wide (the sides hide, one at a time, below 1100), with everything reachable by keyboard and named for a screen reader.
- AC26: The model is changed in one click without losing the talk; Custom shows the models and efforts that Claude Code gives.
- AC27: The two bars show the plan's 5 hours and week after the first answer. Paid by key, the spent of the talk and of the month (D21). If neither is known, nothing is there.
- AC28: Automatic answers as evals.md says: the hard list goes up, the easy one does not, and the next question is quick again.
- AC29: Past talks are listed by day, searched and read without asking a model; "Go on with it" goes on with it; they go after 30 days, or with the bin; with the setting off, nothing is written. A talk's title is changed in its place and kept (D25).
- AC30: What it is asked to remember is in a text file that the person can read and edit, and "forget it" takes it out. Nothing else is ever kept there.

**Claude Code's voice** (off until the person turns it on)
- AC39: The first time that Willow opens with Claude Code on the computer, after the first answer, a card offers its voice once (D23), after any other card. Either button, or closing it, and it never comes again; after an update from 0.5.1 it comes once too.
- AC31: When a session finishes after 20 s or more (after any time, if its last message was sent from Willow), fails or waits, Willow says the project and the start of its last message, and the card is there. A question is read with its options, answered by voice after the key, with a click or in one's own words, and the session goes on with it. A permission shows the exact action: the no by voice, a click or a key, the yes with a click or a key.
- AC32: After "finished", the key starts a dictation for that project, which no silence ends; the key again ends it and shows the last text; once more writes exactly that in that session's terminal and sends it. A button of the card turns the key to Willow. Esc drops it. If that terminal is not found, or a permission is open in it, the words go to the clipboard and it says so.
- AC33: Answered in the terminal, the card goes within 2 s. No answer: the terminal goes on asking, as always. With the voice off, Gate and the notices are as today; with a card up, no notice besides; a card that went unseen leaves its notice.
- AC34: With several waiting, one card at a time, Willow's own first and the rest in order, with the project's name and how many more; a new one never takes the place of the one in sight nor interrupts the person.
- AC40: With Do Not Disturb on, or another app recording (a call), the cards of Claude Code are seen and not spoken. With the screen locked, nothing at all is spoken nor heard.
- AC35: "Open the shop in Claude Code" opens a terminal there, or brings the one that is open; "go on with" takes up its last talk. Two projects that fit: it asks which, and the whole name settles it. "How are my agents doing?" says each one's state.

**Settings and help**
- AC41: Settings changes, without losing the talk: the voice and its engine, its manner, the microphone that opens by itself, whether talks are kept, the calendar (D22) and, with a plan and a key, who pays (D21). "What you can ask me" shows one example of each kind of thing (the user stories and the tables A to E), and a click says it.

**Kinobu**
- AC36: A voice.json of 0.5.1 is read and its voice and manner kept; 0.5.1 reads the one of 0.6 (`kinobu rollback`).
- AC37: An update brings what it needs, `kinobu remove` takes out everything, the talks and the memory too, and `bash tests/run` is green at each commit.
- AC38: Every text is in the six languages.

## Order
Each part leaves a Willow that works and can be tried: the ground, time (what made the author stop using it), quicker, the hands, what is the person's own (memory, Settings, projects), and the end. One by one, in [tasks.md](tasks.md).

## Risks
- What is said near the microphone can be taken for a yes: D6.
- A badly heard order: level 3 always shows the exact action, never only the sentence.
- Two cards asking the same, Gate's and Willow's, or Willow's and the session's: AC13 and AC33.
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
- D23: **Claude Code's voice comes turned off, and it is offered once**, so that people know it is there: the first time that Willow opens on a computer with Claude Code, a card says what it does, with "Turn it on" and "Not now". It does not come back; the switch
  stays in the menu, and Sprout tells it too.
- D24: Closing a window asks for a click, because it cannot be undone. **To be looked at again with the author when it can be tried** (T11): they are not sure of it.
- D25: A talk's title is its first words, which costs nothing, and the person can change it.
- D26: **The microphone never opens by itself for Claude Code**: it reads the question, and the key or a click answers.
- D27: Dictating to Claude Code takes **the key twice**: it ends the dictation and shows the last text, and then sends it. What goes is always what was seen.
- D28: With "it has finished" in sight, **the key speaks to that project**, for a minute; a button of the card turns it to Willow.
- D29: **Closing Willow with something under way does not stop it**: it ends, and a notice says so; if it has to ask, Gate opens.
- D30 (2026-12-18): **Smaller, so that one person can keep it up.** It is above all a tool for the author, and it must not rest on what changes without telling. GNOME does not worry them: Ubuntu keeps it still. Claude Code does: what is documented (the headless talk, MCP, the hooks) stays; reading the titles of its terminals and writing in them goes.
  What waits is optional and comes in later versions (0.6.1 on) if it is missed; what is out is not ruled out, and is to be looked at again.
- D31 (2026-12-18): with several accounts, the first of GNOME's list that can be written, and the answer says which; Settings changes it. The card of D22 waits (T9).
- D32 (2026-12-18): what is left of the Claude plan is shown by Willow and by nothing else of the system. In 0.6, as a line in its Settings (T18b); the bars of AC27 wait with the large window (T15b).

## Open questions
None. Those that come up while building are asked to the author, never guessed.
