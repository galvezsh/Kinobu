<!-- Managed by Kinobu: rewritten on every run and update. Do not edit it, changes are lost: add your own skills next to this one. -->
# AI tools

Check what is installed with `command -v claude ollama`. The default agent (Super+Shift+Enter) is
the path in `~/.config/kinobu/agent`.

| Tool | Binary | Config | Global instructions | Update |
|---|---|---|---|---|
| Claude Code | `~/.local/bin/claude` | `~/.claude/` | `~/.claude/CLAUDE.md` | automatic, or `claude update` |

- Skills: `~/.claude/skills/`. @APP_NAME@'s skills are links to `@SYSTEM_DIR@/skills/`: `@APP_ID@-system` (this
  computer), `@APP_ID@-dev` (programs) and `@APP_ID@-council` (debating a decision). Add the user's
  own as normal folders next to them.
- The global instructions hold @APP_NAME@'s short note between `<!-- kinobu:begin -->` and
  `<!-- kinobu:end -->`, rewritten on every update; everything outside it is the user's.
- @APP_NAME@ never changes the agents' own permission settings.

## Kinobu Agent, the read-only investigator

A subagent (`~/.claude/agents/kinobu-inspector.md`) that runs the many commands a diagnosis needs in
its own context and returns a short report: Cause, Fix, Check, If it still fails, Needs sudo. It
never changes anything. For one quick command, run it yourself. Otherwise:

1. Delegate the question to `kinobu-inspector`.
2. Show the user the Fix and wait for their go-ahead, then apply it yourself.
3. Run the Check yourself (one to three short commands).
4. If it fails, send the subagent what you applied and what the check printed: it continues
   from there.
5. After two failed rounds, investigate yourself, even if it costs context.

When the report lists **Needs sudo**, ask the user to run those read-only commands (in Claude Code:
`! sudo …`) and pass the output back.

## Notifications

@APP_NAME@'s hooks in `~/.claude/settings.json` (next to other tools' entries, which are kept) show a
desktop notice when a task finished (20 s or more), the agent waits for the user (also an MCP
server asking for input or a background agent) or stops on an error; a click brings back the
agent's terminal. Each has its own sound (three quick notes up: finished; three down: failed; two: waits for an
answer; one: permission), silent with Do Not Disturb, with GNOME's alert sounds off or with the switch in Echo
(`@LAUNCHER@ notices`; `"agent_sounds": false` in `~/.config/kinobu/echo.json`). After a compaction, Claude Code is told to reread the project's CONTEXT.md. Permission requests open Gate (Allow, In
terminal, Deny); no answer leaves the decision to the terminal, and one given there closes Gate. A question or a plan
of the agent's is a notice, answered in the terminal. The notifier is `@NOTIFIER@`.
Willow has the same sounds and notices for what ends with its window closed or the screen locked, and Gate for its questions then.
To notify the user yourself (once per event, in their language, no personal data):

```bash
notify-send --app-name="Claude Code" --icon=utilities-terminal "✅ <project folder>" "<short text>"
```

## Local models and MCP servers

- Ollama: `ollama.service`, API on `127.0.0.1:11434`; change its settings with
  `sudo systemctl edit ollama` (a `[Service]` header), then restart it. `kinobu update` renews it, from its release on GitHub with its
  checksum: its own `install.sh` is not needed, and with an NVIDIA card it may bring a driver that is not Ubuntu's. LM Studio is updated by hand, with the `.deb` of its page (lmstudio.ai).
- MCP servers run with `npx -y <package>` (Node.js) or `uvx <package>` (uv).

## Willow, the voice assistant

A small window (Super+Shift+Space) that listens, or takes what is typed on it, and answers aloud in the language it is spoken to.

- **Using it.** The same key, or the button beside the microphone, stops it; Esc and its cross close it, always; Delete erases what it
  has heard so far; dragging moves it. Closed while it works, it ends and tells it in a notice. The talk is
  forgotten five minutes after it is closed.
- **What it is.** Claude Code headless, with a small model and a prompt of its own: none of its settings, hooks, skills or memory, and no
  shell, only its own tools.
- **What it does.** Looks at the computer, the screen, these guides and the web; opens apps, pages and folders; changes the sound, the
  music and the settings; moves, brings and closes windows; reads the selected text and writes in its place (never in a terminal); finds,
  reads, moves, renames and throws away files (to the trash) and writes notes; reads and changes the calendar (of the person's GNOME
  account, or this computer's) and sets reminders for any day; undoes what it did.
- **What it leaves to the person.** It opens Ubuntu's updater (they install), begins a mail in their app (they press Send; it finds and
  reads none), and opens the agent in a terminal for real work: in a project found by its name (a folder with git or a `CLAUDE.md`, three
  levels down from the home), going on with its last talk, or with the `kinobu-inspector` subagent, which is Claude Code's.
- **What it never touches.** Hidden folders, keys and `.env` files.
- **What asks first.** What is delicate, on a card of its window (in Gate while it is closed) with exactly what will be done: yes or no by
  voice, with a click, or Enter after a click on it; what goes out after reading something private, only with a click. With no answer in
  120 s, locked or asleep, it is not done. What it has just done shows its Undo button, if it has one.
- **What it keeps of the user.** Only what they ask it to remember, in `~/.config/kinobu/willow-memory.md`: plain lines that they can edit
  (its menu opens it). Claude Code's own memory is another thing.
- **Its settings.** The button with three dots, or `~/.config/kinobu/voice.json`: `mode` (automatic, which is quick and passes what needs
  thought to a stronger model; quick, balanced, deep; or custom, with `custom`: `model` and `effort`), `pay` (plan or key, for who has
  both), `persona`, `aloud` (false: only in writing), `calendar` (where it writes). Voices and models: `~/.local/share/kinobu/voice/`.
- **When it fails** it says why (no network, not signed in, the plan spent…). If it stays silent, check the voice engine in its settings and
  the sound mute.
