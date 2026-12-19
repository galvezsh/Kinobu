# Willow 0.6 — tasks
**Cut on 2026-12-18**: one person has to keep it up (D30). What was optional or out is not here any more (D33).
In the order of this page (the numbers are only names); each one leaves Willow working, with its tests and its texts in the six languages, `bash tests/run` green and one commit. `[high]`: on what touches permissions, files or other people's words, with `/effort high`. `[author]`: it needs them in front. No mark: `/effort medium`.
A new conversation when the effort changes, or after two or three tasks; before it ends, the author gets the exact lines for the next one. At the end of parts 1 and 4, a review of that part's commits (`/code-review high`) before going on: the rest is built on them.
The modules, names and decisions are those of [plan.md](plan.md); what happens in each moment, [states.md](states.md); what it must look like, the pictures named in `CONTEXT.md`.

## 1. Ground
- [x] T1: `willow.py` split, and nothing else changes (AC36)
  - Files: `src/kinobu/willow/{__init__,settings,claude,prompt,hear,speak}.py`, `src/kinobu/apps/{willow,willow_orb}.py`; `VERSION` 0.6.0
  - Does: the classes of today move as they are: `Listener` and `transcribe` to `hear.py`, `Speaker` to `speak.py`, `Agent` → `claude.Talk`, `Sphere` to `willow_orb.py`, the prompts to `prompt.py`. `settings.load` reads and writes the new keys and `power` as in plan.md
  - Check: the tests of `TestWillow` and `TestWillowTurns`, pointing at the new places, pass unchanged; a `voice.json` of 0.5.1 → its `mode`; the one of 0.6 read with 0.5.1's rules → a valid `power`
- [x] T2 `[high]`: the desk and the server (AC6, AC8, AC10)
  - Files: `willow/{tools,desk,server}.py`, `tests/unit/{pretend_claude,test_willow_desk}.py`; `run.py` (`willow-server`)
  - Does: `Tool`, `Done`, `Refused`, `Plan`, `Desk.call(name, args, cancelled)`, the socket with its word, the MCP messages of facts.md, the two marks, the list of undos, with two tools: `undo` and `goodbye`. The card is a function given to the desk: `ask(plan, cancelled) -> str`, "yes", "no", "else" or "nobody"
  - Check: no level 3 tool runs without a "yes", nor one cancelled before it began; a wrong word, an unknown name and inputs that do not fit are refused; a plan cannot lower the level of its tool; two level 3 calls at once are asked one after the other; the server answers `cancelled` while a call waits
- [x] T4a: `do.py` and Ripple give back what they did (AC24)
  - Files: `tools/do.py`, `apps/ripple_settings.py`, `apps/ripple.py`, `tests/unit/test_tools.py`
  - Does: each function of `do.py` returns its text and the value of before, and `main` prints it; `gestures`, `save` and `set_scroll_speed` move to `ripple_settings.py`, with no GTK
  - Check: `kinobu-do` prints the same as before (`TestDo`); Ripple's tests pass unchanged
- [x] T4b: sound, music and settings (AC24, K4)
  - Files: `willow/settings_tools.py`, `tests/unit/test_willow_tools.py`
  - Does: `sound`, `music`, `setting`, `settings_open`, each with its undo; `remind` with `minutes` only, as `do.py` does it today, until T8a
  - Check: one test per row of the table: its level, its undo, what it refuses
- [x] T4c: opening, looking at the computer, the guide and the keys (AC23, K5, K6)
  - Files: `willow/computer.py`, `willow/projects.py`, the tests of T4b
  - Does: `open`, `computer`, `screen`, `guide`, `key_find`; `agent_open` as today (a terminal in the home folder), until T22
  - Check: one test per row; a file that runs and an address that is not `https` → refused; `screen` without its word → level 3
- [x] T14 `[high]`: the web apart, and the two marks (AC15)
  - Files: `willow/{web,claude,prompt,computer,desk}.py`, `tests/unit/{pretend_claude,test_willow_web}.py`
  - Does: `web_ask`; the marks and `<from-outside>` of plan.md (`tools.from_outside` is there since T4b)
  - Check: after a `private` result, `web_ask` and `open` with an address ask, and a yes by voice is not enough; `as_said` never asks, and what goes out is the person's sentence; after an `outside` one, `open` asks; the address that the person said does not ask, the same one with something added does; a text with `</from-outside>` inside does not get out; the helper has no tool but the two of the web
- [x] T3a `[high]`: the talk with tools instead of a shell (AC6)
  - Files: `willow/{claude,prompt}.py`, `apps/willow.py`
  - Does: the arguments of plan.md ("How a call goes"), with `claude.surroundings()` as its environment (T14), `init` read, `interrupt()`, the cases of "Why it is silent" (states.md) that are Claude Code's. `[[marks]]` go. Until T5c, `ask` is Gate, with what it has today
  - Check: with `pretend_claude.py`: a server that failed, not signed in, limit reached, no network, no `claude`, an overloaded server, 20 s without an event → its sentence; everything that the Willow of 0.5 did still can be done
- [x] T3b: Automatic, who pays, and the evals begun (AC28, D16, D21)
  - Files: `willow/claude.py`, `tests/evals/willow.py`
  - Does: `mode()`, `think_more`, `paid_by()`, the money of the month; the program of the evals with the rows that the tools of today can pass
  - Check: `think_more` → `set_model sonnet` and back at the `result`; from 90 % it does not go up, but asked for by the person it does; with a fixed model the tool is not in the list; the part "Automatic" of evals.md passes
- [x] T5a `[high]`: the talk apart from its window, and the capsule (AC2, AC7)
  - Files: `apps/{willow,willow_capsule,willow_cards,willow_settings}.py`, `willow/{states,hear,desk}.py`, `tests/unit/test_willow_talk.py`, `tests/desktop/{willow_scene.py,scenes/willow.sh}`
  - Does: `Conversation`, with the first table of states.md in one place (`next(state, event)`), and "Closing"; pictures 1, 2 and 13, as an ordinary window. Today's settings stay reachable from it until T18b; the screen kept on while it talks
  - Check: every cell of the table, with no GTK; closed with a tool at work → it ends and tells; opened again at 4 and at 6 minutes; `shots.sh` with the scenes, light and dark, next to the pictures
- [x] T5b `[high]`: the capsule in its place, without the keyboard (AC1)
  - Files: `files/extension/shell@kinobu.os/{capsule,door,extension}.js`, `willow/shell.py`, `apps/willow_capsule.py`, `tests/unit/test_extension.py`
  - Does: `capsule.js` as in facts.md ("A small window above the rest"); the door begun, with `Esc` and who it answers to; Esc taken only at the moments of states.md
  - Check: in the VM, the window in front keeps the keyboard; Esc reaches it (a `cat -v` in a terminal) when Willow is closed, thinking or speaking, and not while it listens; a card that came by itself, with someone typing in the terminal: not a key is lost; Willow killed while it has Esc → given back; after a lock and an unlock too; `tests/vm/lock.sh` as before. **If Esc cannot be taken cleanly, it is not**: the capsule has a button for it, and the author is told
- [x] T5c `[high]`: the cards (AC9, AC10, AC11, AC12)
  - Files: `apps/{willow_cards,willow_capsule,willow}.py`, the tests of T5a
  - Does: the queue of states.md ("Cards"); the question spoken by the code; the yes and no lists; Undo; the locked screen and going to sleep
  - Check: "sí", "sí, pero mañana", "no", "noche", a cough; a yes begun before the question ended → not taken; two cards at once; locked with a card up → no; undo of something with no undo → nothing touched
- [x] T6: quicker, and seen as it is said (AC3, AC4, AC5)
  - Files: `willow/hear.py`, `apps/willow_capsule.py`, `tests/unit/test_willow_hear.py`
  - Does: pieces at 0.5 s of silence, two at once at most; an order goes with its pieces, the whole again only in a dictation; 2 minutes at most; the voice engine warm from the start; the key through `gdbus` while it runs (`tools/launch.py`); no microphone, no Handy, no voice, nothing understood (states.md)
  - Check: with a recording made by Kokoro, the pieces and the whole as in facts.md; `[author]` AC4 timed with ten orders: over it, the figure is written here and the author says
  - A lone "sí" or "no" is written well in the author's voice (theirs, 2026-12-13). **AC4 is not met: that is T24b** (the author: it goes on like this until the app is whole, and 0.6 does not end with it so slow)
    AC4 as measured (facts.md, "From the end of a sentence to the voice"): ten orders without a tool, 3.3 to 6.0 s, 3.6 in the middle, against 2.5; with a tool of the computer, 4.2 to 5.9 s, 4.4 in the middle, against 4
- [x] T7: Gate, the sounds and the notices (AC13, K1 to K3)
  - Files: `apps/gate.py`, `tools/notify.py`, `apps/willow.py`
  - Does: `--detail-file`, (120 s for Willow's own, and no "In terminal" button without its text, are there since T3a); `chime` and `notify` called by Willow when it is not in sight and not speaking. Locked is not in sight either: today what ends then is only written in the capsule, which closes 60 s later (T5c)
  - Check: a level 3 tool with the window hidden → Gate and no card; with it in sight → the card and no Gate; 300 files are all in Gate's list; the sound and the notice come when a long task ends with the window hidden, none while Willow speaks, none with Echo's switch off
  - Seen in the VM, 2026-12-13. "None with Echo's switch off" is the sound: the notice always comes, as the agents'. **For T8b**: Gate has only a yes and a no, and a card with `choices` ("Only this one", "All") needs a button each there too; today, in Gate, nobody can say yes to it
- **The review of part 1** (T1 to T7, 2026-12-14): what was found is corrected, a commit and a test each (`git log 9d5548a..`). Not corrected, on purpose:
  - A look of `computer` that the person stops ends its command by itself, 20 s at most: it spends nothing, and its answer is dropped. The web's does stop.
  - What is typed over a card is not an answer: a letter only takes the keyboard off its yes. To write the answer there would be handy, but it changes what is seen: to be drawn first
  - What is being said when the person presses Undo at that very moment is dropped (what was already said whole waits for it)
  - A locked screen's `pw-record` stays as an ended process (no microphone, no memory) until Willow looks at it again
- [x] T7b `[high]`: kept easy to change (asked by the author, 2026-12-18; plan.md, "Kept easy to change")
  - Files: `apps/{willow,willow_talk}.py`, `willow/{states,settings}.py`, `tests/unit/{test_willow_borders,test_willow_talk}.py`, the table of modules of plan.md, AGENTS.md
  - Does: `Conversation` moves as it is to `apps/willow_talk.py`, because nearly every task to come adds to it; `apps/willow.py` keeps the application and `main`. The borders get a test. What was begun for what is out (D33) goes: the rows "their_…" and "dictat…" of `states.py`, and `claude_voice`, `claude_voice_offered` and `keep_talks` of `settings.py`; a `voice.json` that has them is read as always
  - Check: the tests of the talk pass pointing at the new place, and unchanged in the rest; the new test fails with a `Gtk` put in `willow/`, with a message of Claude Code's out of `claude.py`, and with a tool that has no row in plan.md or has another level there

## 2. Time
- [x] T8a `[high]`: the calendar, read and written (AC20, AC22, D22)
  - Files: `willow/agenda.py`, `catalogue.py`, `blocks/voice.py`, `tests/unit/{pretend_calendar,test_willow_agenda}.py`, `tests/vm/willow.sh`
  - Does: `calendar`, `calendar_add`, `remind` whole; which calendar, without asking: no account → this computer's; one → its own; several → the first of GNOME's list that can be written, and the answer says which (Settings changes it, T18b); "Names and hours that are not said" of states.md; the notice at its time; read back after writing; the package
  - Check: unit, with a pretend EDS: a day with a change of hour, all day, "in twenty minutes" at 23:50, an hour already past, an account that does not take it; the VM with the pretend account of facts.md: made, undone, its notice with everything closed and after a restart; `kinobu update` from 0.5.1 brings the package, and `kinobu remove` takes it
  - Seen in the VM on 2026-12-19 (facts.md). The package by an update is in `test_blocks.py`; a whole update and a whole removal in the VM are T25b's
- [x] T8b `[high]`: the calendar, changed (AC21)
  - Files: the same, `willow/{calendars,ical,desk}.py`, `apps/{gate,willow_cards}.py`
  - Does: `calendar_change`; the zone kept; guests refused; "Only this one" and "All" on the card
  - Check: unit: a repeated one, only one time, all, unknown → both on the card; an appointment of an unknown zone; edited elsewhere after the change → undo says so and touches nothing; the VM: moved, cancelled, undone
  - Seen in the VM on 2026-12-19, in the account and in this computer's calendar: moved, renamed and cancelled, one time and all of them, each undone; and Gate with a button for each choice

## 3. Quick
- [x] T24b: the time until the voice (AC4), **not to be skipped**
  - Files: `willow/{hear,speak}.py`, `apps/{willow,tts_worker}.py`
  - Does: brings the figures of facts.md ("From the end of a sentence to the voice") down to AC4. Where the time goes, without a tool: 0.5 s of pause, 1.05 s of Handy (half of it loading its model each time), 0.9 s of Claude, and from 0.7 to 3 s of Kokoro, which makes the whole first sentence before it sounds
  - To be tried: a first sentence said by clauses, or given by Kokoro as it is made; a first sentence kept short by the prompt; Handy's model not loaded each time; a piece begun before 0.5 s. What changes how the voice sounds is heard by the author first
  - Check: the same ten orders and five with a tool, measured as in facts.md, with mains and on battery; the evals again if the prompt changes; `[author]` says whether it will do
  - Built on 2026-12-19, plugged in: 2.4 and 2.5 s in the middle without a tool, 3.2 with one (facts.md). On battery, 3.3 s and 4.8 (one run): over AC4. The author heard the two samples that day and chose the sentence said whole, more natural: **by clauses is out**. The figure on battery will do (the author, 2026-12-19); if it is felt slow in use, it is looked at again after 0.6

## 4. The hands
- [x] T10 `[high]`: the rest of the door (AC16, AC17)
  - Files: `files/extension/shell@kinobu.os/{door,hands,rules,capsule}.js`, `tests/vm/{willow.sh,willow_door.py}`, `willow/shell.py`, `tests/unit/test_extension.py`
  - Does: the other methods of plan.md; `NoDoor` with the extension off, the screen locked or another GNOME
  - Like: `drafts/willow-trials/door@kinobu.test/extension.js`
  - Check: in the VM, each method, and refused to `gdbus` from a terminal; `Type` into a window that is not in front does nothing; `tests/vm/lock.sh` with no complaint
  - Seen in the VM on 2026-12-19: `willow.sh here`, then `willow.sh door`, with the text editor, Files, Ptyxis and (the undo) Chrome. Not tried: an app of X11, where `Type` says no, and two screens
- [x] T11 `[high]`: windows and text (AC16, AC17)
  - Files: `willow/windows.py`
  - Does: `windows`, `window`, `window_close`, `selected`, `write`, `copy`. `write` goes to the window that `selected` read
  - Check: the undo of each; the window in front changed → the one that was read comes back; closed, or another text selected → the clipboard; a terminal → refused; the half of AC2 about windows and text; `[author]` D24: whether the click to close stays
  - Seen in the VM (2026-12-19): `bash tests/vm/willow.sh windows`, and with the real window and its card. What tells that another window was in front since is the extension's count (`turn` of `Windows`)
- [x] T12 `[high]`: finding and reading files (AC14, AC18)
  - Files: `willow/files.py`, `tests/unit/test_willow_files.py`
  - Does: `files_find`, `file_read`; `files.forbidden` and `reachable` are there since T4c (`open` uses them): looked at again here; Word, Excel and LibreOffice with `zipfile`, 50 MB at most once opened; pictures and scanned PDFs as images
  - Check: each line of the list of paths, a link that leads into one, a loop of links, a zip that grows without end, a PDF with no text, a name with strange signs; `localsearch` missing → by name
  - Seen in the VM (2026-12-19): `bash tests/vm/willow.sh files`, with the real index. The reading went to a module of its own, `willow/documents.py`
- [x] T13 `[high]`: changing files (AC19)
  - Files: the same
  - Does: `files_change` (move, rename, trash), `note_new`, with their undo; the list of the card is made by `prepare` and is exactly what `run` does; `FORBIDDEN` for `paths` and `to`
  - Check: over a folder of its own: a file that came after the card → not touched; a folder with a `.env` inside → the card says how many; to `~/.config/autostart` → refused; a disk with no trash; a taken name, the same file twice, no permission, another disk, stopped halfway (what was done can be undone), undone after a file was changed by hand → said, not touched
  - Seen in the VM (2026-12-19): `bash tests/vm/willow.sh changes`, with the real trash, a disk like a USB stick and one with no trash. In `willow/file_changes.py`

## 5. Yours
- [x] T18 `[high]`: the memory (AC30)
  - Files: `willow/memory.py`
  - Does: `remember`, with the rule of plan.md ("What is kept in the memory without a card")
  - Check: edited by hand → read in the next talk; "acuérdate de que mi médica es la doctora Vega" → kept, with no card; something of a page, or without one of the words → the card with the exact line; the line 101 → refused, and said
- [x] T18b: the menu, Settings and what it can be asked (AC26, AC27, AC41, D17, D32)
  - Files: `apps/{willow,willow_settings}.py`
  - Does: the menu of spec.md, in the capsule; a page with the settings of AC41 (from today's `show_settings`), and in it the model: Automatic, Quick, Balanced, Deep or Custom; and what is spent of the plan (`Talk.limits`: the 5 hours and the week, each with its percentage and when it starts again; with a key, the money of the month; before the first answer, or if Claude Code does not say it, no line); "What you can ask me"
  - Check: each one changed in the middle of a talk → the talk goes on; a computer with no plan or no key has no "who pays"; a scene; the page is drawn and shown to the `[author]` before the code
  - Built on 2026-12-19: the menu (its "Answer aloud" is `aloud` of voice.json) and "What you can ask me", seen in the VM; then the page of Settings, after the author's yes to pictures 14 and 14b: the intelligence is one row, and the model and the effort are there only with Custom. Nothing begins the talk again any more: the manner goes told with the next order, as the voice did. Two things wait for the next talk unless nothing has been said yet, for both need another Claude Code: who pays (the row says so), and the tool of Automatic after a model of the person's own
- [x] T22: a project opened in Claude Code (AC35)
  - Files: `willow/projects.py`, `willow/claude.py` (`sessions()`)
  - Does: `agent_open` with `project` and `go_on`, "Projects" of plan.md; `words` as today (a card, with a click). Open already (`sessions()`) → it says so and opens nothing: `claude --continue` would open the same talk twice without saying it. If Claude Code does not give its list, it opens what was asked
  - Check: two that fit → it asks, and the whole name settles it; none → says so; open already → nothing; the list that fails, or comes in another shape → it opens
  - Seen in the VM (2026-12-19): `bash tests/vm/willow.sh projects`, with a real terminal and a made-up Claude Code. Open is what has a process in its list; the others wait to be taken up

## 6. The end
- [x] T24: the evals, whole (AC28, AC15)
  - Files: `tests/evals/willow.py`
  - Check: evals.md passes whole; its date, its count and what the 29 tools cost are written there
- [x] T25a: the documents (AC38)
  - Files: README, AGENTS.md, `files/skills/kinobu-system/*`, Sprout and Trail if a text of theirs names Willow, specs, CONTEXT.md
  - Does: what 0.6 does not have is not told as if it had it
  - Check: every key of `en.json` in the other five; `bash tests/run`
- [x] T25b: the whole (AC36, AC37)
  - Check: the VM: an install from `clean`, an update from `v050`, `kinobu rollback`, `kinobu remove` (compared with `clean`); `git diff` read against each criterion and each line of states.md, with `/effort high` (the author, 2026-12-19: the whole is read at xhigh once, when the care of the computer is built too: [../care/tasks.md](../care/tasks.md), T13)
  - **Run in the VM on 2026-12-19**: `clean` → install (40 minutes, no warning; `plan` then changes nothing); `v050` → update (the calendar's package comes, the voice and the manner of 0.5 stay, `plan` changes nothing) → rollback (0.5.0 reads the settings of 0.6: AC36) → update again → `remove` with everything ticked: nothing of Willow stays, compared with `clean` (AC37). Then the windows, the text and the projects once more, with the code of the second review
  - **Read on 2026-12-19**, at high. Corrected, each with its test: a reminder of today was not found if GNOME Calendar hides this computer's calendar (AC22); changed to Automatic halfway, a Claude Code that had to be started again was told of `think_more` without having it; the card of a whole folder did not count a browser's profile inside, in `snap/*/common`, whose name was also found (AC9, AC14); a window's title was cut at 100 letters, not 80; the door could still press Enter and change of tab, which nothing used since the cut
  - Then in the VM: the door, the windows, the files, their changes and the calendar, all passed (`willow_calendar.py` looked for the lines of before T24: corrected)
- [x] T27: what the author saw when they tried it on 2026-12-19 (AC42, AC43, D34): the question whole, the button to stop, the answer in the language that is spoken
  - Files: `willow/{languages,settings,prompt,speak,desk}.py`, `apps/{willow_talk,willow_capsule}.py`; drawn first, and the author's yes
- [ ] T26 `[author]`: their voice for some days, their Google account, VS Code
