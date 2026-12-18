# Willow 0.6 — what happens in each moment
Case by case, for [spec.md](spec.md) and [plan.md](plan.md). "The key" is Super+Shift+Space. Written after the spec was read by someone who did not know it (2026-12-13); D26 to D29 are the author's answers.
**Not in 0.6** (D30): the large window, and all that is said here of the cards of Claude Code and of dictating to it. It stays written for the day that they are built.

## The key, Esc, a new sentence, closing
| Moment | The key | Esc | What is said | Closing |
|---|---|---|---|---|
| Closed | Opens the capsule, listening | Is of the app in front | | |
| Listening | Sends what was said so far; with nothing said, nothing | Drops what was said; with nothing said, closes the capsule | Sent after 0.9 s of silence, cut at 2 minutes | Closes; what was half said is dropped |
| Waiting for the key: after an Esc, or with `continuous` off | Listens | Closes the capsule | Not heard | Closes |
| Writing down, or thinking | Stops the turn (`interrupt`) and listens | Stops the turn; the capsule stays | Not heard (deaf) | D29 |
| A tool that looks (files, the web, the computer) | Stops it, and listens | Stops it; the capsule stays | Not heard | D29 |
| A tool that changes something | It is not stopped halfway: it says what it is doing | The same | Not heard | D29 |
| Speaking | Quiet, and listens | Quiet; the capsule stays | Not heard | Quiet, and closes |
| Its own card (level 3 or 4) | Listens for the answer | No; the capsule stays | A whole yes or no answers it; anything with words is a no and then a new order; noise with no words is nothing | No |
| A card of Claude Code with a question or a permission | Listens for the answer | The card goes and the terminal decides | Heard only after the key (D26) | The same as Esc |
| A card of Claude Code that has finished | Dictates to that project (D28) | The card goes | Heard only after the key (D26) | The card goes |
| Dictating to Claude Code | The first ends it and shows the last text; the second sends it (D27) | Drops it | No silence ends it. After 3 minutes with no voice it stops, kept and not sent | Drops it |
| Muted (Super+Alt+K) | Opens or goes quiet as above, but says that it is muted instead of listening | As above | Not heard | As above |

- **Esc without the keyboard**: the window in front keeps it (AC1), so the extension takes Esc for Willow only while it listens, dictates or has a card **that the person brought about** (its own, or one of Claude Code after the key or a click on it), and gives it back at once. **A card that comes by itself takes nothing from the keyboard**: who is typing goes on, Esc included. Any other moment, Esc is of the app in front unless the capsule was clicked. Without the extension: only after a click. With Willow's settings open, or a menu of GNOME or its overview, Esc is theirs. Kept down while it closes Willow, its repetitions reach nobody: it is given back when it is let go. Enter answers a card only after a click on the capsule or Tab.
- **The keyboard is never the capsule's by chance** (T5b): when a window closes or the workspace changes, GNOME gives the keyboard to one that is left, and the capsule is always there. It passes it on to the window that had it before, unless it was clicked or there is nothing else in that workspace. Opened from GNOME's overview, which does not draw it, the overview closes.
- **What the table did not say** (T5a): after an Esc that stops or quiets it, the microphone waits for the key. The key while something that was closed still works shows it, as it is, and stops nothing; pressed again, it is the row of that moment. Esc while it speaks quiets the rest of that answer too, which goes on being written.
  Closed while it speaks, its end gives no notice (it was being heard), unless it does something or looks something up after that ("let me look" is not the answer). "Goodbye" closes 0.8 s after its last word; the key before that keeps it open.
- **Typed instead of said**: with the keyboard on the capsule, the first letter brings a place to write where the two lines are, and it does not listen meanwhile; Enter sends, Esc takes it away. Only while nothing is under way.
- **The large window** has the same table, with two changes: the microphone opens only with the key, cards too; and Esc never closes it. The key with the large window open but behind brings it to the front, listening.
- **Opening by itself after each answer** (`continuous`): also for Willow's own card, when its question has been spoken. Never for a card of Claude Code.
- While it listens, dictates, speaks or has a card of its own, the screen does not go off by itself (talking moves no mouse). A card of Claude Code that nobody looks at does not stop it: the computer must lock.
- The capsule closes after 60 s with nobody speaking; never with a card up, a tool at work or a dictation.

- **With a card up** (T5c): the key while the question is being said does not cut it: it listens when it ends. With `continuous` off, or after an Esc that quieted it, the card waits for the key or a click. With the sound off or no voice, the question is only written, and it listens at once.
  The capsule clicked, or Tab, leaves the keyboard on the yes, and it is seen; a click or a key in its first 0.8 s answers nothing, as in Gate. A letter typed then takes the keyboard off the yes: "no" and Enter must not be a yes. While something said to it is being written down, a click or Esc goes first.
- **Whether they began after the question**: if somebody was already speaking when the microphone opens, nothing is heard until 0.9 s of silence; sound of 0.15 s or less is the end of Willow's own voice.

- **While it is being said** (T6): what is written so far takes the place of the last sentence and its answer; Esc, the mute, typing or the lock bring those back. Over a card the question stays. Of a long one, its beginning and its end are seen.

## Closing (D29)
- The window goes. The turn under way ends by itself: what it does is told in a notice (K3), and if it has to ask, in Gate. A card that was up is a no.
- **Locked or asleep it is the same** (T7): what was under way ends and is told, with its sound and its notice, unless they are back before it ends. What was already being heard is not told.
  The microphone is closed then, not only deaf: GNOME shows its icon on the lock screen while it is open.
- With nothing under way, or when that ends, the process stays 5 minutes without window, sound or microphone. Opened again in that time, **the same talk goes on, with its undos**. After that, or after "goodbye" or "New talk", the next one starts empty.
- With `keep_talks` off it is the same: nothing is written on the disk.

## Cards: one queue for all
1. One card at a time. Willow's own go first; then those of Claude Code, in the order they came.
2. A new card never takes the place of the one that is up, nor comes while the person is speaking or dictating, nor while Willow speaks: the sentence that sounds ends, the rest is dropped (4), and it comes.
3. A spoken answer is only for the card in sight, and only if the person began to speak after its question was spoken whole.
4. The question is spoken by the code, from the action ("Move 48 files to Photos?"), never by the model; what the model still had to say is dropped.
5. Two calls of level 3 at once are asked one after the other. A no to the first leaves the second to be asked; a new order is a no to both.
   A question that is in Gate comes to the capsule if this is opened, with its 120 s again; closed with one in sight, it is a no.
6. A card of Claude Code that goes without having been looked after (its time ended, locked, Do Not Disturb) **leaves its notice in GNOME's list**, without a sound, as today: who was away finds it.

| Card | How long |
|---|---|
| Willow's own, on its card or in Gate | 120 s from when it is in sight; then, no |
| A question or a permission of Claude Code | Until it is answered, there or here, or 590 s after its hook started |
| "It has finished" | 60 s in sight, then it goes; "how are my agents doing?" brings it back |
| The offer of Claude Code's voice (D23) | Until it is closed; after everything else in the queue |

**In sight** is: the capsule is on the screen, or the large window is the active one.

**What was done** (T5c): the last thing of this turn that has an undo has its card, with its button, until the next order. Undone, it says so in the same place; if it changed since, it says that nothing was touched, and it is still in the list. The model is told with the next order.
A thing with no undo has no card, and leaves the one there is.
What was said just before its button is pressed is not lost: it waits until that has been put back, and then it goes.

## When Willow speaks and when it does not
- For Claude Code's cards: the sound (K2) first, then the voice. With a card up there is no notice of GNOME besides (Cards, 6). **Silent, only the card**, with Do Not Disturb on, or while another app is recording from the microphone (a call; the level meters of Settings do not count).
- **Locked, the screen off, or going to sleep**: it stops listening and speaking at once; its own card is a no; a dictation is kept, not sent; the cards of Claude Code wait without a sound (their hook goes on counting). Nothing is said aloud while it is locked. Back: the cards left are shown, and only said from then on. A question that comes meanwhile is a no at once, in Gate too, and the microphone waits for the key when they are back. After a suspend, the first order looks whether `claude` is alive, and if not starts it again with the last words.

## An answer by voice to Claude Code's question
1. It names one option by its number or order ("la segunda", "la dos": `ordinals` of each language), or has the whole text of one option and of no other: that one is answered.
2. Several can be chosen: those named are marked on the card; the key, or the button, sends them.
3. Anything else is the person's own words: shown as such, and sent with the key or the button. Never sent by itself.
4. A permission: the no by voice (the list of AC11), with a click or a key; the yes with a click or a key. A yes by voice says so.
5. A plan: it is said that there is one and its first line; the card shows it whole and has one button, "Answer in the terminal".

## Names and hours that are not said
The model works out the date, with these rules in the text of the tool; the code refuses one that is past and gives back the day of the week and the date to be said.

| Case | What it does |
|---|---|
| "In twenty minutes" | Always this computer's calendar, also over midnight |
| "At six", already past | The next six o'clock, and the answer says the day |
| "At six", both to come | The first of the two that falls between 7:00 and 23:00, and the answer says it |
| An appointment without its length | 60 minutes; its notice, at its time. All day: at 9:00 of that day |
| A repeated one, not said whether only that time | The card has "Only this one", "All" and "No" |
| The account does not take it (signed out, no network) | Read back after writing: if it is not there, it says so and offers this computer's calendar |
| Photographs by month | The date of the picture, if not the file's; folders `2026-10`; what is in subfolders stays |
| By kind | Folders Pictures, Videos, Music, Documents, Archives and Others, in the person's language |
| Compress | A zip beside the originals, which stay; its undo throws the zip away |
| A disk without a trash | `Refused`: it is said, nothing is thrown away |

## Why it is silent: what it says (AC6)
No network · no Claude Code · not signed in · the plan is spent (and when it starts again) · the tools did not start · Claude does not answer, or fails (servers, a model that is gone, a key without credit) · the microphone or Handy is missing · there is no voice (it writes, and says it once) ·
it did not understand (nothing written down: "I did not hear you", once, and it listens again). 20 s with no event of Claude Code, with no card up and no tool at work, count as "does not answer".
Without a network, or with one that does not answer, its voice starts all the same, with what is on the computer: that there is no internet is also said aloud.
An answer that ends without a word: "Done." if something was done in that turn, and if not, that there was no answer.
With no microphone or no Handy, it says so when it would begin to listen (opened, the key, unplugged while it listens) and waits for the key; what is typed still counts, and a card waits for a click. "I did not hear you" is not said again until it has understood something. Without its voice, the line under the state says it, once.
The microphone that goes away by itself (PipeWire started again) is opened again, and what was being said is thrown away, never sent in part; a sentence that was already whole goes on. That there is none is said after 2 s without it, or at once when it opens.
