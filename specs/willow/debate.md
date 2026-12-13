# Willow 0.6: does the Work window have a place of its own?

Status: **decided by the author on 2026-12-13**: Talk first, the Work window on hold and not cancelled ([work.md](work.md)), and Talk with its looks. [spec.md](spec.md) follows it.

## The question
Work is developing software by voice with Claude Code. What to build for it, given what exists and what it costs one person to maintain:
- **A.** A full window: works, conversation, steps, differences, model and effort, usage. Two to three times the rest of Willow.
- **B.** No window: Willow gives a voice to the sessions of Claude Code; code and differences are seen in the terminal, Claude Desktop or an editor.
- **C.** No Work: Willow only acts on the desktop.
- **D.** No new Willow.

## What exists (sources read on 2026-12-13)
| Product | On Linux | Does not do, as far as was found |
|---|---|---|
| Claude Desktop (code.claude.com/docs/en/desktop-linux) | Official, beta: parallel sessions, differences, terminal, editor, usage, effort, picking up sessions of the terminal | Computer use on Linux |
| Google Antigravity 2.29 (9to5google.com, 2026-11-06) | Voice both ways, with Gemini Live | GNOME's windows, the selected text |
| OpenAI's app (omgubuntu.co.uk, 2026-08) | Preview, with voice and Codex | Voice requests over desktop apps |

The calendar alone does not make the difference: Claude and ChatGPT can also write in Google Calendar, each with its own sign-in (claude.com/connectors/google-calendar; ChatGPT's own page of its
Google Calendar app). Anthropic's documentation of the connector still said read-only. What was not found elsewhere is the whole desktop together, with the accounts the person already has in GNOME.

## What Claude Code documents (code.claude.com/docs/en/hooks, 2026-12-13)
- Hooks run in terminal sessions and in Claude Desktop's. `PermissionRequest` gets the exact action and can answer it; a hook can answer `AskUserQuestion` too (`updatedInput`); `Stop` brings the last message. 600 seconds by default.
- Gate and `kinobu-notify` already use them: the permission in a small window, and a notice when a session ends or waits. No voice, and no answer to questions.
- `--permission-prompt-tool` is documented with an MCP tool; `stdio`, what the full window would stand on, is not.

## The verdict: B, cut down to a voice added to Gate; Talk first
- **In**: a short spoken summary when a session ends or waits; its questions read aloud and answered by voice; permissions announced by voice with the exact action on screen (a no can be spoken, a yes is a click or a key); in doubt or with no answer, the session asks as always.
- **Out**: the Work window, the `stdio` flag, sending messages into a session from outside, dictation of our own (Handy already dictates into the terminal).
- **Added by the author afterwards**: speaking to a session directly from Willow's card (V6 of the spec). The council had left it out, as no documented way was known; a background hook that wakes the session is one, to be tried (F1b).
- **Why**: the window would be the same as Claude Desktop's, kept by one person against its maker. What nobody else offers is the voice over the desktop.
- **The strongest case against**: everything in one place, voice first. Not worth that size while other apps show the differences and Gate shows the action.
- **What would change it**: to C, if the hooks get in the way of the session's own question or the voice is not used after two weeks; to a small window, if real use shows again and again something that cannot be done without it; to look at B again, if Claude Code gets a voice both ways on Linux.

## First, before any design
It is F1 of [plan.md](plan.md). A trial of a day: a hook answers one real question and one permission, in a terminal and in Claude Desktop. What the screen shows while the hook waits, and whether answering in either place works. Only the terminal works: B is for the terminal. Neither: Talk alone, and Gate as it is.
