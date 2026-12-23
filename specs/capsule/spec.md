# The capsule out of the way (0.6.2)
Status: **built** in 0.6.2 (approved by the author, 2026-12-22; it waits for their trial). It changes AC1, AC2, AC7 and the first table of [../willow/](../willow/spec.md), rewritten with the code.

## Goal
Using 0.6.1, the author found that the capsule covers its own settings, floats over an empty place when the dock is hidden, does not look movable, and does not always close with Esc; and, asked to update Ubuntu or to look at the computer, that it sends them elsewhere. It has to leave when it is told to and never be in the middle.

## What was found (the test VM, 2026-12-22)
| Fault | Why |
|---|---|
| Its settings are under it: 195 of 471 px covered, with an answer of some lines | They leave 250 px free, but GNOME centres the window: half of it is below |
| It stays high with the dock hidden | The dock's room is always counted |
| "It cannot be moved" | It can, by its lower bar; nothing shows it |
| **Esc never closes it with a noise in the room** (a television, music), though it says "Esc to close" | A noise counts as somebody speaking, and Esc drops what is being said, again and again |
| **Esc does nothing while it thinks, speaks, waits or is muted**, unless the capsule was clicked: the app in front gets it | So it was specified. Nobody can know it, and Alt+F4, the way out that they found, closes the app in front if the capsule was not clicked |
| Clicked, while it thinks or speaks, it takes two Esc | The first one only stops it |
| There is no button to close it | Only for who knows Esc |
| Asked to update Ubuntu, it opens Claude Code one time and says "type kinobu update" the next (the real model, that day) | Its prompt sends "installing" and "changing the system" to Claude Code, and nobody told it of Ubuntu's updater |
| "I have no access to any subagent" | It is true: the subagent is Claude Code's. But Willow looks at the computer live by itself (its eleven looks, tried on a real one), and did not say so |

## User stories
- As anyone, I press Esc once and Willow goes, whatever it is doing and wherever I clicked last; and I read there that it is so.
- As someone it has misheard, I press Delete and say it again.
- As someone who does not use keys, I close it with a button, and I see that it can be moved.
- As someone who looks at Willow's settings, I see them whole.
- As someone with an app that fills the screen, I have the capsule at the edge, not floating.

## Acceptance criteria
**Esc and closing**
- AC1: While the capsule is on the screen, Esc is Willow's, whatever window has the keyboard. As today, it is not with a menu of Willow or of GNOME open, nor in GNOME's overview: there Esc closes those.
- AC2: **One Esc closes it, always and in every moment.** What it was thinking, looking up or saying is left there, with no notice afterwards; what was half said or half typed is lost; a question that was up is a no. If it is changing something, that is finished and told in a notice.
- AC3: **Delete erases, and only erases**: with words of the person in sight, being said, they go and it goes on listening. It is Willow's only while there are such words; in any other moment it is of the app in front. Typed, Delete is that of any text; at the end of it, where it would do nothing, it empties it. There are some two seconds for it from when the words are seen (the author, 2026-12-23: there was almost no time).
  Only Delete, not Backspace: that one is of who types, in the capsule and in the window in front (the author, 2026-12-23).
- AC4: A button does the same, there only while there is something to erase, in the place of the one to stop.
- AC5: A noise in the room changes none of this: Esc closes.
- AC6: A button with a cross, the last one of the bar, closes it. What was under way ends by itself and is told in a notice, as with Alt+F4 today (D29 of Willow).
- AC7: **The person is always told**: the small line says in every moment that Esc closes, and that Delete erases when there is something to erase; typing too, under what is typed. The first line of a talk says that one can click there and type (the author, 2026-12-23: nobody knew). What it says is true in each of them.
- AC8: Held down, Esc closes the capsule and nothing more: the app in front gets none of its repetitions.

**Its place**
- AC9: With Ubuntu's dock hidden, the capsule is 12 px from the bottom edge. When the dock comes out it rises above it, and when the dock hides it goes down, at the dock's own pace; at once if GNOME's animations are off.
- AC10: The capsule never keeps the dock hidden, nor stops it from coming out at the edge.
- AC11: It does not move from under the pointer: if the dock hides with the pointer on the capsule, it goes down when the pointer leaves it.
- AC12: A dock that is always there, one at a side, or none: as today.
- AC13: A short line at the top of the capsule shows that it can be moved. It is dragged from there and from its bar, with the mouse or a finger.
- AC14: Moved, it stays where it was left, and comes there the next times too, until the session ends; also after a lock. It then ignores the dock. On another screen, the same place of that screen. Left within 40 px of its usual place, it is at home again and follows the dock.
- AC15: It is always whole inside the screen: moved to the top, a long answer grows downwards. If a screen goes and its place is not there any more, it is at home.
- AC16: Without Kinobu's extension it is an ordinary window, as today, with its cross.

**Its own windows**
- AC17: Its settings or "What you can ask me" opened, the capsule goes and the microphone is closed. When they are closed, it comes back to its place, listening, with the same talk, however long they were open.
- AC18: The key with one of them open closes it and brings the capsule. An example clicked closes them, and is said in the capsule.
- AC19: What was under way when they open ends by itself, as in AC6. A question that was up is a no.
- AC20: "What I remember about you" opens its file and closes the capsule.

**A mail begun**
- AC21: AC27, AC28 and AC29 of [../care/spec.md](../care/spec.md), as they are there: it is written in the person's mail app, and they press Send. Brought forward from that version.

**The computer**
- AC24: "Update Ubuntu", "run apt update" and the like: it says in one sentence how many wait and whether a restart does, and opens Ubuntu's own updater, where the person presses the button and types the password. Never Claude Code for this, nor "type kinobu update" as the only way. Asked to update Kinobu, the command, as today.
- AC25: What it says of the computer is looked at in that moment, and it knows it: asked whether it can see it live, it says yes. One look more, "hardware": the screens, what is plugged in by USB, the cameras, the Bluetooth, the disk's model and the printers, with no number that tells one computer from another.
- AC26: Asked for the subagent, or for the cause of a fault that its looks do not show, it says that it is Claude Code who has the inspector, and opens it with the person's own words and the name of the inspector.

**All of it**
- AC22: The keyboard is never the capsule's by chance: what T5b of Willow found is still so.
- AC23: An update from 0.6.1 brings it, `kinobu rollback` to 0.6.1 leaves a Willow that works, the texts are in the six languages, `bash tests/run` is green at each commit.

## Out of scope
- Buttons to minimise and maximise (D4). Changing the capsule's size.
- Willow updating Ubuntu by itself (D8), and running commands.
- Searching and reading mail: [../mail/](../mail/spec.md).
- Moving the capsule out of the way of the person's windows by itself.

## Decisions
The author, 2026-12-22:
- D1: **Each key, one thing: Esc closes, Delete erases.** Esc is Willow's all the time that it is seen, and it has no exceptions. The price, told to them: with the capsule up, an app that uses Esc (a terminal, a video) gets the second one.
- D2: What Esc and Delete do is always written in the capsule. Who wants it quiet but there has the button to stop and the key.

Proposed with the draft, and approved with the whole:
- D3: Esc leaves what it was doing; the cross lets it finish and tells. Esc means "leave it"; the cross, "I do not need to see you".
- D4: **No minimising nor maximising** (the author thought so too): the cross already does what minimising would, for the talk stays five minutes and the key brings it back as it was; and it grows by itself with what it says.
- D5: The settings take the capsule's place, instead of being drawn over it: two things of Willow one on top of the other is what was wrong. For the talk it is the same as being closed, so there is no new state.
- D6: The line at the top (A in the drawing), and not the dots at the left (B).
- D7: The place is kept until the session ends, not for good: nobody has to look for a capsule that was left in a corner weeks ago.
- D8: **Updating Ubuntu**: now, Ubuntu's own window, in one step. That Willow does it by itself, with the password asked by GNOME, goes with `kinobu-care`, the one tool that will run as administrator ([../care/](../care/spec.md)): its AC15 and its "Out of scope" change with this yes.
- D9: **Willow does not get the subagent.** `kinobu-inspector` can run any command, and it is only told, not made, to change nothing; Willow reads pages and files of others, and that it has no terminal is what makes a hidden order harmless. It looks live by itself (AC25), and the hard ones go to Claude Code, which has the subagent (AC26).

The drawings: `drafts/willow-ui/16-mover-la-capsula.png` and `16b-donde-esta.png` (local).

## Open questions
None.
