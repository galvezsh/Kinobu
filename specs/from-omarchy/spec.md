# What Omarchy does well, brought to Kinobu
Status: **agreed with the author** (2026-12-18), part 1 begun: the terminal and Sprout's page are in 0.6.0, the rest of it goes in 0.6.1 (it was to be 0.5.4, which never was a version of its own); part 2, later. How: [plan.md](plan.md); the steps: [tasks.md](tasks.md).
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
- AC1: With **Super+Shift+T** the person marks an area of any screen, and the text in it is copied as it reads, line by line. A notice says so, with its first words.
- AC2: If there is a QR code in the area, what it says is copied in place of the text. The notice says "QR code copied" and never shows it (it may be a key) nor opens it.
- AC3: Nothing is found → a notice says so and what was copied before stays. Esc → nothing happens, without a notice.
- AC4: Nothing leaves the computer, it works without internet, and the picture is deleted, also when it fails.
- AC5: It reads the six languages that Kinobu speaks, with their accents. An area of half a screen takes 2 seconds at most.

### Part 1: a better terminal
- AC6: **Ctrl+R** searches what was typed before, as it is written; **Ctrl+T** puts a file's path in the line; `z some` goes to the folder visited whose name has "some".
- AC7: `bat FILE` shows a file with its colours, `lt` a folder as a tree, `btop` what the computer is doing, `tldr COMMAND` some examples of a command. Their colours are the terminal's, so they follow the theme.
- AC8: `cd`, `ls`, `cat` and the rest of what already existed do what they did. The terminal is still bash.
- AC9: The prompt of a new terminal comes at most 50 ms later than before.
- AC10: `kinobu update` brings them to a computer that already had Kinobu. If one is missing, the terminal opens the same and without an error. `kinobu remove` leaves the computer as it was.
- AC11: Trail shows Ctrl+R and Ctrl+T among the terminal's.

### Part 1: the phone
- AC12: **Packet** is in the software menu: files to and from an Android phone with its own Quick Share, with nothing to install on it. Both on the same Wi-Fi, and the computer with Bluetooth on: the menu or Sprout says it.
- AC13: `kinobu list` shows it, `kinobu update` brings its new versions and `kinobu remove` takes it out, with what came only for it.

### Part 1: what was already there
- AC14: Sprout has a page with what the desktop already does and is hard to find: recording the screen, a Wi-Fi's QR code, a sound for each app, and caring for the battery only on a computer that can.

### Part 2 (after 0.6): everything from Super
- AC15: Press Super and write: Kinobu's actions ("silence", "dark", "night light"), each theme by its name, its apps and the text from the screen come among GNOME's results, in the desktop's language, with or without accents. Enter does it.
- AC16: Five results at most, none with fewer than two letters, and none when nothing fits. What cannot be undone is not among them; `kinobu update` opens a terminal, which asks.
- AC17: It is turned off in Settings > Search, as any other. With it broken or slow, GNOME's search is as always.

### Part 2: copies
- AC18: **Déjà Dup** (Ubuntu's own, for the person's documents) is in the software menu, and Sprout says why it matters. Kinobu never sets up a copy by itself.

## Out of scope
- Web pages as apps: the browser already does it, with its shortcuts and its bookmarks (the author, 2026-12-18).
- What is left of the Claude plan shown by the system: it is Willow's alone (D32 of [willow/spec.md](../willow/spec.md)).
- Windows as tiles, add-ons from anyone, agents that do not ask, a kernel or a file manager of our own.

## Decisions
- D1: **bash stays**. Omarchy uses bash too (`default/bash`, read in its repository): what people like comes from `fzf`, `zoxide` and the others. fish has a language of its own and does not read `~/.bashrc`: Kinobu's block, Oh My Bash and what the agents write for the terminal would need a second version.
  If it is ever offered, only as the command of a profile of the terminal, never with `chsh`: to undo it is then one setting.
- D2: Nothing that exists is replaced by an alias: scripts, guides and agents expect the `ls` and `cd` of always.
- D3: What fish does and these do not (the grey suggestion while typing, the colours in the line) is `ble.sh` in bash. Ubuntu has it, but as a version in development: it is tried in T3 and goes in only if it passes.
- D4 (the author, 2026-12-18): **Packet** for Android: it is the most used of the free ones, a GNOME app, and the phone needs nothing. Google has no version for Linux; the others of plan.md are too young.
- D5: AirDrop by way of Quick Share is made by the phones (Pixel, some Galaxy), not by the protocol that the programs for Linux speak: no free one was found that does it. For the iPhone, LocalSend (its app on both sides) is a candidate: **not decided** (the author, 2026-12-18).
- D6: Copies of the system before an update (Timeshift) wait: to choose one when starting, the boot menu would have to be touched, which Kinobu never does. `kinobu rollback` is there for Kinobu's own.

## Open questions
- Which way of marking the area (plan.md, "Text from the screen"): the author chooses after seeing both, T1.
- The iPhone (D5): later.
