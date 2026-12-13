# Willow 0.6 — how
Status: **to write**. Part of [spec.md](spec.md). Only what is known and what must be found out first is here; whoever writes the plan replaces this file's lists with the answers.

## Already proven (do not try again)
[facts.md](../facts.md), "Willow 0.6" (the messages, word for word) and "Handy's own words"; [today.md](today.md), "What was tried for 0.6" and the times of a turn.

## To find out before writing it
Each with a throwaway script or the test VM, never with the microphone or a sound on the author's computer. The answer goes to facts.md.

| | Question | Why it matters |
|---|---|---|
| F1 | With the person's own settings, Kinobu's hooks also fire in Willow's agent: `PermissionRequest` opens Gate at the same time as our card, and `Stop` sounds and notifies. How is it told that Willow is listening (a variable of the environment that `kinobu-notify` respects)? | W6, W9: two windows asking the same |
| F2 | Which folders count as trusted, and where it is written; what `--permission-mode` the session gets when the person has none set | W11, Safety |
| F3 | `ExitPlanMode`, questions with several answers and free answers, through `can_use_tool` | W5, W8 |
| F4 | Which events give the steps (the task tools), the changed files with their differences, and the subagents | W4 |
| F5 | A session of hours: compaction, the plan's limit reached, the network cut, Claude Code updating itself | W9, W12 |
| F6 | Leaving for the terminal and back: our process must end before `claude --resume`; what happens if both are open | W10 |
| F7 | `ANTHROPIC_API_KEY` in the environment: who pays, and how it is told | Risks |
| F8 | Super+Shift+Space a second time, with another window in front: does it reach Willow without taking the focus from it? | W1 |
| F9 | Writing down pause by pause: several `handy -f` in a row or at once, and how much worse short pieces are than the whole | W1, F2 of spec.md |
| F10 | The calendar: `gir1.2-ecal-2.0` (not installed: in the VM). Which calendars can be written, the default one, online accounts, repeated events, and whether the notice comes with GNOME Calendar closed | C1, C2 |
| F11 | `localsearch`: what Ubuntu indexes as it comes (folders, contents, PDF), and how it is asked | B1 |
| F12 | The extension's door: a D-Bus object of its own; listing, moving, halving and closing windows; the selected text and the clipboard; what happens while the screen is locked | A1, A2 |
| F13 | Pasting with `ydotool` in a normal app and in a terminal (Ctrl+V and Ctrl+Shift+V), and giving the clipboard back | A2 |
| F14 | What a minute of Talk costs with the tools in place, against today | D4 |
| F15 | The least an MCP server over stdio must answer to the installed Claude Code | The tools |
| F16 | Listing past works, those of the terminal too. The SDK has `listSessions()`, which is not in the command; the files are in `~/.claude/projects/` but their format is internal. Our own list for what Willow starts, and how little of those files is enough for the rest (folder, date, title), failing in silence if they change | W13 |
| F17 | Changing the model halfway reads the whole conversation again: what it costs in a long one, and when to say so | W14 |

## What the plan must decide
- The modules that `willow.py` becomes, and how the window stays alive when it is closed with work going on.
- **The table of tools**: name, what goes in and comes out, level, how it is undone, on what it rests. It is the heart of the safety: one row per tool, and a test per row.
- How a level 3 tool waits for the card, and for how long; what the model is told when the answer is no.
- The helper that reads the web: what it receives, what it returns, and that nothing it returns is taken as an order.
- The paths that Talk never reads, written one by one, and links that lead into them.
- The two looks of the window, drawn (the conversation, the steps, the cards, the open microphone), before any code; Kinobu's style, light and dark, at 1920×1080 with scale 1.25.
- `voice.json`: new keys; "power" keeps its meaning for an older version (`kinobu rollback`, AGENTS.md §4).
- The memory file and the undo list: where, their shape, how they are emptied, and what `kinobu remove` does with them.
- The new package in the block, the list (`installed.json`) and the removal; the texts in six languages; `agents.md` of the skill, README, AGENTS.md.
- The three profiles of Work: which model and effort each one is (start from `kinobu-dev`'s table), and what happens when Claude Code no longer offers that model.
- What stays of `kinobu-do`, for scripts and for who used it.
- How it is tested: the fake agent that sends recorded messages, the real one with a small model, the evals, the VM.
