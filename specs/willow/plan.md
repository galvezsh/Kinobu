# Willow 0.6 — how
Status: **to write**. Part of [spec.md](spec.md). Only what is known and what must be found out first is here; whoever writes the plan replaces this file's lists with the answers.

## Already proven (do not try again)
[facts.md](../facts.md), "Willow 0.6" (the messages, word for word) and "Handy's own words"; [today.md](today.md), "What was tried for 0.6" and the times of a turn.

## Technology
What Willow is made of today, and stays: nothing of the web, no Node, no Electron.

| Part | With | Why |
|---|---|---|
| The window | Python, GTK 4.22 and libadwaita 1.9 (`Adw.OverlaySplitView` for the sides, there in Ubuntu 26.04) | Takes the theme's colours, light and dark, and is the same as the rest of Kinobu's apps |
| The orb | `Gsk` paths, as now | Already there and moves with the voice |
| The capsule in its place, the windows, the selected text | GJS, in `shell@kinobu.os` | On Wayland an app can neither choose where it goes nor see the others; GNOME's extension can. Without it, the capsule is an ordinary small window |
| Willow's tools | A small MCP server in Python, standard library | Claude Code starts it by itself |
| The calendar | Evolution Data Server with `gir1.2-ecal-2.0` (95 kB). **The only new package** | GNOME Calendar and the person's accounts already live there |
| Past talks | Our own text files, one per talk; Claude Code keeps none of them (`--no-session-persistence`, as today) | Reading them asks no model, and nothing depends on its internal format |
| Claude Code's voice | Its hooks, through `kinobu-notify` | Documented, and already installed |
| What is spent | `rate_limit_event` of Willow's own talk (facts.md) | It comes with each answer, with no extra request. Its two windows are not in the documentation: if they are missing, the bars go away |
| Hearing and speaking | Handy; Kokoro and Piper in their own Python (uv) | No change |

## To find out before writing it
Each with a throwaway script or the test VM, never with the microphone or a sound on the author's computer. The answer goes to facts.md. F1 decides whether part V exists; F2 to F6 can change the design.

| | Question | Why it matters |
|---|---|---|
| F1 | **The trial of the debate**: a hook answers one real `AskUserQuestion` and one permission, in a terminal and in Claude Desktop. What the screen shows while the hook waits; whether answering in either place works and closes the other; several questions at once and free answers. Only the terminal works: V is for the terminal. Neither: there is no V2 nor V3, and Gate stays as it is | V2, V3 |
| F1b | **Speaking to a session** (the same trial). A `Stop` hook with `asyncRewake` waits in the background and wakes the idle session with the person's words: whether Claude takes them as the person's (they arrive as a system reminder), what the terminal shows, whether one can type there meanwhile, how long it may wait (its `timeout` counts) and what is left running when the session is closed. While it works: `additionalContext` of `PostToolUse`, and what it costs to run a hook at each tool. Not good enough: pasting in that terminal's window, or Handy as now | V6 |
| F2 | The calendar: `gir1.2-ecal-2.0` (not installed: in the VM). Which calendars can be written, the default one, the accounts of GNOME (with a made-up CalDAV server, never the author's account), repeated events, and whether the notice comes with GNOME Calendar closed. How an appointment with guests is told apart, and that changing it sends nothing unasked | C1, C2 |
| F3 | The extension's door: a D-Bus object of its own; listing, moving, halving and closing windows; the selected text and the clipboard; what happens while the screen is locked | A1, A2 |
| F4 | The capsule put in its place by the extension: above the dock, on the right screen, without taking the focus, with several screens and scales | The look |
| F5 | The least an MCP server over stdio must answer to the installed Claude Code | The tools |
| F6 | Pasting with `ydotool` in a normal app and in a terminal (Ctrl+V and Ctrl+Shift+V), and giving the clipboard back | A2 |
| F7 | `localsearch`: what Ubuntu indexes as it comes (folders, contents, PDF), and how it is asked | B1 |
| F8 | Writing down pause by pause: several `handy -f` in a row or at once, and how much worse short pieces are than the whole | Spec, F2 |
| F9 | What a minute of Talk costs with the tools in place, against today; and what going on with a past talk of twenty turns costs | D4, D13 |
| F9b | Automatic: with a list of easy and hard questions, how often the quick model passes on what it should and what it should not, and how much longer the answer takes when it does | Spec, "Automatic" |
| F10 | `ANTHROPIC_API_KEY` in the environment: who pays, and how it is told | Risks |
| F11 | Opening a terminal in a project with the agent going on (`claude --continue`, `--resume`), and finding the project by its name among the folders with git or a `CLAUDE.md` | V5 |

## What the plan must decide
- The modules that `willow.py` becomes, and how the capsule and the large window are one talk.
- **The table of tools**: name, what goes in and comes out, level, how it is undone, on what it rests. It is the heart of the safety: one row per tool, and a test per row.
- How a level 3 tool waits for the card, and for how long; what the model is told when the answer is no.
- The helper that reads the web: what it receives, what it returns, and that nothing it returns is taken as an order.
- The paths that Willow never reads, written one by one, and links that lead into them.
- The look in detail, from the pictures: narrow windows, many talks, long texts, the keyboard alone, a screen reader.
- A talk's file: where, its shape, its title (who writes it, without spending), what is left out of it, its permissions (0600), the 30 days, and what `kinobu remove` does with it. The same for the memory file and the undo list.
- Automatic ("Automatic" in the spec): the rules of the code, one by one, and the words of the tool that passes a question on; which model and effort Quick, Balanced and Deep are, and what happens to today's three powers (`quick`, `smart`, `strong`).
- V1: who writes the spoken sentences (the start of the last message, or a quick model), and whether it is on from the start.
- What is taken out of `kinobu-notify`, Gate, Seasons and Ripple into functions that Willow calls too (K of the spec), without changing what they do today; whether Gate needs a list for Willow's questions.
- Who shows a permission when Willow's voice is on, so that Gate and Willow never ask the same twice.
- `voice.json`: new keys; "power" keeps its meaning for an older version (`kinobu rollback`, AGENTS.md §4).
- The new package in the block, the list (`installed.json`) and the removal; the texts in six languages; `agents.md` of the skill, README, AGENTS.md.
- What stays of `kinobu-do`, for scripts and for who used it, and of `[[delegate]]`, which V5 takes the place of.
- How it is tested: the fake agent that sends recorded messages, the real one with a small model, the evals, the VM.
