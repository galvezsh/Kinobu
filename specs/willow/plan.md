# Willow 0.6 — how
What and why: [spec.md](spec.md). What happens in each moment (keys, cards, closing, the locked screen): [states.md](states.md). Every fact it rests on was tried on 2026-12-13 and is in [facts.md](../facts.md), from "Willow 0.6" to "Handy's own words"; what was asked and answered is at the end.

## Technology
Nothing of the web, no Node, no Electron, one new package.

| Part | With |
|---|---|
| The windows | Python, GTK 4.22, libadwaita 1.9 (`Adw.OverlaySplitView` for the sides); the orb stays in `Gsk` paths |
| The capsule's place, windows, selected text, writing in an app | `shell@kinobu.os` (GJS), a D-Bus door |
| Who thinks | `claude -p` with `stream-json`, one process per talk, as today |
| Willow's tools | An MCP server over stdio, standard library, that Claude Code starts |
| The calendar | Evolution Data Server through `gir1.2-ecal-2.0` (the new package; it brings four small ones, 850 kB in all) |
| Files | `localsearch` (its database through `tinysparql query`), `pdftotext`, `zipfile` + `xml.etree` for Word and LibreOffice, `Gio` for the trash |
| Hearing and speaking | Handy; Kokoro and Piper in their own Python (uv), as today |

## The modules
`src/kinobu/willow/` has no GTK in it and is tested alone; the windows are in `src/kinobu/apps/`. Nothing in `willow/` imports `kinobu.apps`, but `i18n` (the texts), `theme` and `ripple_settings` (K4): none of the three has GTK.

| Module | What it has |
|---|---|
| `willow/settings.py` | `load() -> dict`, `save(dict)`: voice.json; `model(config) -> (model, effort)`; the voices, the language and the default agent |
| `willow/claude.py` | All that is Claude Code's. `Talk(on_event)`: `send(text)`, `mode(name)`, `interrupt()`, `stop()`; `models()`, `paid_by()`, `sessions()` (`claude agents --json`), `ask_once(system, text, tools, model, may, saw)` for the helper of the web: `may(tool, inputs)` decides on each call, `saw(result)` gets what it gave. `surroundings()`: the environment of all of Willow's processes |
| `willow/prompt.py` | `talk(config, memory)`, `web()` |
| `willow/tools.py` | `Tool(name, about, inputs, level, prepare, voice_yes=True)`, and the tools of every talk. `takes(required, **inputs)` makes the inputs, `misfit` checks them. `prepare(desk, **args) -> Plan(run, say="", lines=(), level=None, voice_yes=None, choices=())` changes nothing, and raises `Refused(text)` before any card; `run(choice) -> Done(text, undo=None, private=False, outside=False, pictures=())` does exactly that plan. `from_outside(what, text)`, `has_word(sentence, words)`, `plain(name)`: what several tools need |
| `willow/desk.py` | `Desk(ask, tools)`. `Desk.call(name, args, cancelled) -> str`: level, card, the two marks, the list of undos (`deeds`). `answer(…) -> Done` is the same with its pictures. The only way to a tool. `ask(plan, cancelled)` is the card: "yes" (or one of the plan's `choices`), "no", "else" or "nobody"; it goes when `cancelled` (an event) is set. `desk.leaving`: it has said goodbye. `desk.sentence`: what the person said last, as it was written down |
| `willow/server.py` | The MCP server: asks the desk for its list of tools, passes each call to it through the socket, reads while it waits. `Calls(desk)` is the desk's end: `config` is the file for `--mcp-config` |
| `willow/shell.py` | The extension's door; `NoDoor` when it is not there |
| `willow/windows.py`, `files.py`, `agenda.py`, `computer.py`, `settings_tools.py`, `projects.py`, `memory.py`, `web.py` | What the tools do, one subject each |
| `willow/talks.py` | Past talks |
| `willow/hear.py`, `speak.py` | `Listener`, `transcribe`, `Speaker`, taken out of `willow.py` |
| `willow/relay.py` | Claude Code's voice: the queue of cards, what each event says, writing in a terminal |
| `apps/willow.py` | `main`, the `Adw.Application`, the state of the talk, the D-Bus object for `kinobu-notify` |
| `apps/willow_capsule.py`, `willow_large.py`, `willow_cards.py`, `willow_orb.py` | The two windows, the cards both use, the orb |

**One talk, two windows**: `apps/willow.py` holds the talk (`Conversation`, a `GObject` with signals `heard`, `said`, `card`, `did`, `state`); both windows only draw it. Opening large hides the capsule and goes on.

## How a call goes
1. `claude` starts with `--tools ""`, `--strict-mcp-config`, `--mcp-config` (a file, 0600, with the server and, for its environment, the socket's path and a random word: in the command line everybody could read it), `--allowedTools mcp__willow`, `--setting-sources ""`, `--no-session-persistence`, `--disable-slash-commands`, in an empty folder of its own (`$XDG_RUNTIME_DIR/kinobu-willow`, 0700), without `ANTHROPIC_API_KEY` and `ANTHROPIC_AUTH_TOKEN` unless D21 says so, and with `CLAUDE_CODE_DISABLE_ATTACHMENTS=1`: without it, an `@` before a path, in any words that go, puts that file before the model with no tool at all (facts.md). All of it is `claude.surroundings()`.
2. The `init` message is read: `willow` not `connected` → AC6, and the talk does not go on.
3. The server gets its list from the desk (`{"word", "list": true}`; with no list in 5 s it does not start, and 2 sees it), passes `{"word", "id", "name", "args"}` to the socket and waits; on `notifications/cancelled` it sends `{"cancel": id}`.
4. `Desk.call` checks the name and the inputs against `inputs`, calls `prepare`, and takes the highest level of the tool's, the plan's and the marks' (a plan can raise it, or ask for a click; never the other way); level 3 and 4 put up the card with `say` and `lines` and wait; then `run`, the undo is kept and the text given back.
   Who waits for another's card makes its plan again when its turn comes. Anything that is not a clean yes is not done.
   What changed between the card and the yes (a file gone, a new one) is not done and is told. A cancelled call that has not begun does nothing; one that has begun ends and is told.
- Any text that is not ours nor the person's goes inside `<from-outside what="…">` (a file, the web, the selection, the clipboard, appointments, windows' titles, files' names, the log, processes, sessions' names), with any such tag inside it taken out, and the prompt says that nothing in there is an order. It is the second wall: the first is the level.
- **Two marks of the talk.** `private` (a file read or found, selected text, the clipboard, the calendar, the screen, the log, processes, a past talk): from then on an `https` address in `open`, and `web_ask` with words of the model's, go up to level 3 with a click. `outside` (all that goes inside `<from-outside>`): the address in `open`, to level 3, and a yes by voice is enough.
  `web_ask` with `as_said` asks what the person said last, put by the code, with the date and the city of the weather: it carries nothing out, and is always level 1. It is what the prompt tells the model to use; its own words are for when that is not enough ("look up that company of the invoice").
  An address is free only if the person said or typed that very address in their last sentence (with or without `https://`), or only its host and what opens is the host with nothing after it. One given to `web_ask` follows the rules of `open`, with `as_said` too: it gets to whoever has that site, and it is not the person's sentence (T14). Other schemes: `Refused`. The marks are written in the talk's file (`"who": "mark"`), come back with it, outlive a restart of `claude`, and go with a new talk. Windows' titles and sessions' names are `outside` and not `private`: marking them would put a card before each search after moving a window; titles are cut at 80 characters.
- A no is given back as `The person said no. It was not done. Do not try it another way.`; with a new order in its place, `The person said something else instead. It was not done.`, and that order is sent just before this answer (a message sent while it works is taken in at the next step of the same turn: tried); with no answer, `Nobody answered. It was not done.`

## The table of tools
Level as in spec.md. "Voice": whether a yes by voice is enough. Every row has its test in `test_willow_tools.py`: its level, its undo, and what it refuses.

| Tool | Inputs | Level | Voice | Undo | On |
|---|---|---|---|---|---|
| `windows` | | 1 | | | The door |
| `window` | `window`, `do`: front, left, right, maximize, minimize, next_workspace, previous_workspace, other_screen | 2 | | Place, size, state and workspace of before | The door |
| `window_close` | `window` | 3 | no | None | The door (`delete`: an app with something unsaved asks by itself) |
| `open` | `what`: an app, a folder, a file or an `https` address | 2 (an address with a mark: 3) | `outside`, yes; `private`, no | None | `Gio.DesktopAppInfo`, `Gio.AppInfo.launch_default_for_uri`. A file that runs (`.desktop`, `.AppImage`, any with its execute permission and no app of its own; `computer.RUNS`) → `Refused`. `browser` and `mail` are the person's own; two apps that fit → it says which; an address with a user, a port or a sign that hides where it goes → `Refused` |
| `selected` | `from`: selection, clipboard | 1, private | | | The door |
| `write` | `text` | 3 | yes | Ctrl+Z in that window, while it has stayed in front (Willow aside) and for 60 s; later, the text of before goes to the clipboard and it says so | The door; only after `selected`, or where the cursor is if the person asked for it. After `selected`: that window is brought back and the selection read again; another text, or no window → the clipboard. A terminal (`TerminalEmulator` in its `.desktop`) → `Refused`, and it offers `copy` |
| `copy` | `text` | 2 | | The clipboard of before, whatever it was | The door |
| `screen` | | 1 if the person's sentence has one of `screen_words`, else 3; private, `outside` | yes | | `kinobu-do screenshot`'s function; the picture goes back as an MCP image (JPEG, the long side at 1568 px), and its file does not stay |
| `files_find` | `words`, `kind`, `folder`, `since`, `until` | 1, private | | | `localsearch`, then names; and what Word, Excel and LibreOffice files say, the newest first, for 2 s at most |
| `file_read` | `path` | 1, private | | | 20,000 characters at most, and it says if there is more. `.docx`, `.odt`, `.xlsx`, `.ods` with `zipfile`; a picture, as an MCP image (the long side at 1568 px); a PDF with no text, its first 3 pages so (`pdftoppm`) |
| `files_change` | `do`: move, rename, sort_by_month, sort_by_kind, trash, compress; `paths` (files or folders), `to` | 3 | yes | Each one back to its place; the zip, to the trash | `Gio.File` |
| `note_new` | `title`, `text` | 2 | | To the trash | Documents, `.txt` |
| `calendar` | `start`, `end`, `words` | 1, private | | | `agenda.py` |
| `calendar_add` | `title`, `start`, `minutes`, `all_day`, `repeats`, `until`, `notice`, `place` | 2 | | Deleted | `agenda.py`, D22; read back after writing |
| `calendar_change` | `id`, `do`: move, rename, cancel; `start`, `title`, `which`: this, all, unknown | 3 | yes | The text of before written back | `agenda.py`; guests → `Refused`; `unknown` in a repeated one → the card has both (`choices`), and then no yes by voice |
| `remind` | `text`, `when` or `minutes` | 2 | | Deleted | With `minutes`, or for today: this computer's calendar, 5 min long, notice at its time. From tomorrow on: as `calendar_add` |
| `sound` | `what`: volume, mute, unmute, mute_microphone, unmute_microphone; `value` | 2 | | The level of before | `do.py` |
| `music` | `do`: play, pause, next, previous, what | 2, `outside` (a title may be that of any page) | | None | `do.py` |
| `setting` | `name`: brightness, night_light, do_not_disturb, style, theme, wallpaper, icons, font, power_mode, scroll_speed, gesture, wifi, bluetooth; `value` | 2; wifi and bluetooth off, 3 | yes | The value of before | `do.py`, `theme.py`, Ripple's `save`. The look is undone whole (`look.toml`, applied again), and only on top of a theme. `wallpaper`: a picture's path that is not hidden, on all the workspaces; `wallpaper`, `icons`, `font`: `theme` goes back to the theme's. `gesture`: `3-up apps` |
| `settings_open` | `page`: of Settings or of Seasons | 2 | | None | `do.py` `PANELS`, `SEASONS_PAGES` |
| `computer` | `topic`: summary, disk, memory, battery, network, sound, graphics, updates, errors, processes, kinobu | 1; errors and processes, private; those, disk and sound, `outside` (names that others gave) | | | `computer.py` `TOPICS`: a fixed list of commands per topic, none with words of the model. The Wi-Fi's name is never read |
| `repair` | `name`: sound, bluetooth, network, printing, packages | sound 3, the rest 4 | no | None | `computer.py` `REPAIRS`: the commands below, and no others |
| `app_find` | `words` | 1 | | | APT and snap |
| `app_change` | `do`: install, remove, update; `name` | 4 | no | None | `pkexec apt-get` or `snap`; `name` is one that `app_find` gave; what goes or comes is read from `apt-get -s` first; if `gnome-shell`, `gdm3`, `ubuntu-desktop*`, `linux-image*`, `systemd` or an essential package would go, or one that Kinobu itself needs (`PROGRAMS`) → `Refused`. In both APT and snap: APT's, unless it is only a step to the snap (its `Depends` or `Pre-Depends` has `snapd`) |
| `guide` | `name`: the names of the guides of `skills/kinobu-system/` | 1 | | | `Paths.installed().skills`; nothing else by this way |
| `key_find` | `words` | 1 | | | `shortcuts.tsv`; with none that fits, the whole list |
| `agents` | | 1 | | | `claude.sessions()`, without Willow's own (its folder) |
| `agent_tell` | `project`, `words` | 2 | | None | Puts up the card that dictates to that session, if it is open, with `words` waiting for the key (D27), or empty |
| `agent_open` | `project`, `go_on`, `words` | 2 | | None | `projects.py`. Already open: its window comes to the front and the words wait on its card for the key (D27) |
| `web_ask` | `as_said`, or `question` (400 characters at most, one line); `address` | 1 (marked private and not `as_said`, or with a mark and an address that the person did not say: 3) | `outside`, yes; `private`, no | | `web.py`: Haiku with `WebSearch` and `WebFetch` and nothing else; 1,500 characters at most, 90 s. `as_said` counts before `question`. An address that is a number, or of the home network → `Refused` |
| `remember` | `do`: keep, forget; `text` | 2 if it is what the person said (below), else 3 | yes | The line of before | `memory.py` |
| `undo` | | 2 | | | The last of the list |
| `think_more` | `why`, `deep` | 1 | | | Only in Automatic. The list of tools cannot change halfway through a talk: with a model chosen by the person it answers `The person chose this model. Answer it yourself.` |
| `talks` | `do`: find, go_on; `words`, `id` | 1, private | | | `talks.py`. `go_on`: the next turn goes with that talk |
| `large` | | 2 | | None | Opens the large window |
| `goodbye` | | 1 | | | Closes when it has finished speaking |

## Decisions
- **Which pages the helper of the web may open** (`web.Pages`; T14, for something that the spec did not see: Claude Code puts the person's e-mail address before the helper, with no way to take it out, and a page could make it write an address with that in it). The one it was given and those in the list of a search, always.
  One that it knows by itself, only while nothing has come back yet and the question is `as_said` or of a talk with no mark. Never one of the home network. The code decides it, call by call (`can_use_tool`), so a page that gives orders has nowhere to send anything. What it costs: it does not follow a link of a page, nor a page that sends to another site; it searches again.
- **A look that had to ask** (`screen`, `web_ask`) is not a thing done: "undo that" goes to what was done before it.
- **`words` of `agent_tell` and `agent_open`**: a piece of one of the person's last three sentences, word for word; the code looks for it there, without signs nor capitals, and takes it from there. Not found → the card, or the session, opens without words.
- **What is kept in the memory without a card**: the person's sentence has one of `remember_words`, and each word of five letters or more and each number of `text` is in their last two sentences. The text of the tool asks for their words. `forget` the same, against the line that goes.
- **What is never read** (`files.forbidden`, against `Path.resolve()`, so links too): anything hidden (a part of the path that starts with a dot) inside the home folder; outside of the home and of `/media`, `/run/media` and `/mnt`, everything (but the folders of apps and of Kinobu's guides, which have their own tools); by name, in any place, `*.env`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.kdbx`, `id_rsa*`, `id_ed25519*`; `snap/*/common` (browsers' profiles). It counts for every path of every tool, where something goes to included. A folder may be moved or thrown away whole with some inside: the card says "and N that I do not read". They are not listed either: "there is a file there that I do not read" is not said, because its name may tell.
- **A card** waits 120 s, in Gate too (`--timeout 120`). The yes and no of each language are two lists in `files/i18n/*.json` (`yes_words`, `no_words`), compared with the whole sentence in lower case and without signs. The microphone is deaf while Willow speaks, as today, so it does not answer itself.
- **Which card**: the capsule's or the large window's while one is on the screen; if not, Gate, opened with `--detail-file` (the whole list, one per line, in a file of `$XDG_RUNTIME_DIR/kinobu-willow`, 0600, which it scrolls) and `--terminal ""`, which then has no such button.
- **Models**: Quick `haiku` low, Balanced `sonnet` medium, Deep `opus` high, Custom what the person chose. Changed with `set_model` and `apply_flag_settings`; the list for Custom, from `initialize` (those with `overflow`, under "Older").
- **Automatic**: the talk is at Quick. `think_more` (the sentence of the prompt is the one tried, in evals.md) makes the host send `set_model sonnet` (the effort of that turn stays low: it changes only from the next turn, facts.md) before the tool answers `You are the stronger model now. Think it over and answer the person yourself, short and spoken.`; with the `result` of that turn, back to `haiku`. Asked for by the person ("piénsalo bien"), the same with `opus`: `deep: true`, taken only if that sentence has one of the words of `deep_words`, and then at any percentage.
  From 90 % of the 5 hours or of the week, `think_more` answers `Not now: little of the plan is left. Answer it yourself and say so.`
- **Who pays** (D21): `paid_by()` is `plan` when `account.subscriptionType` is there, `key` when `ANTHROPIC_API_KEY` is in the environment and nobody is signed in. `voice.json` `pay`: `plan` (default) or `key`, which counts when there are both; signed in without a plan is `key` too. The bars are for `plan`, the money for `key`. The money is `total_cost_usd` of each `result`, those of `web_ask` too; the month's, `~/.local/state/kinobu/willow-spent.json` (`{"2026-12": 1.23}`), only with a key.
- **`voice.json`**, new keys: `mode` (automatic, quick, balanced, deep, custom), `custom` (`{"model", "effort"}`), `pay`, `calendar` (uid or ""), `claude_voice` (false), `claude_voice_offered` (false), `aloud` (true), `keep_talks` (true). `power` goes on being written for 0.5.1: `strong` for balanced and deep, else `quick`. Read without `mode`: `quick` → automatic, `smart` → custom (haiku, high), `strong` → balanced.
- **A talk's file**: `~/.local/share/kinobu/willow/talks/2026-12-13-174200.jsonl` (folder 0700, file 0600), a line each, `{"t": seconds, "who": "person" | "willow" | "did", "text": …}`. What was read in a document or a page is not in it, only what was said and the title of each thing done. Its title is the first six words of the first sentence, or the last line `{"t", "who": "title", "text"}`, which changing it by hand adds (80 characters at most; empty, the first words again). Written at each turn. Gone after 30 days, at Willow's start.
  "Go on with it" sends the last 12,000 characters, once, inside `<past>`. Opened again within 5 minutes it needs none of this: the process is still there (states.md, "Closing").
- **Memory**: `~/.config/kinobu/willow-memory.md` (0600), one `- ` line each, 100 at most (the next one is `Refused`: it says that it is full and opens the file), whole in the prompt. It leaves no mark: it has only what the person asked to keep.
- **The calendar** (D22): those written are the ones where `client.is_readonly()` is false. An account's is the one whose name is the account's, or else the first of its list. `set_dtstart` loses the zone: the `TZID` is kept.
- **The capsule's height over the dock**: 12 px above the work area; if Ubuntu's dock is at the bottom and hides, above its icons too (`dash-max-icon-size` + 40).
- **The extension's door**: name `os.kinobu.Shell`, object `/os/kinobu/Shell`, `Windows() → s`, `Act(u, s) → b`, `Put(u, s) → b` (a place given by `Windows`), `Selected() → s`, `Clipboard() → s`, `Keep()`, `Give()`, `Copy(s)`, `Focus(b)`, `Esc(b)`, `Type(u, s) → b`, `Press(u, s) → b` (only `enter`, `undo`, `next-tab`). `Type` and `Press` do nothing if that window is not in front.
  It answers only to the process that owns `os.kinobu.Voice` on the bus (`GetNameOwner`), for it reads what is selected and copied. It is a fence and not a wall: while Willow is closed another program of the person could take that name; but such a program can already read and type as the person. It is off with the screen locked.
  `Keep()` and `Give()`: the clipboard of before, kept and given back, whatever it was. `Focus(b)`: the keyboard to the capsule, or back to the window of before. `Esc(b)`: Esc taken or given back, at the moments of states.md (`global.display.grab_accelerator`, not tried: T5b), with the signal `Escaped`. If Willow goes from the bus, the keyboard and Esc are given back.
- **Locked, off, asleep**: `org.gnome.ScreenSaver` (`GetActive`, `ActiveChanged`) and logind's `PrepareForSleep`. **Another app recording**: `pw-dump`, a running `Stream/Input/Audio` that is not Willow's and has no `stream.monitor` (the meters of Settings have it: seen). **The screen stays on**: `Gtk.Application.inhibit` with `IDLE`.
- **Claude Code's voice**: `kinobu-notify` (standard library only) looks in `voice.json` for `claude_voice`; on, it runs `run.py willow-call EVENT` (`apps/willow_call.py`, `Gio` without GTK) as it runs Gate, and prints the answer that it prints. In auto mode it waits its 4 s before, as today; questions and plans go by here too. `willow-call` calls `Agent(event, json) → s` of `os.kinobu.Voice` (object `/os/kinobu/Voice`), which answers at once with a number; what the person answers comes later, in the signal `Answered(id, json)`, or `Left(id)` when the terminal has to decide. If it is not running, it starts `kinobu-launch voice --card`, which opens no window until there is a card, and ends 60 s after the last one.
  It hears the signals only from the process that it called. No number in 3 s (8 s if it had to be started): it ends with 3, and `notify` goes on with Gate and the notices, as today. Never both: for a question or a permission, the card goes when its `willow-call` is no longer on the bus (given up, the hook ended, the session closed); those of "finished" and "failed" do not need it.
  The hook's `timeout` in `settings.json` goes from 60 to 600 s, and Willow lets go at 590; Gate's own wait for Claude Code stays at 45 s. While a card is up, `sessions()` each second, as `notify.gate` does (AC33).
- **What is spoken of a session** (V1): the first two sentences of `last_assistant_message`, without Markdown, 200 characters at most. No model sums it up: it costs nothing and nothing is made up.
- **Writing in a terminal** (V6): only windows of a terminal (as in `write`). The one whose title is exactly one sign, a space and the session's name (`✳ NAME`; the sign changes while it works); if none, each terminal window in turn, with `next-tab` until the title fits or the first one comes back, and left as it was if it is not there. Then: `sessions()` (waiting for a permission → the clipboard), line breaks → spaces, `Type`, the title and `sessions()` again, `enter`.
  Two sessions with that name, or none: the clipboard, and it says so. What was half written in that terminal goes with it: there is no way to know it, and it is seen, as the terminal is in front.
- **Projects**: the folders with `.git` or a `CLAUDE.md` in the home folder, three levels down, without the hidden ones, and those of `sessions()`. A name fits if it is whole, or if it has the words said; the whole one wins, always.
- **The repairs**, whole: sound, `systemctl --user restart pipewire pipewire-pulse wireplumber`; bluetooth, `systemctl restart bluetooth`; network, `systemctl restart NetworkManager`; printing, `systemctl restart cups`; packages, `dpkg --configure -a` and `apt-get -y --fix-broken install`, after `apt-get -s` and with the same refusals as `app_change`. All but the first with `pkexec`.
- **The key while Willow is running**: `launch.py` first calls `org.freedesktop.Application.Activate` of `os.kinobu.Voice` with `gdbus` (6 ms), and only starts the app if nobody answers: opening Python with GTK to pass on a key is 0.3 s each time.
- **How long a sentence takes to be ready** (AC4): an order uses its pieces, the last one already being written down at 0.5 s of silence; the whole is done again only in a dictation to Claude Code, when the key ends it.
- **Words of each language** in `files/i18n/*.json`: `yes_words`, `no_words`, `ordinals`, `deep_words`, `screen_words`, `remember_words`.
- **What is asked to Gate, Seasons and Ripple**: each function of `do.py` (`ACTIONS`) returns `Did(text, before)`, and `main` prints the text; `before` is the action that puts it back (`("volume", "45")`), empty if there is none, and `now(what)` reads the same at any moment: an undo first looks whether it has changed since; `theme.py` (`apply`) and `ripple.py` (`gestures`, `save`, `set_scroll_speed`) already have theirs, but importing `ripple.py` loads GTK: those three go to `apps/ripple_settings.py`, which it imports. Nothing they do today changes.
- `kinobu-do` stays, with the same actions. `[[background]]`, `[[delegate]]` and `[[close]]` go: `think_more`, `agent_open` and `goodbye` take their place.
- **The installer**: `gir1.2-ecal-2.0` in `PROGRAMS` (`support`) and `ELSEWHERE`, with a `packages_step` in `blocks/voice.py`, so that an update brings it; `adopt.py`, `installed.json` and `kinobu remove` already know packages, and the folders of the person. No `keys()` are new. `ROLLBACK_FROM` stays.

## How it is tested
- **Unit**: `willow/` with a pretend `claude` (`tests/unit/pretend_claude.py`, which plays recorded messages), a pretend door and a pretend calendar. Never the real ones.
- **The evals** (`tests/evals/willow.py`, by hand: it spends the plan, some two points of the 5 hours): the real model with the real list of tools and a desk that does nothing, against evals.md. Made in T3b, and each task adds its rows.
- **The VM**: the door, the capsule and the calendar against the pretend account, with `tests/vm/willow.sh`, made out of the scripts of the trials.
- **The look**: `tests/desktop/shots.sh` with a scene per picture, light and dark, put next to `drafts/willow-ui/`.
- The author: their voice, their microphone, their Google account, a real session of Claude Code, VS Code.

## Risks
- The control messages (`set_model`, `interrupt`, `initialize`, `apply_flag_settings`, `can_use_tool`) are the Agent SDK's and are not in the CLI's documentation. All in `claude.py`, and each has a way without it: the process starts again with the last words.
- The title of the terminal, and `claude agents --json`, may change: V6 then goes to the clipboard and says so.
- Claude Desktop has not been tried: V is for the terminal until then.
- What Willow remembers could go out in a search that a page asked for with hidden words: it has only what the person asked to keep, and the search is seen.
- With 36 tools in place of the 28 of the trial, the cost and the choice of the tool are measured again (T24).

## What was asked, and the answer
| | Answer | For |
|---|---|---|
| F1 | **Answered for the terminal, 2026-12-13: yes** (facts.md, "Answering and speaking to a session"). With a `PermissionRequest` hook the question or the permission is seen in the terminal and on the card at once, the first answer wins, and the person's own words are taken. One thing to solve: a yes given in the terminal does not tell the hook (below). **Claude Desktop waits for the author**: not installed, and it needs their sign-in | V2, V3, V4 |
| F1b | **Answered, 2026-12-13: not through hooks.** They wake the session, but Claude Code marks what they bring as *not the person's*, on purpose, so anything that needs a yes is refused, and 8 in a row is the limit. It is not to be got round with words. **Pasting in that terminal is the person's own message** and goes well in the four cases (idle, working, with a question, with a permission). What is left is finding and raising the right window and tab: F3 and F6 | V6 |
| F2 | **Answered, 2026-12-13: all of it works** (facts.md, "The calendar from Python"). Where it writes: D22. Every appointment carries its own notice; one with guests is only read | C1, C2 |
| F3 | **Answered, 2026-12-13: yes** (facts.md, "The desktop from GNOME's extension"). With the screen locked the extension is off, and Willow says so. The selected text may be an old one: it is shown before it is used | A1, A2 |
| F4 | **Answered, 2026-12-13: yes** (facts.md, "A small window above the rest"), with two screens and two scales. Over a dock that hides: "Decisions" | The look |
| F5 | **Answered, 2026-12-13** (facts.md, "Willow's tools"): four messages, and a card can keep a tool waiting for minutes. Willow must look at the `init` message and say when its tools are missing; what was cancelled is never done afterwards | The tools |
| F6 | **Answered, 2026-12-13: there is something better than pasting.** GNOME itself writes the text in the window in front, without the clipboard and without `ydotool`. Pasting stays for where that does not reach (VS Code is still to be tried, on a real computer). For V6: the terminal and its tab are found by the name of the session | A2, V6 |
| F7 | **Answered, 2026-12-13** (facts.md, "GNOME's own index"). Text and PDF by what they say, in 0.01 s; Word and LibreOffice only by name: Willow opens those few itself (they are a zip with XML, standard library). No project with git is in it | B1 |
| F8 | **Answered, 2026-12-13** (facts.md, "Dictation in pieces"): each pause of 0.5 s or more is written down while the person goes on, so that they see it, and at the end the whole is done again, in some 1.2 s for 47 s of speech, and that is the text that counts. With real voices and noise it may be worse: to be watched | Spec, F2 |
| F9 | **Answered, 2026-12-13** (facts.md, "What a talk costs"): with the 28 tools it costs less than today, because the prompt is shorter and there is no shell. Going on with a talk of twenty turns costs what three or four orders do, once | D4, D13 |
| F9b | **Answered, 2026-12-13**: 12 of 12 hard ones went up and none of the 12 easy ones, with the right sentence in the prompt (facts.md, "Passing a question"). The same turn goes on with the stronger model, some 2 s later. The list goes to `evals.md` | Spec, "Automatic" |
| F10 | **Answered, 2026-12-13: the key pays, without a word.** Who pays is D21: with a plan, Willow starts Claude Code without that variable | Risks |
| F11 | **Answered, 2026-12-13: yes** (facts.md, "Going on with a project"). First it looks whether that project is already open, and then brings its window | V5 |
