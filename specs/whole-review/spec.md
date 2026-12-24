# The whole review — what it has to give
Status: **done, waits for the author to try it and to merge it** (approved 2026-12-23, ended 2026-12-24). The state of the work and its order: [tasks.md](tasks.md).

## Why
Kinobu must not fail. The author, 2026-12-22 and 23: a clean analysis of the whole project, from beginning to end and in depth, however long it takes and with every
trial that it needs: faults and vulnerabilities found and corrected, the code lighter and quicker, and the skills up to date with the official guides.

## For whom
- As who installs it, nothing that I do with Kinobu breaks my computer, loses what is mine or opens it to others.
- As who uses it every day, it answers sooner and weighs less, and looks and works as yesterday.
- As the author, I know what was looked at, what was found, what was corrected and what was not, with its figures.

## Acceptance criteria
- AC1: **Every file of `src/`, `files/`, `tests/vm/` and `tools/` has been read whole**, and the list of what was read says when and what came of it. Nothing is given for good because a review before it did.
- AC2: **Each fault has its proof before its correction**: a test that fails, or a trial in the VM. It is corrected in a commit of its own, with the test in it. What is not corrected is written down with its reason and how serious it is.
- AC3: Security: for each thing that runs as root, comes from the internet, listens (D-Bus, a socket, a hook, an MCP server) or takes text from others (a web page, a file, a window's title, a notice), it is written what it trusts and why, and somebody has tried to break it.
- AC4: Whatever is cut halfway (the power, the network, the disk full, the session closed, the person's Ctrl+C) can be done again and ends well, in each block and in each app that writes.
- AC5: **Quicker or lighter only with a figure of before and of after**, measured the same way, in its table. What does not gain what can be noticed, or 10 %, is not touched.
- AC6: The code is smaller or clearer where it changes: what nothing uses goes; what is twice is once; no function that is a knot (radon D or worse) without its reason. No layer that nothing needs.
- AC7: The tests go through what can do harm: 80 % of the lines (71 % today), and every line of `system/`, `undo.py`, `ledger` and what checks a download.
- AC8: The tests pass whatever the language of the computer and whoever runs them, at any hour, and leave nothing behind.
- AC9: The skills, the subagent, the hooks and the settings follow the official guides as they are that day, read then; and an agent with them has been seen to do well what they teach.
- AC10: **For the person nothing changes** but what was wrong: the look, the keys, the words, what each app does, and the files that a version before can read (`kinobu rollback`).
- AC11: At the end, in the VM: an install from `clean`, each update that is allowed, `rollback`, a second user and `remove`, with `kinobu plan` empty after each one, and what `remove` leaves compared with `clean`.
- AC12: A report for the author, in Spanish and in plain words: what was corrected, by how serious it was; the figures; what is left for them to decide or to try by hand.

## Out of scope
- New functions, and any change of the look or of how the desktop behaves: written down as an idea.
- Writing something again in another language: measured and proposed, with what would be gained and its cost, one by one. The author decides. The installer stays in Python with its standard library only.
- The care of the computer, mail, and part 2 of what comes from Omarchy.
- What is the author's to try: their voice, their face, their accounts, two real screens, a real suspend.

## Decisions
- D1: In a branch of its own, `review`, from `dev`; the author merges it once they have tried it. `dev` goes on working meanwhile. Version 0.7.0 (it was 0.6.5 while it lasted, and so in the messages of its commits: the author named it on 2026-12-24, for how much has changed).
- D2: What can lose data or open the computer goes first, then what fails for everybody, then what is slow, then what is only ugly: if the time ends, what is missing is what matters least.
- D3: Each part is read twice, by two that do not know what the other found: whoever does the review, and a reader apart that only reads. What only one of them saw is proved like the rest.
- D4: A weakness is not told in the repository before it is corrected; its commit says what is right now, not how to use what was wrong.
- D5: A doubt of design is not decided: the way that is safest and easiest to go back from, or nothing, and it is written for the author.
- D6: No new dependency of Kinobu. The analysis tools run apart (`uvx`), and none of them is obeyed without looking: most of what they say is not a fault.
