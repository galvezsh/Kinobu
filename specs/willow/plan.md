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
| F1 | **Answered for the terminal, 2026-12-13: yes** (facts.md, "Answering and speaking to a session"). With a `PermissionRequest` hook the question or the permission is seen in the terminal and on the card at once, the first answer wins, and the person's own words are taken. One thing to solve: a yes given in the terminal does not tell the hook (below). **Claude Desktop waits for the author**: not installed, and it needs their sign-in | V2, V3, V4 |
| F1b | **Answered, 2026-12-13: not through hooks.** They wake the session, but Claude Code marks what they bring as *not the person's*, on purpose, so anything that needs a yes is refused, and 8 in a row is the limit. It is not to be got round with words. **Pasting in that terminal is the person's own message** and goes well in the four cases (idle, working, with a question, with a permission). What is left is finding and raising the right window and tab: F3 and F6 | V6 |
| F2 | **Answered, 2026-12-13: all of it works** (facts.md, "The calendar from Python"). To decide: the default calendar is the one of this computer, so with an account Willow asks once which one it writes in; every appointment carries its own notice; one with guests is only read | C1, C2 |
| F3 | **Answered, 2026-12-13: yes** (facts.md, "The desktop from GNOME's extension"). With the screen locked the extension is off, and Willow says so. The selected text may be an old one: it is shown before it is used | A1, A2 |
| F4 | **Answered, 2026-12-13: yes** (facts.md, "A small window above the rest"), with two screens and two scales. To decide: what it does when a dock that hides comes out over it | The look |
| F5 | The least an MCP server over stdio must answer to the installed Claude Code | The tools |
| F6 | **Answered, 2026-12-13: there is something better than pasting.** GNOME itself writes the text in the window in front, without the clipboard and without `ydotool`. Pasting stays for where that does not reach (VS Code is still to be tried, on a real computer). For V6: the terminal and its tab are found by the name of the session | A2, V6 |
| F7 | **Answered, 2026-12-13** (facts.md, "GNOME's own index"). Text and PDF by what they say, in 0.01 s; Word and LibreOffice only by name: Willow opens those few itself (they are a zip with XML, standard library). No project with git is in it | B1 |
| F8 | Writing down pause by pause: several `handy -f` in a row or at once, and how much worse short pieces are than the whole | Spec, F2 |
| F9 | What a minute of Talk costs with the tools in place, against today; and what going on with a past talk of twenty turns costs | D4, D13 |
| F9b | Automatic: with a list of easy and hard questions, how often the quick model passes on what it should and what it should not, and how much longer the answer takes when it does | Spec, "Automatic" |
| F10 | `ANTHROPIC_API_KEY` in the environment: who pays, and how it is told | Risks |
| F11 | Opening a terminal in a project with the agent going on (`claude --continue`, `--resume`), and finding the project by its name among the folders with git or a `CLAUDE.md` | V5 |

## What the plan must decide
- **When Willow's card closes if the yes was given in the terminal** (F1): `PostToolUse` comes late with a long command. Looking at `claude agents --json` now and then while a card is open, or both.
- Only one hook answers for each session: `kinobu-notify permission` sends a question, a plan and a permission each to its own card, and leaves when the process of `claude` is gone.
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
