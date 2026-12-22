# Willow, rebuilt inside (0.6.3)
Status: **built** (2026-12-22, in the branch `willow-inside`; the author tries it and merges it). It was approved in these terms (the author, 2026-12-22, by voice: rebuild it with the stronger model, optimise how it is made, look for other faults before the first official version; in a branch of its own and in two steps if that is better). `plan.md` and `tasks.md` are written by whoever builds it, from what the first part finds, and **do not wait for another yes**: they are away.

## Goal
Willow is the most complex program of Kinobu. It works, but its heart is one class where every new thing touches all the others, and that is where its faults have come from. It has to be simple enough inside that a change is made in one place, and lighter where a measure says that it can be.

## What there is (measured on 2026-12-22, `dev` at 0.6.1)
| | |
|---|---|
| Source | 34 files, some 8,500 lines, with the extension's three; 6,200 more of tests, and the trials in the VM |
| **`Conversation`** (`apps/willow_talk.py`) | **814 lines, 69 methods, 56 attributes**: the microphone, the voice, the turn, the cards, the timers, the lock, the settings, the notices |
| The next ones | `claude.Talk` 267 lines, `Capsule` 202, `Listener` 173 (its `run`, 73 lines, is the longest function), `Desk` 166 |
| How its moment is known | `moment()` works it out from nine of those attributes each time; a wrong mix of them can exist, and nothing says so |
| The last faults | Esc and the noise: `ear.talking` meant two things. The menu counted as open for ever: `held` is a number that two places have to keep right |

Not measured yet, and to be looked at: what it spends while the capsule is only there (its orb and its wave are drawn at every frame), its memory at rest, how long it takes to come.

## Acceptance criteria
**Nothing changes outside**
- AC1: For the person nothing changes: every criterion of [../willow/](../willow/spec.md) and [../capsule/](../capsule/spec.md) holds, with the same texts and the same look. What is found wrong on the way is corrected apart (AC7).
- AC2: No wall gets lower: the levels, the cards, the two marks, what is never read, the door, who may call the socket. `test_willow_borders.py` gets stricter, never looser. The prompt and the tools' texts do not change, or the evals are run again.
- AC3: `voice.json`, the memory's file and the rest of what is on the disk are read and written as today: an update brings it and `kinobu rollback` leaves it, with nothing converted.

**Inside**
- AC4: The moment that Willow is in is **one value, changed in one place**, with what goes with it; a mix that makes no sense cannot be written down. Every event in every moment has its test.
- AC5: Each class has one subject, which its docstring says in a line without an "and". As a guide: 250 lines, 20 methods, 15 attributes; what goes over has its reason written in plan.md.
- AC6: What takes time (a process, a socket, a thread) has one owner, one way to end, and a limit. Closed, nothing is left: no process, thread, file nor microphone, 5 minutes after, nor after 100 times opening and closing.

**Faults and speed**
- AC7: The whole of Willow is read, module by module, looking for faults. Each one found: first the test that shows it, then the correction, in a commit of its own; what is not corrected is written down with its why.
- AC8: Measured before and after, in the same place and with the same script (kept in `tests/`): from the key to the capsule, cold and warm; from the end of the sentence to the voice; memory at rest and talking; processor with the capsule only listening, and closed. **None gets worse by more than 5 %**, and what is slow or heavy without need gets better: which ones and how much, in plan.md after measuring.
- AC9: `bash tests/run` green, and a Willow that works, at each commit.

## Out of scope
- New functions, another look, other words. Finding and reading mail, the care of the computer.
- Another language: if a measure says that some part would gain with it, it is written down for the whole review, with its figures, and not done.
- Handy, Kokoro, Piper and Claude Code themselves, and how they are asked, unless a fault is there.
- The rest of Kinobu: that is the whole review, which comes after.

## Decisions
- D1: **Two steps.** First 0.6.2 in `dev`, as [../capsule/tasks.md](../capsule/tasks.md) says; it is finished whole before this is begun. Then this, in the branch `willow-inside`, from that `dev`. So the author has the corrections at once, and tries the rebuilt one when they want, with a way back.
- D2: **Rebuilt part by part, with its tests as the net, and not from a blank page.** Every part is looked at, and what does not hold is written again whole; what is well made stays. Six thousand lines of tests and the trials in the VM know things that no page tells, and a blank page would lose them.
- D3: Python, GTK and the libraries of today; no new dependency.
- D4: A test changes only if what it looks at has moved, never so that it passes; each one changed is told in its commit.
- D5: The branch is merged by the author, never by an agent.

## The order
1. **Look**: AC8's script and its figures of before; the whole reading (AC7), with its list of faults. Nothing is moved yet.
2. **Think**: `plan.md` (the new shape, what each class has and does not, what is moved and what is written again, the figures to reach, the risks) and `tasks.md`, small tasks with their checks. "Ready to build?" of the skill `kinobu-dev`, on them.
3. **Correct** the faults found, each one apart. Those of 0.6.2 itself go to `dev` first.
4. **Rebuild**, task by task.
5. **Close**: the figures of after; the evals whole; the VM (each moment, the keyboard, the calendar with its pretend account, a lock, a suspend, 0.6.2 → 0.6.3 → rollback → 0.6.3); the review against each criterion; the documents.

## Open questions
None. What comes up is settled as `CONTEXT.md`, "Working alone", says.
