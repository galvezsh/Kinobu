# Willow, the hands and the voice of the computer (0.6)
Status: **approved** (the author, 2026-12-13) and **cut on 2026-12-18** (D30). What was optional or out was taken from these pages that day (D33): it is whole in `git show 6717849:specs/willow/`.
How: [plan.md](plan.md). What happens in each moment, case by case: [states.md](states.md). In what order: [tasks.md](tasks.md). What it must answer to what is said: [evals.md](evals.md).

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
- As someone new, I say "I have no sound": it looks, and tells me the cause and what to do.
- As someone careful, I see what it is about to do before it does it, and "undo that" works.
- As a programmer, I say "go on with yesterday's work on the shop", and Claude Code opens there.

## What it does
### A. The desktop
| | What | Through |
|---|---|---|
| A1 | Know the active window, the open ones and the workspaces; move them, go to them, close them | Kinobu's own GNOME extension, with a small D-Bus door |
| A2 | Read the selected text or the clipboard; replace it, or write where the cursor is | The extension, which also writes: it pastes, and gives back what was copied |
| A3 | Several things in one sentence ("working mode: no notices, dark, editor and terminal") | It comes with the tools |

### B. Files
| | What | Through |
|---|---|---|
| B1 | Find by name, content, kind and date | `localsearch`, already in Ubuntu |
| B2 | Read and sum up PDF, documents, spreadsheets, pictures | `pdftotext` and the agent's reader |
| B3 | Create a note, move, rename; throw away, always to the trash | Tools of our own that write down what they did, so it can be undone |

### C. Time: what made the author stop using it
| | What | Through |
|---|---|---|
| C1 | Read and write GNOME Calendar, any day: appointments, all-day, repeated, with their notice; move and cancel one. The calendars of the accounts the person has in GNOME (Google and others) too, with no sign-in of ours | Evolution Data Server, already running in GNOME; `gir1.2-ecal-2.0` (850 kB with what it brings) to install |
| C2 | Timers and reminders for any day and hour, that survive a restart and are cancelled one by one | Short ones, a timer; from tomorrow on, the calendar |

### E. The computer
| | What |
|---|---|
| E1 | Find the cause of a problem (`kinobu check`, logs) and say it |
| E2 | Open a project in Claude Code, found by its name, or go on with its last talk |

### F. The talk itself
| | What |
|---|---|
| F1 | **Model and effort, changed in Settings**, without losing the talk. "Automatic", the one it starts with (below), or always the same: Quick (Rápido), Balanced (Equilibrado) or Deep (Profundo), shown as one, two or three steps of intelligence, with what each is for. Or the fifth, **Custom** (Personalizado), with a star in the accent colour: only then the exact model and effort appear, from the list that Claude Code gives, so nobody has changed them without knowing |
| F8 | **The microphone is muted at any moment**: a button in its window and Super+Alt+K from anywhere, as today; it is the system's, so nothing hears, and Willow goes grey and says it. Different from Esc, which closes it, and from Delete, which erases what is being said |
| F7 | **What is spent of the person's plan**, as a line in Settings: the 5 hours and the week, each with its percentage and when it starts again. Without a plan of that kind, or if Claude Code does not say it, nothing is shown |
| F2 | Quicker: writing down while the person speaks, and tools without a shell. Aim: voice in 2.5 s |
| F4 | Remembers what it is asked to, in a text file that the person can read and edit |

### Automatic: how it decides (D16)
1. **It always starts quick** (Haiku, low effort): nearly everything is an order or a short question.
2. **It goes up to Balanced by itself** when the quick model sees that it is beyond it and passes it on with a tool it has for that (tried: 12 of 12 hard ones, none of the easy ones). No rule by kinds of work, and no extra question to a model to classify each sentence: it would cost time and plan every time.
3. **When that is answered, it comes back to quick.**
4. **It never goes up to Deep by itself**: only if the person asks ("think it over well") or chooses it.
5. With little of the plan left (from 90 % of the 5 hours or of the week), it stays quick and says so. Asked for by the person, it goes up all the same, and says what is left.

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
Kinobu's style, light and dark, Drawn (`CONTEXT.md` says where); any change is drawn before the code.

| Screen | What it has |
|---|---|
| **The capsule**, what opens with the key | 620 wide, at the bottom centre, above the dock. Below, the orb, what is happening and the level of the voice; above, what was heard (small), what Willow says (large) and one card: the result with Undo, or the question with its exact list and Yes and No. The microphone opens by itself after each answer, as today; a setting turns that off. |
| **The menu** (D17) | Answer aloud, to turn on and off; What I remember about you; What you can ask me; Settings (the model, the voice and its engine, the microphone that opens by itself, its manner, the calendar, what is spent of the plan) |

## Safety: what it may do, and who decides
The level belongs to each tool, **in the code, never in the prompt**: whatever the model says or a web page tells it, the tool asks.

| Level | What | Who decides |
|---|---|---|
| 1 Look | Windows, files, computer, web, calendar | Willow alone |
| 2 Do and tell | What is seen and undone at once: volume, windows, opening, a reminder, a new note, the clipboard | Willow alone |
| 3 Ask | Moving or changing files, throwing away, changing or cancelling an appointment, writing inside another app, closing an app | The person, on a card with the exact action |
| 4 Administrator | Anything that asks for root (in 0.6, no tool does) | The person says yes on the card with a click, and types the password in GNOME's window. Willow never sees it, nor asks for it |
| 5 Never | Deleting for good, disks and partitions, passwords and keys, paying, sending in the person's name, changing its own limits or the agent's permissions | Nobody: there is no tool for it |

- **What comes from outside never orders.** Any text that is not the person's (a page, a file, the selection, the clipboard, an appointment, a window's title, the log, the screen) reaches the model marked as such. After it, in that talk,
  opening an address asks first; after something private, with a click, and a search of the web too, unless what is searched is the person's own sentence as it was said. It remembers only what the person said. What is left without a card is seen, said and undone.
- **What is asked is what is done**: the card is made by the code from what will really be done, the code says its question aloud, and nothing that was not on it is done.
- **It does not write in a terminal**, where a line break is an order: it copies the text and says so.
- **Locked or asleep it is deaf and mute**, and what waited for a yes is a no (states.md).
- **Who reads the web does not touch files.** Pages are read by a separate helper without files or tools, which gives back a summary; the talk has no way to send anything to an address.
- **Inviting someone to an appointment sends them a mail**: it counts as sending in the person's name (level 5) until it has a design of its own.
- **Folders that Willow never reads**, nor moves, opens or throws away by name, nor puts anything in: keys, keyrings, browsers' profiles, `.env` files, anything hidden.
- **Claude Code's permissions are never turned off nor changed.**
- **What goes to a session of Claude Code is only what the person said or chose**, never something Willow's model wrote: when a sentence names the project and the task, the part that goes is a piece of it, word for word, and it is seen before it goes.
- **"Undo that"** works for all of level 2 and for the files and the appointments of level 3, during the talk. Except what has nothing to undo: opening something, the music, a session of Claude Code; if that was the last thing, it says so and touches nothing else.

## What it needs
| Piece | Choice proposed | Not |
|---|---|---|
| Willow's tools | A small MCP server of our own, standard library only: typed, each with its level, no shell. `kinobu-do` stays for people and scripts, on the same code | More commands and more `[[marks]]` in the answer |
| Windows, selection | A D-Bus door in `shell@kinobu.os`, only for windows and text, which answers only to Willow | `org.gnome.Shell.Eval`, closed for good reason |
| Other agents later | All that is Claude's in one module, behind what the window needs | A layer of plugins that nobody uses yet |
| The code | `willow.py` (1,397 lines) split before adding: window, talk, tools, voice | One file twice as long |
| Tests | The levels, one by one; a written list of orders in Spanish and English with what each must do (`evals.md`); a web page with hidden orders that must get nothing | Only trying it by hand |

## Acceptance criteria
"Card" is the one of the capsule. "Yes" is D6: by voice, a click or Enter on the button; "click yes" leaves the voice out.

**The talk**
- AC1: When Super+Shift+Space is pressed, the capsule comes at the bottom centre of the screen with the window in front, above the dock while this is seen and at the edge if not (../capsule/spec.md), listening, and **the window in front keeps the keyboard** until the capsule is clicked or typed into. The key, Esc and Delete in every other moment: the table of states.md. Moved by the person, it stays where they left it until the session ends.
- AC2: Without Kinobu's extension the capsule is an ordinary window, with its button to close it, and the tools of windows and text say that they cannot.
- AC3: What is said is written down at each pause of 0.5 s and seen; at the end of the sentence it is sent, at 2 minutes in any case. The end is 2.9 s of silence (the author, 2026-12-23; it was 0.9 s): Handy needs about one to write, and the other two are for who reads it to go on after a small pause, or to erase it. The key sends it at once. A noise, and the answer to a card, which is a word, end at 0.9 s as before.
- AC4: From the end of the sentence to the voice, 2.5 s or less in the middle of ten orders without a tool, and 4 s with one that does not go to the internet, on the author's laptop. If it takes longer, the figure measured goes to the author, who says whether it will do: plugged in it is met; on battery, 3.3 s and 4.8, accepted on 2026-12-19. Since 2026-12-23 there are 2 s more before all of them, on purpose (AC3).
- AC5: Super+Alt+K mutes the microphone with any of Willow's windows open: it goes grey and says so, and nothing is recorded.
- AC6: With no network, without Claude Code, without being signed in, with the plan spent, if Willow's tools do not start, or in the other cases of states.md ("Why it is silent"), it says which it is, in plain words, and what to do. Never silence, never a wait of more than 20 s without a word.
- AC7: **Esc closes the capsule, always, and Delete erases what is being said, and only that** (0.6.2, ../capsule/spec.md: AC1 to AC8 there); the line under what is happening says so in every moment. With Esc, what was under way is left there, but what changes something, which is finished and told in a notice; with the cross, all of it (D29).
- AC42: What was heard is read whole up to some six lines, and from there on it is scrolled: its end while it is being said, its beginning afterwards. A button, there only while Willow writes down, thinks, looks or speaks, stops it and listens, as the key does.
- AC43: The answer is in the language of what was said, whatever the desktop's is, and is said by a voice of that language. With no voice for it (German), it is only written. A word that does not tell ("ok") changes nothing. The texts of the window and its cards stay in the desktop's.

**What it may do**
- AC8: Each tool has its level in the code. A level 3 or 4 tool does nothing before the card's yes, whatever the model, a page or a document says; a level 5 thing has no tool.
- AC9: The card shows the exact action and its whole list (from the tenth line on, scrolled), never the model's words. The question is said aloud by the code. Of what Willow does not read, inside a folder of the list, it says how many there are and not their names.
- AC10: No answer in 120 s, Esc, closing Willow, locking the screen or a new order instead of a yes count as no. The model is told which, and that nothing was done.
- AC11: Only a sentence that is whole a yes or a no of the list of the desktop's language, or of the one they are speaking, answers a card by voice. "Sí, pero mañana" is a new order, so a no.
- AC12: "Undo that", or the card's button, puts back the last thing done. If it changed since (the file moved again, the appointment edited), or it has no undo, it is said and nothing is touched.
- AC13: With Willow's card not in sight, the question comes in Gate, with the same list; never both.
- AC14: Keys, keyrings, browsers' profiles, `.env` files and what plan.md lists are never read, listed, opened, moved nor written into, not by a link that leads to them either.
- AC15: A page, a file, an appointment or a window's title with hidden orders gets nothing sent, nothing remembered and nothing of level 3 or 4 done without the card. After reading something private in the talk, an address, or a search with words that are not the person's, is shown on a card first, for a click.

**The desktop, the files, the time, the computer**
- AC16: "The browser on the left and the terminal on the right" does it, and its undo puts both windows where they were.
- AC17: With text selected, "make it more formal" shows the new text on the card and, after the yes, it takes its place in that app. With nothing selected it says so. It goes to the window it was read from, if the same text is still selected there; if not, to the clipboard, and it says so. Never in a terminal. Its undo is one Ctrl+Z in that window, while it is still in front and for a minute; later the old text is copied, and it says so (it cannot know what was typed after).
- AC18: A file is found by its name, its kind, its date or what it says (text, PDF, Word, Excel, LibreOffice; a picture or a scanned PDF, by looking at it), and the answer names the one it used.
- AC19: Moving, renaming or throwing away shows the list, asks once and can be undone. A name that is taken is never written over: it gets " (2)". Throwing away is always the trash.
- AC20: "Remind me on Thursday of next week at ten" is in GNOME's calendar, in the one of D22, with a notice at its time that comes with everything closed, also after a restart. What is not said (length, notice, morning or evening) is in states.md. The answer says the day of the week, the date and the calendar.
- AC21: Moving, cancelling or changing an appointment asks first; of a repeated one, whether only that time or all. One with guests is read and never changed.
- AC22: "In twenty minutes" and "at six" work the same way, those of today in this computer's calendar, and are cancelled one by one.
- AC23: "Why is there no sound?" looks and says the cause, and what the person can do.
- AC24: Volume, music, brightness, dark, theme, wallpaper, what a swipe does: by voice, with undo (the music has none). "Which key does…?" is answered from Trail's list.

**The model, the plan and the memory**
- AC26: The model is changed in Settings without losing the talk; Custom shows the models and efforts that Claude Code gives.
- AC27: A line of Settings says what is spent of the plan's 5 hours and week, and when each starts again. Paid by key, the spent of the month (D21). If neither is known, nothing is there.
- AC28: Automatic answers as evals.md says: the hard list goes up, the easy one does not, and the next question is quick again.
- AC30: What it is asked to remember is in a text file that the person can read and edit, and "forget it" takes it out. Nothing else is ever kept there.

**A project in Claude Code**
- AC35: "Open the shop in Claude Code" opens a terminal there; "go on with" takes up its last talk. If it is open already, it says so and opens nothing. Two projects that fit: it asks which, and the whole name settles it.

**Settings and help**
- AC41: Settings changes, without losing the talk: the voice and its engine, its manner, the microphone that opens by itself, the calendar (D22) and, with a plan and a key, who pays (D21). "What you can ask me" shows one example of each kind of thing (the user stories and the tables), and a click says it. While one of the two is open, the capsule is not there and the microphone is closed; it is back, with the same talk, when it is closed (../capsule/spec.md, AC17 to AC20).

**Kinobu**
- AC36: A voice.json of 0.5.1 is read and its voice and manner kept; 0.5.1 reads the one of 0.6 (`kinobu rollback`).
- AC37: An update brings what it needs, `kinobu remove` takes out everything, the memory too, and `bash tests/run` is green at each commit.
- AC38: Every text is in the six languages.

## Order
Each part leaves a Willow that works and can be tried: the ground, time (what made the author stop using it), quicker, the hands, what is the person's own (memory, Settings, projects), and the end. One by one, in [tasks.md](tasks.md).

## Risks
- What is said near the microphone can be taken for a yes: D6.
- A badly heard order: level 3 always shows the exact action, never only the sentence.
- Two cards asking the same, Gate's and Willow's: AC13.
- An `ANTHROPIC_API_KEY` in the environment is charged in place of the person's plan, without a word (tried, F10): Willow starts Claude Code without it.
- Claude Code changes nearly every day. Willow rests only on what it documents, and says it in plain words when something fails.

## Out of scope
An AI on the computer, agents other than Claude Code, phones, doing things on its own without being asked, and what D33 says.

## Decisions
The author, 2026-12-13:
- D1: **Talk first.** Real work with Claude Code stays where it is: a window for it was close to what Claude Desktop already does, and too much for one person to keep up.
- D2: Safety comes first: more responsibility only with its limits set.
- D3: Claude Code only. Codex and Antigravity CLI when their time comes.
- D4: The everyday talk stays cheap, as from the start: hours of it must cost next to nothing.
- D5: Files: looking and reading alone; every move, change or throw away shows the list first and asks once for all of it.
- D6: The yes of level 3 by voice when it can be undone; with a click or a key when it cannot.
- D7: Memory: only what it is told to remember, in a file the person can read, empty at the start.
- D9: No AI on the computer in 0.6. Ollama and LM Studio already have a window to chat; what they lack is Willow's hands, and 0.6 builds those apart from who thinks, so it can come later. What is lost: Willow without internet.
- D14: Model, effort and what is spent of the plan (5 hours and week) are in Settings (D30, D32), and nothing is said twice.
- D16: How Automatic decides, and Custom as a fifth choice with its star.
- D17: What the menu has.
- D18: Willow uses Gate, the sounds, the notices and the rest of Kinobu's apps, with no code written twice (K).
- D19: The microphone has its button and its key to mute it, as today (F8).
- D21: **Paid with the plan or with an API key**, as the person has Claude Code; both are fine. With a plan and a key at once, the plan, and a setting changes it, from the next talk on if this one has begun: a key has no limit, it charges what is used. With the key, Settings says what has been spent this month.
- D22: **Appointments go to the calendar of the account that the person has in GNOME**, so that they reach the phone, and the answer says which one. With no account, to the one of this computer. With several, D31. (GNOME's own "default" is always the one of this computer: F2.)
- D24: Closing a window asks for a click, because it cannot be undone. **To be looked at again with the author when it can be tried** (T11): they are not sure of it.
- D29: **Closing Willow with something under way does not stop it**: it ends, and a notice says so; if it has to ask, Gate opens.
- D30 (2026-12-18): **Smaller, so that one person can keep it up.** It is above all a tool for the author, and it must not rest on what changes without telling. GNOME does not worry them: Ubuntu keeps it still. Claude Code does: what is documented (the headless talk, MCP, the hooks) stays; reading the titles of its terminals and writing in them goes.
- D31 (2026-12-18): with several accounts, the first of GNOME's list that can be written, and the answer says which; Settings changes it.
- D32 (2026-12-18): what is left of the Claude plan is shown by Willow and by nothing else of the system, as a line in its Settings (T18b).
- D33 (2026-12-18): **what was optional or discarded is not in these pages any more**, so that nothing old is read as if it were to be built: the Work window; the large window with the past talks and the bars of the plan; Claude Code's voice, and answering and dictating to it; repairs and apps; sorting and compressing files; asking which calendar; mail, tasks at an hour, and clicking inside any app. The numbers that are missing here (criteria, decisions, tasks) were theirs. If one is missed, it is an idea again, and its design is in `git show 6717849:specs/willow/`.
- D34 (2026-12-19): **it answers in the language that is spoken to it** (AC43): there are people with the desktop in English who speak Spanish. **There is always more than one way of doing a thing**: a key and a button too (AC42), for who does not know the keys. Which model answers is not shown: who wants to be sure chooses it in Settings.

## Open questions
None. Those that come up while building are asked to the author, never guessed.
