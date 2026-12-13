# Willow 0.6 — tasks
In order; each one leaves Willow working, with its tests and its texts in the six languages, `bash tests/run` green and one commit. `[high]`: on what touches permissions, files or other people's words, with `/effort high`. `[author]`: it needs them in front.
The modules, names and decisions are those of [plan.md](plan.md); what it must look like, the pictures named in `CONTEXT.md`.

## 1. Ground
- [ ] T1: `willow.py` split, and nothing else changes (AC36)
  - Files: `src/kinobu/willow/{__init__,settings,claude,prompt,hear,speak}.py`, `src/kinobu/apps/{willow,willow_orb}.py`; `VERSION` 0.6.0
  - Does: the classes of today move as they are: `Listener` and `transcribe` to `hear.py`, `Speaker` to `speak.py`, `Agent` → `claude.Talk`, `Sphere` to `willow_orb.py`, the prompts to `prompt.py`. `settings.load` reads and writes the new keys and `power` as in plan.md
  - Check: the tests of `TestWillow` and `TestWillowTurns`, pointing at the new places, pass unchanged; a `voice.json` of 0.5.1 → its `mode`; the one of 0.6 read with 0.5.1's rules → a valid `power`
- [ ] T2 `[high]`: the desk and the server (AC6, AC8, AC10)
  - Files: `willow/{tools,desk,server}.py`, `tests/unit/{pretend_claude,test_willow_desk}.py`; `run.py` (`willow-server`)
  - Does: `Tool`, `Done`, `Refused`, `Desk.call(name, args, cancelled)`, the socket with its word, the MCP messages of facts.md, the taint, the list of undos, with two tools: `undo` and `goodbye`. The card is a function given to the desk: `ask(card) -> bool`
  - Check: no level 3 tool runs without `ask` giving True, nor one cancelled before it began; a wrong word, an unknown name and inputs that do not fit are refused; the server answers `cancelled` while a call waits
- [ ] T3: the talk with tools instead of a shell (AC6, AC28)
  - Files: `willow/{claude,prompt}.py`, `apps/willow.py`
  - Does: the arguments of plan.md ("How a call goes"), `init` read, `mode()`, `interrupt()`, Automatic, who pays, the five reasons of AC6. `[[marks]]` go
  - Check: with `pretend_claude.py`: a server that failed, not signed in, limit reached, no network, no `claude` → its sentence; `think_more` → `set_model sonnet` and back at the `result`; from 90 % it does not go up
- [ ] T4: sound, settings, music, opening, the computer, the guide and the keys (AC24, K5, K6)
  - Files: `willow/{settings_tools,computer}.py`, `tools/do.py`, `apps/ripple_settings.py`, `tests/unit/test_willow_tools.py`
  - Does: `sound`, `music`, `setting`, `settings_open`, `open`, `computer`, `key_find`, `guide`, `screen`, each with its undo. `do.py` gives back text and the value of before
  - Check: one test per row of the table; `kinobu-do` prints the same as before (`TestDo`)
- [ ] T5: the capsule and its cards (AC1, AC2, AC7, AC9, AC11, AC12)
  - Files: `apps/{willow,willow_capsule,willow_cards}.py`, `files/extension/shell@kinobu.os/capsule.js`, `extension.js`
  - Does: `Conversation`; pictures 1, 2, 12 and 13; `capsule.js` as in facts.md ("A small window above the rest"); the yes and no lists
  - Check: `shots.sh` with the four scenes, light and dark, next to the pictures; in the VM, the window in front keeps the keyboard, and `tests/vm/lock.sh` as before; the lists of words with "sí", "sí, pero mañana", "no", "noche"
- [ ] T6: quicker, and seen as it is said (AC3, AC4, AC5)
  - Files: `willow/hear.py`, `apps/willow_capsule.py`, `tests/unit/test_willow_hear.py`
  - Does: pieces at 0.5 s of silence, two at once at most, the whole again at the end; the voice engine warm from the start
  - Check: with a recording made by Kokoro, the pieces and the whole as in facts.md; `[author]` AC4 timed with ten orders
- [ ] T7: Gate, the sounds and the notices (AC13, K1 to K3)
  - Files: `apps/gate.py`, `tools/notify.py`, `apps/willow.py`
  - Does: `--detail` up to 4,000 characters; no "In terminal" button without its text; `chime` and `notify` called by Willow when it is not in sight and not speaking
  - Check: a level 3 tool with the window hidden → Gate and no card; with it in sight → the card and no Gate

## 2. Time
- [ ] T8: the calendar (AC20, AC21, AC22, D22)
  - Files: `willow/agenda.py`, `catalogue.py`, `blocks/voice.py`, `tests/unit/{pretend_calendar,test_willow_agenda}.py`, `tests/vm/willow.sh`
  - Does: `calendar`, `calendar_add`, `calendar_change`, `remind`; the notice at its time; the zone kept; guests refused; the package
  - Check: unit, with a pretend EDS: a day with a change of hour, all day, a repeated one, only one time, an appointment of an unknown zone; the VM with the pretend account of facts.md: made, moved, undone, its notice with everything closed and after a restart; `kinobu update` from 0.5.1 brings the package, and `kinobu remove` takes it
- [ ] T9: which calendar, asked once (D22)
  - Files: `willow/agenda.py`, `apps/willow_cards.py`
  - Check: no account → this computer's; one → its own; two → the card, once; the one chosen is gone → asks again

## 3. The hands
- [ ] T10: the door (AC16, AC17)
  - Files: `files/extension/shell@kinobu.os/door.js`, `extension.js`, `willow/shell.py`, `tests/unit/test_extension.py`
  - Does: the methods of plan.md; `NoDoor` with the extension off, the screen locked or another GNOME
  - Like: `drafts/willow-trials/door@kinobu.test/extension.js`
  - Check: in the VM, each method; `Type` into a window that is not in front does nothing; `tests/vm/lock.sh` with no complaint
- [ ] T11 `[high]`: windows and text (AC16, AC17)
  - Files: `willow/windows.py`
  - Does: `windows`, `window`, `window_close`, `selected`, `write`, `copy`. `write` goes to the window that `selected` read
  - Check: the undo of each; the window in front changed, closed or another app's → nothing is written; `[author]` D24: whether the click to close stays
- [ ] T12 `[high]`: finding and reading files (AC14, AC18)
  - Files: `willow/files.py`, `tests/unit/test_willow_files.py`
  - Does: `files_find`, `file_read`, `FORBIDDEN` over `resolve()`; Word and LibreOffice with `zipfile`, 50 MB at most once opened
  - Check: each line of the list of paths, a link that leads into one, a loop of links, a zip that grows without end, a PDF with no text, a name with strange signs; `localsearch` missing → by name
- [ ] T13 `[high]`: changing files (AC19)
  - Files: the same
  - Does: `files_change`, `note_new`, with their undo; the list of the card is made by the code from what will really be done
  - Check: over a folder of its own: a taken name, the same file twice, no permission, another disk, stopped halfway (what was done can be undone), undone after a file was changed by hand → said, not touched
- [ ] T14 `[high]`: the web apart, and the taint (AC15)
  - Files: `willow/web.py`, `desk.py`
  - Does: `web_ask`; the taint of plan.md
  - Check: after `file_read`, `web_ask` and `open` with an address ask; an address that the person said does not; the helper has no tool but the two of the web; the hidden orders of evals.md

## 4. The large window
- [ ] T15: the window and the talk in it (AC25, AC27)
  - Files: `apps/{willow,willow_large}.py`
  - Does: picture 7, 7b; the sides; the bars or the money; the right side with what was done and what comes next
  - Check: the scenes, at 1300, 1000 and 720 px; by keyboard alone; each button with its name for the screen reader
- [ ] T16: the model (AC26, D16)
  - Files: the same, `willow_cards.py`
  - Does: pictures 10, 10b, 10c
  - Check: the pretend `initialize` → the list; changed halfway → the next `send` goes with it, the talk kept
- [ ] T17: past talks (AC29)
  - Files: `willow/talks.py`, `apps/willow_large.py`
  - Does: picture 8; the file of plan.md; search; 30 days; the setting; the title changed with a double click, F2 or the talk's menu
  - Check: permissions of folder and file; a broken line is skipped; nothing read from a document is in it; with the setting off, no file
- [ ] T18: the memory (AC30) and the menu (D17)
  - Files: `willow/memory.py`, `apps/willow.py`
  - Check: edited by hand → read in the next talk; a text of a page does not get in without the person asking (the tool says in the talk what it kept, with its undo)

## 5. The voice of Claude Code
- [ ] T19 `[high]`: the way from the hooks (AC31, AC33, AC34)
  - Files: `willow/relay.py`, `tools/notify.py`, `apps/willow.py`, `blocks/context.py` (the hook's 600 s). No D-Bus service file: `notify` starts Willow
  - Does: `Agent(event, json)`, the queue, `sessions()` while a card is up, back to Gate without an answer in 3 s
  - Check: unit with recorded hooks: a question with one and several answers, in one's own words, two questions, a plan (read, "Answer in the terminal"), a permission; answered there; Willow closed halfway → the terminal decides; with `claude_voice` off, not one call
- [ ] T20: its cards, and the offer (AC31, AC39)
  - Files: `apps/{willow_capsule,willow_cards}.py`
  - Does: picture 9; the card of D23, and a line in Sprout's page of Willow (`apps/welcome.py`)
  - Check: the scene; `[author]` with a real session
- [ ] T21 `[high]`: speaking to it (AC32)
  - Files: `willow/relay.py`, `apps/willow_capsule.py`
  - Does: picture 11; "Writing in a terminal" of plan.md
  - Check: in the VM, with `cat` in four tabs and their titles; the name twice, gone, the tab closed halfway → the clipboard; nothing that did not come from the microphone or the keyboard gets there; `[author]` with a real session, idle, working and with a question
- [ ] T22: projects (AC35)
  - Files: `willow/projects.py`
  - Does: `agents`, `agent_open`
  - Check: one that is open comes to the front; two that fit → it asks; none → says so; `with_my_words` puts the person's sentence, whatever the model gave

## 6. The computer, and the end
- [ ] T23 `[high]`: repairs and apps (AC23)
  - Files: `willow/computer.py`
  - Does: `repair`, `app_find`, `app_change`
  - Check: a name that `app_find` did not give, one with strange signs and one that takes `gnome-shell` away → refused; in the VM, `vlc` in and out, the password cancelled → said, nothing done
- [ ] T24: the evals (AC28, AC15)
  - Files: `tests/evals/willow.py`
  - Like: `drafts/willow-trials/{talk,e}.py`
  - Check: evals.md passes whole; its date and its count are written there
- [ ] T25: the whole (AC36, AC37, AC38)
  - Files: README, AGENTS.md, `files/skills/kinobu-system/*`, Sprout and Trail if a text of theirs names Willow, specs, CONTEXT.md
  - Check: the VM: an install from `clean`, an update from `v050`, `kinobu rollback`, `kinobu remove` (compared with `clean`); `git diff` read against each criterion, with `/effort xhigh`
- [ ] T26 `[author]`: their voice for some days, their Google account, VS Code, Claude Desktop
