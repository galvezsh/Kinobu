# Willow 0.6 — how
What and why: [spec.md](spec.md). Every fact it rests on was tried on 2026-12-13 and is in [facts.md](../facts.md), from "Willow 0.6" to "Handy's own words"; what was asked and answered is at the end.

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
`src/kinobu/willow/` has no GTK in it and is tested alone; the windows are in `src/kinobu/apps/`. Nothing in `willow/` imports `kinobu.apps`, but `theme` and `ripple_settings`, for K4.

| Module | What it has |
|---|---|
| `willow/settings.py` | `load() -> dict`, `save(dict)`: voice.json |
| `willow/claude.py` | All that is Claude Code's. `Talk(on_event)`: `send(text)`, `mode(name)`, `interrupt()`, `stop()`; `models()`, `paid_by()`, `sessions()` (`claude agents --json`), `ask_once(prompt, text, tools, model)` for the helper of the web |
| `willow/prompt.py` | `talk(config, memory)`, `web()` |
| `willow/tools.py` | `Tool(name, about, inputs, level, run, voice_yes=True)`, `TOOLS`; each `run(desk, **args) -> Done(text, undo=None, card=None, private=False)` or raises `Refused(text)` |
| `willow/desk.py` | `Desk.call(name, args, cancelled) -> str`: level, card, taint, the list of undos. The only way to a tool |
| `willow/server.py` | The MCP server: gives the list of `TOOLS`, passes each call to the desk through the socket, reads while it waits |
| `willow/shell.py` | The extension's door; `NoDoor` when it is not there |
| `willow/windows.py`, `files.py`, `agenda.py`, `computer.py`, `settings_tools.py`, `projects.py`, `memory.py`, `web.py` | What the tools do, one subject each |
| `willow/talks.py` | Past talks |
| `willow/hear.py`, `speak.py` | `Listener`, `transcribe`, `Speaker`, taken out of `willow.py` |
| `willow/relay.py` | Claude Code's voice: the queue of cards, what each event says, writing in a terminal |
| `apps/willow.py` | `main`, the `Adw.Application`, the state of the talk, the D-Bus object for `kinobu-notify` |
| `apps/willow_capsule.py`, `willow_large.py`, `willow_cards.py`, `willow_orb.py` | The two windows, the cards both use, the orb |

**One talk, two windows**: `apps/willow.py` holds the talk (`Conversation`, a `GObject` with signals `heard`, `said`, `card`, `did`, `state`); both windows only draw it. Opening large hides the capsule and goes on.

## How a call goes
1. `claude` starts with `--tools ""`, `--strict-mcp-config`, `--mcp-config` (the server, with the socket's path and a random word in its environment), `--allowedTools mcp__willow`, `--setting-sources ""`, `--no-session-persistence`, `--disable-slash-commands`, in an empty folder of its own (`$XDG_RUNTIME_DIR/kinobu-willow`, 0700), without `ANTHROPIC_API_KEY` and `ANTHROPIC_AUTH_TOKEN` unless D21 says so.
2. The `init` message is read: `willow` not `connected` → AC6, and the talk does not go on.
3. The server passes `{"word", "id", "name", "args"}` to the socket and waits; on `notifications/cancelled` it sends `{"cancel": id}`.
4. `Desk.call` checks the name and the inputs against `inputs`, the level and the taint; level 3 and 4 put up the card and wait; then it runs, keeps the undo and gives the text back. A cancelled call that has not begun does nothing; one that has begun ends and is told.
- The text of a file or of the web goes inside `<document>` or `<from-the-web>`, and the prompt says that nothing in there is an order. It is the second wall: the first is the level.
- **Taint**: a result with `private=True` (a file read, selected text, the clipboard, the calendar, the screen, the log) marks the talk. From then on `web_ask` and an `https` address in `open` go up to level 3, unless the person said that address. The mark goes with a new talk.
- A no is given back as `The person said no. It was not done. Do not try it another way.`

## The table of tools
Level as in spec.md. "Voice": whether a yes by voice is enough. Every row has its test in `test_willow_tools.py`: its level, its undo, and what it refuses.

| Tool | Inputs | Level | Voice | Undo | On |
|---|---|---|---|---|---|
| `windows` | | 1 | | | The door |
| `window` | `window`, `do`: front, left, right, maximize, minimize, next_workspace, previous_workspace, other_screen | 2 | | Place, size, state and workspace of before | The door |
| `window_close` | `window` | 3 | no | None | The door (`delete`: an app with something unsaved asks by itself) |
| `open` | `what`: an app, a folder, a file or an `https` address | 2 (taint: 3) | yes | None | `Gio.DesktopAppInfo`, `Gio.AppInfo.launch_default_for_uri` |
| `selected` | | 1, private | | | The door |
| `write` | `text` | 3 | yes | Ctrl+Z in that window | The door; only after `selected`, or where the cursor is if the person asked for it |
| `copy` | `text` | 2 | | The clipboard of before, whatever it was | The door |
| `screen` | | 1, private | | | `kinobu-do screenshot`'s function; the picture goes back as an MCP image |
| `files_find` | `words`, `kind`, `folder`, `since`, `until` | 1 | | | `localsearch`, then names |
| `file_read` | `path` | 1, private | | | 20,000 characters at most, and it says if there is more |
| `files_change` | `do`: move, rename, sort_by_month, sort_by_kind, trash, compress; `paths`, `to` | 3 | yes | Each one back to its place | `Gio.File` |
| `note_new` | `title`, `text` | 2 | | To the trash | Documents, `.txt` |
| `calendar` | `start`, `end`, `words` | 1, private | | | `agenda.py` |
| `calendar_add` | `title`, `start`, `minutes`, `all_day`, `repeats`, `until`, `notice`, `place` | 2 | | Deleted | `agenda.py`, D22 |
| `calendar_change` | `id`, `do`: move, rename, cancel; `start`, `title`, `which`: this, all | 3 | yes | The text of before written back | `agenda.py`; guests → `Refused` |
| `remind` | `text`, `when` or `minutes` | 2 | | Deleted | Today: this computer's calendar, 5 min long, notice at its time. From tomorrow on: as `calendar_add` |
| `sound` | `what`: volume, mute, unmute; `value` | 2 | | The level of before | `do.py` |
| `music` | `do`: play, pause, next, previous, what | 2 | | None | `do.py` |
| `setting` | `name`: brightness, night_light, do_not_disturb, style, theme, wallpaper, icons, font, power_mode, scroll_speed, gesture, wifi, bluetooth; `value` | 2; wifi and bluetooth off, 3 | yes | The value of before | `do.py`, `theme.py`, Ripple's `save` |
| `settings_open` | `page` | 2 | | None | `do.py` `PANELS` |
| `computer` | `topic`: summary, disk, memory, battery, network, sound, graphics, updates, errors, processes, kinobu | 1; errors, private | | | `computer.py`: a fixed list of commands per topic, none with words of the model |
| `repair` | `name`: sound, bluetooth, network, printing, packages | 3; the last four ask for the password | no | None | `computer.py` `REPAIRS` |
| `app_find` | `words` | 1 | | | APT and snap |
| `app_change` | `do`: install, remove, update; `name` | 4 | no | None | `pkexec apt-get` or `snap`; `name` is one that `app_find` gave; what goes or comes is read from `apt-get -s` first; if `gnome-shell`, `gdm3`, `ubuntu-desktop*`, `linux-image*`, `systemd` or an essential package would go → `Refused` |
| `guide` | `name`: the names of the guides of `skills/kinobu-system/` | 1 | | | `Paths.installed().skills`; nothing else by this way |
| `key_find` | `words` | 1 | | | `shortcuts.tsv` |
| `agents` | | 1 | | | `claude.sessions()` |
| `agent_open` | `project`, `go_on`, `with_my_words` | 2 | | None | `projects.py`. With `with_my_words`, the task is **the person's last sentence as it was said**, put by the code |
| `web_ask` | `question`, `address` | 1 (taint: 3) | yes | | `web.py`: Haiku with `WebSearch` and `WebFetch` and nothing else; 1,500 characters at most |
| `remember` | `do`: keep, forget; `text` | 2 | | The line of before | `memory.py` |
| `undo` | | 2 | | | The last of the list |
| `think_more` | `why` | 1 | | | Automatic |
| `goodbye` | | 1 | | | Closes when it has finished speaking |

## Decisions
- **What is never read** (`files.FORBIDDEN`, against `Path.resolve()`, so links too): anything hidden (a part of the path that starts with a dot) inside the home folder; outside of the home and of `/media`, `/run/media` and `/mnt`, everything; by name, in any place, `*.env`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.kdbx`, `id_rsa*`, `id_ed25519*`; `snap/*/common` (browsers' profiles). They are not listed either: "there is a file there that I do not read" is not said, because its name may tell.
- **A card** waits 120 s. The yes and no of each language are two lists in `files/i18n/*.json` (`yes_words`, `no_words`), compared with the whole sentence in lower case and without signs. The microphone is deaf while Willow speaks, as today, so it does not answer itself.
- **Which card**: the capsule's or the large window's while one is on the screen; if not, Gate, opened with `--detail` (the list, one per line, up to 4,000 characters instead of 600) and `--terminal ""`, which then has no such button.
- **Models**: Quick `haiku` low, Balanced `sonnet` medium, Deep `opus` high, Custom what the person chose. Changed with `set_model` and `apply_flag_settings`; the list for Custom, from `initialize` (those with `overflow`, under "Older").
- **Automatic**: the talk is at Quick. `think_more` (the sentence of the prompt is the one tried, in evals.md) makes the host send `set_model sonnet` before the tool answers `You are the stronger model now. Think it over and answer the person yourself, short and spoken.`; with the `result` of that turn, back to `haiku`. Asked for by the person ("piénsalo bien"), the same with `opus`: `think_more` has `deep: true`, taken only if that sentence has one of the words of `deep_words`.
  From 90 % of the 5 hours, `think_more` answers `Not now: little of the plan is left. Answer it yourself and say so.`
- **Who pays** (D21): `paid_by()` is `plan` when `account.subscriptionType` is there, `key` when `ANTHROPIC_API_KEY` is in the environment and nobody is signed in. `voice.json` `pay`: `plan` (default) or `key`. The money is `total_cost_usd` of each `result`; the month's, `~/.local/state/kinobu/willow-spent.json` (`{"2026-12": 1.23}`), only with a key.
- **`voice.json`**, new keys: `mode` (automatic, quick, balanced, deep, custom), `custom` (`{"model", "effort"}`), `pay`, `calendar` (uid or ""), `claude_voice` (false), `claude_voice_offered` (false), `aloud` (true), `keep_talks` (true). `power` goes on being written for 0.5.1: `strong` for balanced and deep, else `quick`. Read without `mode`: `quick` → automatic, `smart` → custom (haiku, high), `strong` → balanced.
- **A talk's file**: `~/.local/share/kinobu/willow/talks/2026-12-13-174200.jsonl` (folder 0700, file 0600), a line each, `{"t": seconds, "who": "person" | "willow" | "did", "text": …}`. What was read in a document or a page is not in it, only what was said and the title of each thing done. Its title is the first six words of the first sentence, or the last line `{"t", "who": "title", "text"}`, which changing it by hand adds (80 characters at most; empty, the first words again). Written at each turn. Gone after 30 days, at Willow's start.
  "Go on with it" sends the last 12,000 characters, once, inside `<past>`. Opened again within 5 minutes, the talk goes on alone, from its file, the same way.
- **Memory**: `~/.config/kinobu/willow-memory.md` (0600), one `- ` line each, 100 at most, whole in the prompt.
- **The calendar** (D22): those written are the ones where `client.is_readonly()` is false. An account's is the one whose name is the account's, or else the first of its list. `set_dtstart` loses the zone: the `TZID` is kept.
- **The capsule's height over the dock**: 12 px above the work area; if Ubuntu's dock is at the bottom and hides, above its icons too (`dash-max-icon-size` + 40).
- **The extension's door**: name `os.kinobu.Shell`, object `/os/kinobu/Shell`, `Windows() → s`, `Act(u, s) → b`, `Put(u, s) → b` (a place given by `Windows`), `Selected() → s`, `Clipboard() → s`, `Keep()`, `Give()`, `Copy(s)`, `Type(u, s) → b`, `Press(u, s) → b` (only `enter`, `undo`, `next-tab`). `Type` and `Press` do nothing if that window is not in front.
  Any program of the session can call it. It gives none a new power: they can already use `ydotool`'s socket, which Kinobu starts. It is off with the screen locked.
- **Claude Code's voice**: `kinobu-notify` asks `voice.json` for `claude_voice`; on, it calls `Agent(event, json) → s` of `os.kinobu.Voice` (object `/os/kinobu/Voice`) with a time limit of its own hook; if it is not running, it starts `kinobu-launch voice --card`, which opens no window until there is a card, and ends 60 s after the last one. No answer in 3 s: Gate and the notices, as today.
  The hook's `timeout` in `settings.json` goes from 60 to 600 s; Gate's own wait stays at 45 s. While a card is up, `sessions()` each second, as `notify.gate` does (AC33).
- **What is spoken of a session** (V1): the first two sentences of `last_assistant_message`, without Markdown, 200 characters at most. No model sums it up: it costs nothing and nothing is made up.
- **Writing in a terminal** (V6): the window whose title has the session's name (`✳ NAME`); in front; `next-tab` until the title fits or the first one comes back; line breaks → spaces; `Type`, then the title is looked at again, then `enter`. Two sessions with that name, or none: the clipboard, and it says so.
- **What is asked to Gate, Seasons and Ripple**: `do.py`'s functions return their text and the value of before, and `main` prints it; `theme.py` (`apply`) and `ripple.py` (`gestures`, `save`, `set_scroll_speed`) already have theirs, but importing `ripple.py` loads GTK: those three go to `apps/ripple_settings.py`, which it imports. Nothing they do today changes.
- `kinobu-do` stays, with the same actions. `[[background]]`, `[[delegate]]` and `[[close]]` go: `think_more`, `agent_open` and `goodbye` take their place.
- **The installer**: `gir1.2-ecal-2.0` in `PROGRAMS` (`support`) and `ELSEWHERE`, with a `packages_step` in `blocks/voice.py`, so that an update brings it; `adopt.py`, `installed.json` and `kinobu remove` already know packages, and the folders of the person. No `keys()` are new. `ROLLBACK_FROM` stays.

## How it is tested
- **Unit**: `willow/` with a pretend `claude` (`tests/unit/pretend_claude.py`, which plays recorded messages), a pretend door and a pretend calendar. Never the real ones.
- **The evals** (`tests/evals/willow.py`, by hand: it spends the plan, some two points of the 5 hours): the real model with the real list of tools and a desk that does nothing, against evals.md.
- **The VM**: the door, the capsule and the calendar against the pretend account, with `tests/vm/willow.sh`, made out of the scripts of the trials.
- **The look**: `tests/desktop/shots.sh` with a scene per picture, light and dark, put next to `drafts/willow-ui/`.
- The author: their voice, their microphone, their Google account, a real session of Claude Code, VS Code.

## Risks
- The control messages (`set_model`, `interrupt`, `initialize`, `apply_flag_settings`, `can_use_tool`) are the Agent SDK's and are not in the CLI's documentation. All in `claude.py`, and each has a way without it: the process starts again with the last words.
- The title of the terminal, and `claude agents --json`, may change: V6 then goes to the clipboard and says so.
- Claude Desktop has not been tried: V is for the terminal until then.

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
