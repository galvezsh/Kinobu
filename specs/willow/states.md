# Willow 0.6 — what happens in each moment
Case by case, for [spec.md](spec.md) and [plan.md](plan.md). "The key" is Super+Shift+Space. Written after the spec was read by someone who did not know it (2026-12-13); D29 is the author's answer.

## The key, Esc, Delete, a new sentence, closing
Each key, one thing (the author, 2026-12-22): Esc closes, always, and Delete erases what was heard. "Closing" is the cross, or the window's own.

| Moment | The key | Esc | Delete | What is said | Closing |
|---|---|---|---|---|---|
| Closed | Opens the capsule, listening | Is of the app in front | The same | | |
| Listening | Sends what was said so far; with nothing said, nothing | Closes; what was half said is lost | Erases what was said, and goes on listening; with no words in sight, of the app in front | Sent after 2.9 s of silence, cut at 2 minutes | Closes; what was half said is dropped |
| Waiting for the key: with `continuous` off, or while it is typed | Listens | Closes | Of the app in front | Not heard | Closes |
| Writing down, or thinking | Stops the turn (`interrupt`) and listens | Stops the turn, and closes: nobody is told | Of the app in front | Not heard (deaf) | D29 |
| A tool that looks (files, the web, the computer) | Stops it, and listens | The same | Of the app in front | Not heard | D29 |
| A tool that changes something | It is not stopped halfway: it says what it is doing | Closes; that is finished, and told | Of the app in front | Not heard | D29 |
| Speaking | Quiet, and listens | Quiet, and closes; the rest of the answer is left | Of the app in front | Not heard | Quiet, and closes |
| Its own card (level 3 or 4) | Listens for the answer | No, and closes | Erases what was being said to it; the question stays | A whole yes or no answers it; anything with words is a no and then a new order; noise with no words is nothing | No |
| Muted (Super+Alt+K) | Opens or goes quiet as above, but says that it is muted instead of listening | Closes | Of the app in front | Not heard | As above |

- **Esc without the keyboard**: the window in front keeps it (AC1), so the extension takes Esc for Willow as long as it is on the screen, and Delete only while there are words in sight, being said. Without the extension: only after a click. With a menu of Willow or of GNOME open, or its overview, both are theirs. Kept down, their repetitions reach nobody: each one is given back when it is let go. Enter answers a card only after a click on the capsule or Tab.
- **The keyboard is never the capsule's by chance** (T5b): when a window closes or the workspace changes, GNOME gives the keyboard to one that is left, and the capsule is always there. It passes it on to the window that had it before, unless it was clicked or there is nothing else in that workspace. Opened from GNOME's overview, which does not draw it, the overview closes.
- **What the table did not say** (T5a): a noise in the room (a television) counts as somebody speaking, but it has no words: Esc closes, and Delete is of the app in front. The key while something that was closed still works shows it, as it is, and stops nothing; pressed again, it is the row of that moment.
  Closed while it speaks, its end gives no notice (it was being heard), unless it does something or looks something up after that ("let me look" is not the answer). "Goodbye" closes 0.8 s after its last word; the key before that keeps it open.
- **Typed instead of said**: with the keyboard on the capsule, the first letter brings a place to write where the two lines are, and it does not listen meanwhile; Enter sends, Esc closes; Delete is that of any text, and at the end of it, where it would do nothing, it takes all of it away. A line under it says so. Only while nothing is under way.
- **The button to stop** (AC42) is the key for who does not know it: it is there in the moments that the key stops (`states.STOPS`), so never while a tool changes something. In its place, while there are words to erase, the one that erases. The cross, the last one, closes.
- **Opening by itself after each answer** (`continuous`): also for a card, when its question has been spoken.
- While it listens, speaks or has a card, the screen does not go off by itself (talking moves no mouse).
- The capsule closes after 60 s with nobody speaking; never with a card up, a tool at work, or something typed and not sent yet. While there is something typed, the microphone that is heard again does not begin to listen.
- **Its settings and its examples** come in the capsule's place: opening them is closing it (the column "Closing"), and closing them, or the key, opens it again. The five minutes of the talk begin when they are closed.

- **With a card up** (T5c): the key while the question is being said does not cut it: it listens when it ends. With `continuous` off, the card waits for the key or a click. With the sound off or no voice, the question is only written, and it listens at once.
  The capsule clicked, or Tab, leaves the keyboard on the yes, and it is seen; a click or a key in its first 0.8 s answers nothing, as in Gate. A letter typed then takes the keyboard off the yes: "no" and Enter must not be a yes. While something said to it is being written down, a click goes first.
- **The end of a sentence** (the author, 2026-12-23): 2.9 s of silence, with what was heard in sight for some two of them: speaking again goes on with it, Delete or the button erases it, the key sends it at once. A sound of less than 0.1 s, a key of the keyboard, does not make it longer. A noise and what is said to a card end at 0.9 s.
- **Whether they began after the question**: if somebody was already speaking when the microphone opens, nothing is heard until 0.9 s of silence; sound of 0.15 s or less is the end of Willow's own voice.

- **While it is being said** (T6): what is written so far takes the place of the last sentence and its answer; Delete, the mute, typing or the lock bring those back. Over a card the question stays. Of a long one, its end is seen while it is being said, and its beginning afterwards; the rest is scrolled.

## Closing (D29)
- The window goes. The turn under way ends by itself: what it does is told in a notice (K3), and if it has to ask, in Gate. A card that was up is a no.
- **Locked or asleep it is the same** (T7): what was under way ends and is told, with its sound and its notice, unless they are back before it ends. What was already being heard is not told.
  The microphone is closed then, not only deaf: GNOME shows its icon on the lock screen while it is open.
- With nothing under way, or when that ends, the process stays 5 minutes without window, sound or microphone. Opened again in that time, **the same talk goes on, with its undos**. After that, or after "goodbye", the next one starts empty.

## Cards: one queue for all
1. One card at a time, in the order they came.
2. A new card never takes the place of the one that is up, nor comes while the person is speaking, nor while Willow speaks: the sentence that sounds ends, the rest is dropped (4), and it comes.
3. A spoken answer is only for the card in sight, and only if the person began to speak after its question was spoken whole.
4. The question is spoken by the code, from the action ("Move 48 files to Photos?"), never by the model; what the model still had to say is dropped.
5. Two calls of level 3 at once are asked one after the other. A no to the first leaves the second to be asked; a new order is a no to both.
   A question that is in Gate comes to the capsule if this is opened, with its 120 s again; closed with one in sight, it is a no.

A card waits 120 s from when it is in sight, in the capsule or in Gate; then, no.

**In sight** is: the capsule is on the screen.

**What was done** (T5c): the last thing of this turn that has an undo has its card, with its button, until the next order. Undone, it says so in the same place; if it changed since, it says that nothing was touched, and it is still in the list. The model is told with the next order.
A thing with no undo has no card, and leaves the one there is.
What was said just before its button is pressed is not lost: it waits until that has been put back, and then it goes.

## When Willow speaks and when it does not
- **Locked, the screen off, or going to sleep**: it stops listening and speaking at once; its card is a no. Nothing is said aloud while it is locked. A question that comes meanwhile is a no at once, in Gate too, and the microphone waits for the key when they are back. After a suspend, the first order looks whether `claude` is alive, and if not starts it again with the last words.

## Names and hours that are not said
The model works out the date, with these rules in the text of the tool; the code refuses one that is past and gives back the day of the week and the date to be said.

| Case | What it does |
|---|---|
| "In twenty minutes" | Always this computer's calendar, also over midnight |
| "At six", already past | The next six o'clock, and the answer says the day |
| "At six", both to come | The first of the two that falls between 7:00 and 23:00, and the answer says it |
| An appointment without its length | 60 minutes; its notice, at its time. All day: at 9:00 of that day; today after 9:00, a reminder asks for the hour, and an appointment says that it has no notice |
| The calendar does not take a change, or only half of it | What was there is put back, and it says so. If it cannot be put back, it says that it may be half done, and the undo stays |
| A repeated one, not said whether only that time | The card has "Only this one", "All" and "No" |
| The account does not take it (signed out, no network) | Read back after writing: if it is not there, it says so and offers this computer's calendar (`here`). Never written there by itself: they would look for it on the phone |
| A disk without a trash | `Refused`: it is said, nothing is thrown away |

## Why it is silent: what it says (AC6)
No network · no Claude Code · not signed in · the plan is spent (and when it starts again) · the tools did not start · Claude does not answer, or fails (servers, a model that is gone, a key without credit) · the microphone or Handy is missing · there is no voice (it writes, and says it once) ·
it did not understand (nothing written down: "I did not hear you", once, and it listens again). 20 s with no event of Claude Code, with no card up and no tool at work, count as "does not answer".
Without a network, or with one that does not answer, its voice starts all the same, with what is on the computer: that there is no internet is also said aloud.
An answer that ends without a word: "Done." if something was done in that turn, and if not, that there was no answer.
With no microphone or no Handy, it says so when it would begin to listen (opened, the key, unplugged while it listens) and waits for the key; what is typed still counts, and a card waits for a click. "I did not hear you" is not said again until it has understood something. Without its voice, the line under the state says it, once.
The microphone that goes away by itself (PipeWire started again) is opened again, and what was being said is thrown away, never sent in part; a sentence that was already whole goes on. That there is none is said after 2 s without it, or at once when it opens.
