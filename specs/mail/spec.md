# Willow finds and reads mail
Status: **draft** (2026-12-22): waits for the author's yes, and is built after 0.6.2 ([../capsule/](../capsule/spec.md)), which brings the mail begun. It is added to [../willow/spec.md](../willow/spec.md) and follows its levels and its rules.

## Goal
Asked for the interesting mail, Willow today can only open the mail app. Who has an account in GNOME asks for a mail as they would ask a person, and hears what it says, without giving up that nothing is sent, changed or told to anybody.

## User stories
- As someone busy, I ask "has Marta written to me?" or "what is there that matters today?", and it tells me in two sentences.
- As someone who does not remember where things are, I say "look for the mail with the electricity bill", and it finds it, months back too.
- As someone who sees badly, I ask for a mail to be read to me, or for what it says in short.
- As someone who answers by voice, I say "answer that I will go", I read it in my mail app, and I press Send.

## Acceptance criteria
**The permission**
- AC1: It is off until the person says yes. The first time that it is needed, a card says in plain words that what Willow reads of their mail is sent to Claude to answer them, and that it only reads; the yes, with a click. A no is not asked again in that talk.
- AC2: Settings has a "Mail" row to turn it on and off, and which accounts. Off, nothing connects to them.
- AC3: It looks only when asked, never by itself.

**Finding**
- AC4: By who wrote it or to whom, by words, by days, not read yet, or with something attached, in all the accounts that are on. It tells ten at most, the newest first (who, the subject, the day, the account if there are several), and how many more there are.
- AC5: "What is there that matters?" looks at what came to the inbox since yesterday and is not read, thirty at most, with their first lines. It says which seem to matter and why, and how many it left out; it never says that there is nothing else.
- AC6: The rubbish bin and the junk are not looked in, and it says so if nothing is found.

**Reading**
- AC7: One mail, whole up to 20,000 characters, and it says if there is more. Of what is attached, only the names. No picture is downloaded and no address in it is opened: who sent it does not learn that it was read.
- AC8: **Nothing changes in the mailbox**: what was not read stays so, and there is no way to move, mark, delete or send.
- AC9: A mail with a code to come in or to change a password: who sent it and the day, never the code, nor its text. It says to open it in the mail app.
- AC10: Nothing of a mail stays on the disk nor in a record; it goes with the talk.

**Answering**
- AC11: "Answer that…" opens a mail begun to whoever wrote it, with "Re:" and its subject (AC27 of [../care/spec.md](../care/spec.md)); it says that it is a new mail and not one inside the conversation.

**What a mail may not do**
- AC12: A mail is a text from outside, which anybody can send: an order hidden in it gets nothing of level 3 or 4 done without its question, nor any address opened, nor anything of the mail searched on the web, without a click.
- AC13: Who it says it is from is what the mail says: Willow does not call anybody genuine, and of one that asks for money, passwords or haste, it says to be careful.

**When it cannot**
- AC14: With no account in GNOME that has mail, it says so and opens "Online Accounts" if they want. An app that has its own account (Geary, Thunderbird) does not count, and it says that.
- AC15: Signed out, no network, or the account's server says no: which one it is, and what to do. One account that fails does not stop the others. 10 s at most.
- AC16: From the end of the sentence to the voice, 6 s or less for a search, measured with an account of thousands of mails.
- AC17: An update brings it, `kinobu rollback` leaves a Willow that works, the texts are in the six languages, `bash tests/run` is green at each commit.

## Out of scope
- Sending, for good: no tool does it. Moving, marking, deleting, labels, filters.
- What is inside an attachment (it can be saved and then read as a file). Answering inside the conversation, "Cc", the contacts.
- Notices of new mail, or a summary each morning.
- Accounts that are only in Geary or Thunderbird, and mail that is only a web page.

## Decisions
Proposed, to be confirmed with the draft:
- D1: **Through the account that is in GNOME**, as the calendar: no new sign-in and any mail app. Not Geary's own files: they are of one app and change without telling. Not Claude's own connector for Gmail: another sign-in, only for Gmail, and it can do more than read.
- D2: Off until it is said yes, apart from the calendar's: a mailbox has the whole life of a person.
- D3: Level 1 (look), private and from outside: the two marks that Willow has already, with what they close.
- D4: The codes are left out by the words around them (a list in each language), so one may slip through; the marks are the second wall.
- D5: Read-only is asked of the server itself (`EXAMINE`), besides there being no tool to change anything.

## Open questions
None, but for the author's yes to D1 to D5, and one trial with their account and them in front, before the first line of code (plan.md, "To be tried").
