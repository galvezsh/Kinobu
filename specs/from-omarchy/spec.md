# What Omarchy does well, brought to Kinobu
Status: **approved** (2026-12-18, and part 1 as it is now on 2026-12-22); part 1 is built (the terminal and Sprout's page in 0.6.0, the rest in 0.6.1); part 2, later; the phone, **parked**. How: [plan.md](plan.md); the steps: [tasks.md](tasks.md).
What was read: Omarchy's manual and release notes up to 4.6.1, and a dozen opinions of people who moved to it or left it.

## Goal
What people like most of Omarchy and Kinobu does not have, done with pieces that stay still for years: Ubuntu's own packages and GNOME's documented doors.
The author's rule: useful and stable, nothing odd that an update breaks.

## User stories
- As someone who sees a text that cannot be selected (a picture, a video, a PDF), I want to mark it and have it copied.
- As someone who types in the terminal, I want to find again what I typed and go back to my folders in a few letters.
- As someone with a phone, I want to send a file to the computer and back without a cable or an account.
- As someone who does not remember where things are, I want to press Super and write what I want.

## Acceptance criteria
### Part 1 (0.6.1): text from the screen
- AC1: With **Super+Shift+T** the screen stays still and a little darker, and a line says what to do. The person marks an area with one gesture (mouse, pen or finger) and, when they let go, the text in it is copied as it reads, line by line. A notice says so, with its first words. It opens in less than 0.3 s.
- AC2: If there is a QR code in the area, what it says is copied in place of the text. The notice says "QR code copied" and never shows it (it may be a key) nor opens it.
- AC3: Nothing is found → a notice says so and what was copied before stays. Esc → nothing happens, without a notice. An area smaller than 8 × 8 → it goes on waiting for one. The screen is locked meanwhile → it closes.
- AC4: Nothing leaves the computer, it works without internet, and **the picture is never in a file**.
- AC5: It reads the six languages that Kinobu speaks, with their accents, whatever the desktop's is. On text of pages and programs, 1 letter in 100 wrong at most. An area of a quarter of a screen takes 2 seconds at most, and half a screen full of text, 3; from 0.4 s on, "Reading…" is seen.
- AC19: A piece is missing (its packages, or Kinobu's extension is off) → a notice says what to do. Another program can open the marking, as the key does, but it is never given the picture nor the text.

### Part 1: a better terminal
- AC6: **Ctrl+R** searches what was typed before, as it is written; **Ctrl+T** puts a file's path in the line; `z some` goes to the folder visited whose name has "some".
- AC7: `bat FILE` shows a file with its colours, `lt` a folder as a tree, `btop` what the computer is doing, `tldr COMMAND` some examples of a command. Their colours are the terminal's, so they follow the theme.
- AC8: `cd`, `ls`, `cat` and the rest of what already existed do what they did. The terminal is still bash. (Since 2026-12-24 it is so of what Oh My Bash changes too, `>` and `CDPATH` among it; only its `cp` and `mv`, that ask before writing over a file, and what makes `less`, `nano` and `mkdir` say more, stay.)
- AC9: The prompt of a new terminal comes at most 50 ms later than before.
- AC10: `kinobu update` brings them to a computer that already had Kinobu. If one is missing, the terminal opens the same and without an error. `kinobu remove` leaves the computer as it was.
- AC11: Trail shows Ctrl+R and Ctrl+T among the terminal's.

### Part 1: what was already there
- AC14: Sprout has a page with what the desktop already does and is hard to find: recording the screen, a Wi-Fi's QR code, a sound for each app, and caring for the battery only on a computer that can.

### Part 1: what the review of 0.6.0 left (the author, 2026-12-22)
- AC20: A step that fails says what could not be done ("Google Chrome could not be installed: …"), never the phrase of when it is well.
- AC21: Super+Enter and Super+Shift+Enter open their terminal also just after the last one was closed.
- AC22: Trail calls Super+M "Quick settings menu" (M for menu, [shortcuts/](../shortcuts/spec.md)). In Spanish, Trail, Sprout and Willow call the same key by the same name: "Mayús" and "Enter".

### Part 2 (after 0.6): everything from Super
- AC15: Press Super and write: Kinobu's actions ("silence", "dark", "night light"), each theme by its name, its apps and the text from the screen come among GNOME's results, in the desktop's language, with or without accents. Enter does it.
- AC16: Five results at most, none with fewer than two letters, and none when nothing fits. What cannot be undone is not among them; `kinobu update` opens a terminal, which asks.
- AC17: It is turned off in Settings > Search, as any other. With it broken or slow, GNOME's search is as always.

### Part 2: copies
- AC18: **Déjà Dup** (Ubuntu's own, for the person's documents) is in the software menu, and Sprout says why it matters. Kinobu never sets up a copy by itself.

### Parked: the phone (optional, neither decided nor discarded: D10)
- AC12: **Packet** is in the software menu, not ticked: files to and from an Android phone with its own Quick Share, with nothing to install on it. The menu says what it takes on the disk (1.8 GB), and at the end of its installation a line says that both must be on the same Wi-Fi and the computer with Bluetooth on.
- AC13: `kinobu list` shows it, `kinobu update` brings its new versions and `kinobu remove` takes it out, with what came only for it. Without it, there is no Flatpak on the computer. A Flatpak that the person had, its apps and its sources stay.

## Out of scope
- Web pages as apps: the browser already does it, with its shortcuts and its bookmarks (the author, 2026-12-18).
- What is left of the Claude plan shown by the system: it is Willow's alone (D32 of [willow/spec.md](../willow/spec.md)).
- Windows as tiles, add-ons from anyone, agents that do not ask, a kernel or a file manager of our own.

## Decisions
- D1: **bash stays**. Omarchy uses bash too (`default/bash`, read in its repository): what people like comes from `fzf`, `zoxide` and the others. fish has a language of its own and does not read `~/.bashrc`: Kinobu's block, Oh My Bash and what the agents write for the terminal would need a second version.
  If it is ever offered, only as the command of a profile of the terminal, never with `chsh`: to undo it is then one setting.
- D2: Nothing that exists is replaced by an alias: scripts, guides and agents expect the `ls` and `cd` of always.
- D3: What fish does and these do not (the grey suggestion while typing, the colours in the line) is `ble.sh` in bash. Ubuntu has it, but as a version in development. **Tried on 2026-12-22 and left out**: a new terminal goes from 0.14 s to 0.47 (AC9 allows 0.05 more).
- D4 (the author, 2026-12-18): **Packet** for Android: it is the most used of the free ones, a GNOME app, and the phone needs nothing. Google has no version for Linux; the others of plan.md are too young.
- D5: AirDrop by way of Quick Share is made by the phones (Pixel, some Galaxy), not by the protocol that the programs for Linux speak: no free one was found that does it. For the iPhone, LocalSend (its app on both sides) is a candidate: **not decided** (the author, 2026-12-18).
- D6: Copies of the system before an update (Timeshift) wait: to choose one when starting, the boot menu would have to be touched, which Kinobu never does. `kinobu rollback` is there for Kinobu's own.
- D7 (the author, 2026-12-22, after seeing pictures of both ways): the area is marked **inside GNOME, by Kinobu's extension**: one gesture, nothing on the disk, what was copied stays. Not GNOME's own selector by the portal: it needs a second step (Enter), and by itself it saves the picture in Pictures, puts it in the clipboard in place of what was there (Clipboard Indicator keeps it too) and gives a notice of its own: AC3 and AC4 cannot be met. Not a window of ours (not tried): GNOME asks for permission first, and in Wayland a window that closes takes what it copied with it. **Its price**: it uses what GNOME's own selector uses inside, which is not a documented door. A GNOME that Kinobu's extension does not name turns it off whole, so nothing breaks: the key gives a notice until it is tried on that GNOME.
- D8: One model for every language in Latin letters (`tesseract-ocr-script-latn`, 87 MB on the disk) and not the six languages' own (13 MB): it reads French on a Spanish desktop without missing an accent (with Spanish and English alone, 1 letter in 10 is wrong), as quickly as two languages, and Catalan, Galician or Polish too. The six together take more than twice as long.
- D9: The QR code is read by `python3-zbar` and not by the command `zbarimg`, which brings ImageMagick (25 MB) only to open the file.
- D10 (the author, 2026-12-22): **Packet waits, and is not discarded**. It comes only as a Flatpak: a third manager of programs, after APT and the snaps, that Kinobu would have to install, update, list and take out, with a key to renew, and 1.8 GB on the disk for an app of 10 MB. Its design, tried in the VM, stays written. It is looked at again if it comes as a snap or a `.deb`, if one of the others of plan.md grows up, or if Kinobu needs Flatpak for something else.

## Open questions
- The phone: Packet (D10), and the iPhone (D5). None of it stops 0.6.1.
