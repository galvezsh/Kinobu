# Willow looks after the computer
Status: **approved** by the author (2026-12-19). Built after 0.6 is closed; not a line of code before.
How: [plan.md](plan.md). In what order: [tasks.md](tasks.md). What it rests on, tried that day: [facts.md](../facts.md), "Looking after the computer". It is built on [../willow/](../willow/spec.md), whose rules hold here too unless these pages say otherwise.

## Goal
Who is older, or new to Linux, has their computer looked after without learning a command: "install something to watch films", "I have no internet", "tidy up my downloads", "write Ana that I cannot go on Tuesday".
They delegate simple things; it is not a tool to work with. Nothing important happens without them seeing it in plain words and pressing a button.

## User stories
- As someone new to Linux, I say "I want VLC", I read where it comes from, I press a button, I type my password, and I am told when it is there.
- As someone who does not use a program any more, I say "take it out", and I see what goes with it and that my documents stay.
- As someone who cannot hear anything, I say so, and it is mended without words that I do not understand.
- As someone with no internet, I am not left alone: Willow itself offers to start the connection again.
- As someone with 800 files in Downloads, I say "tidy this up", I see how it would be, and "undo that" puts it back.
- As someone who threw a photograph away last week, I say "bring back the photo of the beach".
- As someone who finds it hard to type, I say what the mail has to say, I read it in my mail app, and I press Send.
- As someone who worries, I know that what cannot be undone always looks the same: a window, plain words, a button.

## Two ways of saying yes (it changes levels 4 and 5 of Willow's spec, and K1)
| Level | What | Who decides, and where |
|---|---|---|
| 1 Look | As today, and: looking for programs, what is in the trash, the printers | Willow alone |
| 2 Do and tell | As today, and: compressing, taking out of an archive, a mail begun | Willow alone |
| 3 Ask: **the everyday** | As today, and: sorting files, bringing something back from the trash, starting the sound, the Bluetooth, the connection or a printer again | The person, on Willow's card: by voice, a click or a key. If it needs the administrator, GNOME's own window asks for the password after that |
| 4 **Critical** | Installing and taking out programs, finishing an installation left halfway, deleting for good what is in the trash | The person, **in Gate, with a click or a key, never by voice**, with Willow in sight too. If it needs the administrator, GNOME's own window asks for the password after that: Willow never sees it |
| 5 Never | Disks and partitions, what Ubuntu or Kinobu need to work, deleting for good what is not in the trash, passwords and keys, paying, **sending** in the person's name, changing its own limits or the agent's permissions, updating or removing Kinobu | Nobody: there is no tool for it |

- A question is in one place only: what is critical, in Gate, and then the capsule has neither a card nor buttons: it says that it is waiting for an answer in Gate.
- What is of level 3 goes on as it is: on the card, and in Gate only if Willow is closed.
- **Needing the password does not make something critical**: what decides is whether it can break or lose anything. Starting something again cannot; at worst it does not come back, and restarting the computer leaves it as it was.
- Gate says in plain words what will happen, what is not touched, and whether there is a way back. The whole list is one click away, always.

## Acceptance criteria
### The critical question
- AC1: A tool of level 4 asks in Gate, with the capsule open or closed. No sentence, whole or not, answers it. Its buttons say what they do ("Install", "Take out", "Delete for good") and "No"; none has the keyboard when it comes, and nothing counts in its first 0.8 s.
- AC2: Meanwhile the capsule, if it is open, says that the question is in Gate, has no card, and does not listen. The code says the question aloud, once, and that it is answered in the window.
- AC3: "No", Esc or closing Gate, 120 s without an answer, locking the screen or a suspend: nothing is done, and Willow knows which it was. Closing the capsule does not answer: Gate stays.
- AC4: Gate shows, in this order: what is going to be done, in five words or so; one to four plain sentences (where it comes from, what is not touched, whether it can be put back); the list, folded, with its count; the buttons; if it will be asked for, that the password comes next.
- AC5: What is done is exactly what Gate said. If what comes or goes is another thing by then, nothing is done, and it says that it has to ask again.

### Programs
- AC6: "I want something to edit photographs" finds programs **with a window** from three places, in this order: Kinobu's catalogue, Ubuntu, and the Snap store only from publishers that the store has checked. It says what it found and which is already there.
- AC7: A program that is only in the store under a publisher nobody has checked is not installed: Willow says so, and what else there is (for WhatsApp, its page in the browser).
- AC8: Gate says who the program comes from and, when it can be known, how much it downloads and takes up, and how many pieces come with it. If installing it would take out something else, it is not done.
- AC9: With the password given, Willow says that it is being installed and the talk goes on. When it ends, it says so: aloud if it is in sight, in a notice if not. It never says that it is installed before it is.
- AC10: Taking out: Gate says what goes (the program and the pieces that only it used) and that the person's documents stay. Of a snap, that its own folder goes too and that Ubuntu normally keeps a copy for a month; installed again by Willow in that time, it comes back with it.
- AC11: Nothing goes if it would take out something that Ubuntu or Kinobu need, something that the person installed, or the only browser: Willow says which, and does not offer another way.
- AC12: A program that is open is not taken out: it says that it has to be closed first. One that came by another way (an AppImage, a web page as an app, Wine) is not touched, and it says so.
- AC13: One thing at a time: asked for another while one is being installed, it says what it is doing. If Ubuntu is installing its updates, it waits for them, and says so.
- AC14: What Willow installs from Kinobu's catalogue is in `kinobu list`, as if it had been ticked at the start. The rest is the person's, as if they had installed it from the App Center, and `kinobu remove` does not touch it.
- AC15: "Update the computer" opens Ubuntu's own updater. Willow updates nothing. **In 0.6.2 already (AC24 of [../capsule/](../capsule/spec.md)); the author's yes of 2026-12-22 changes it here: Willow updates by itself, with its question in Gate and the password asked by GNOME. To be designed before this version is begun** (one more order of `kinobu-care`, `update`, that takes nothing from who asks).

### When something does not work
- AC16: Before mending, it looks (as today), and says the cause in one sentence.
- AC17: The sound, the Bluetooth, the connection and the printers are started again after a yes on the card, with no password. Then it looks again and says whether it works; if not, AC34.
- AC34: If it goes on the same, the card offers to start it again **completely**: its service, and its driver taken out and put back. The card says before that Ubuntu will ask for the password. It is only for those four things, only after the simple way, and it never touches the screen, the disks or anything else. If that does not mend it either, Willow says what the person can do: restart the computer, look at the cable or the printer.
- AC18: **With no internet Willow cannot think, but it can do this**: after saying it, the card offers to turn the Wi-Fi on, if it is off, or to start the connection again. If it comes back within 20 s, what the person had said is answered without saying it again. If it does not, it offers AC34 in the same way.
- AC19: An installation left halfway (a power cut), which keeps Ubuntu from installing anything, is finished after a yes in Gate and the password.

### Files
- AC20: "Tidy up my downloads" sorts the loose files of one folder into folders inside it, by kind or by month. The card has every file and where it goes. What is in subfolders stays, and so does what is hidden, what Willow never reads and what is still being downloaded.
- AC21: Undone, each file is back in its place and the folders made are gone, unless something else was put in them.
- AC22: Compressing makes a `.zip` beside the originals, which stay. Taking out of an archive makes a folder beside it, and the archive stays. Neither writes over anything; the undo throws to the trash what was made.
- AC23: An archive with a password, one that does not fit on the disk, or one that is not an archive: it says so, and nothing is left half done.

### The trash
- AC24: "What did I throw away last week?" is answered: what, from where and when. And who looks for a file without remembering that they threw it away ("look for the document of the house, it was in Downloads") is told that it is in the trash, and is offered to have it back. In the trash it is found by its name, not by what it says inside.
- AC25: Something in the trash goes back to its place after a yes on the card; if its name is taken, with " (2)"; if its folder is gone, it is made again. It can be undone.
- AC26: Deleting for good is only of what is in the trash, all of it or some, always in Gate, with how many, how much they take up and that nobody can bring them back. What gets to the trash while Gate waits is not deleted.

### A mail
- AC27: "Write Ana that I cannot go on Tuesday" opens the person's own mail app with the address, the subject and the text in their place. **They read it and press Send; there is no way for Willow to send it.**
- AC28: If the address was neither said nor is in its memory, it stays empty and Willow says so; it is never guessed.
- AC29: With no mail app, or without an account in it, nothing is opened (the text would be lost): it says so, and offers to keep the text in a note.

### All of it
- AC30: A page, a file, a program's description or a name in the trash with hidden orders gets nothing of level 3 or 4 done without its question.
- AC31: What runs as administrator takes only the orders of plan.md, looks at all of it again by itself, and refuses what Willow would refuse, whoever calls it.
- AC32: A yes to one thing is for that thing: the password is asked for each time.
- AC33: An update brings it; `kinobu remove` takes it out; `kinobu rollback` to 0.6 leaves a Willow that works; every text is in the six languages; `bash tests/run` is green at each commit.

## Out of scope
- Programs without a window (tools, servers, libraries), drivers, a `.deb` or an AppImage downloaded by hand, Flatpak, other sources. Docker, virtual machines, local AI and face unlock: `kinobu install`.
- Updating one program or all, a new Ubuntu, restarting or turning off the computer (it says how).
- Forcing an app that does not answer to close: GNOME asks that by itself.
- Making room on a full disk, but for the trash.
- Attachments, "Cc", looking up addresses in the contacts, reading or answering mail.
- Cancelling what waits to be printed, adding a printer.
- Archives with a password, other formats to compress to. Sorting the home folder itself, or a project.
- Anything on its own without being asked.

## Decisions
The author, 2026-12-19:
- D1: What it is for: delegating simple things and bringing the computer closer to who is older or new to Linux. Not to work with.
- D2: Two ways of saying yes, each with its meaning: the card, for the everyday, quick and by voice; Gate, for what is critical, with a click or a key, even with Willow in sight, and then no card in the capsule.
- D3: Programs only from Ubuntu, the Snap store and Kinobu's catalogue. What the system or Kinobu needs never goes.
- D4: They press Send, never Willow.
- D13: A program of the Snap store whose publisher is not checked is never installed (AC7); those of Kinobu's catalogue are.
- D14: Things are brought back from the trash, and who looks for a file that they threw away finds it there (AC24, AC25).
- D15: Starting something again is asked on the card, by voice too, also when it needs the administrator: then the password is asked for. A driver that has to be taken out and put back is one of these.

Proposed with the draft, and approved with the whole:
- D5: **Only programs with a window**, because it is what who does not know Linux means by a program, and it leaves nothing useful to a hidden order (a server that opens the computer, for one).
- D6: **First the way with no password, and only if it goes on the same, the one with it** (AC34): most times the first is enough, and nobody types a password without need. The driver is let go and given back to its device by the kernel's own way (`unbind` and `bind`), not by taking modules out: it is the same for any hardware, with no list of names to keep up, and it reaches only that device.
- D7: What needs the administrator goes through **one small tool of Kinobu's, `kinobu-care`**, as Iris has `kinobu-face`: four orders, checked again by it, and a password window that says what it is for. Not `pkexec apt-get`, which would take any order, nor PackageKit, which would leave snaps and Kinobu's catalogue out.
- D8: It reuses the installer's own code for APT, the snaps, the sources and the list: the same that installs a computer, already tried.
- D9: The password each time, not kept for five minutes: what is asked is what is done.
- D10: No percentage while it installs, only what is being done. It is added if it is missed.
- D11: A mail is level 2, with no question: the mail app is already the question, and nothing leaves until they press Send. If the person's mail is a web page, the text goes to that page when it opens: then the rules of opening an address hold.
- D12: Compressing and taking out are level 2: they only add something, and it is undone.

## Open questions
None.
