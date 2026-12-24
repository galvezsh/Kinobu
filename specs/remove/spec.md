# `kinobu remove` — back to the Ubuntu from before
Status: **built** and tried in the test VM (2026-12-12). How it is built: [plan.md](plan.md), [tasks.md](tasks.md). It needs the list of
[../installed/](../installed/spec.md).

## Goal
Whoever is not convinced by Kinobu gets their Ubuntu back with one command: it says what goes and what stays, asks, and does it. Being able to leave easily is also a reason to try it.

## User stories
- As someone who tried Kinobu, I want my desktop as it was, and to keep the programs I now use.
- As one of several people who share a computer, I want Kinobu off my user without taking it from the others.
- As a careful person, I want to see exactly what would go before I say yes.

## Acceptance criteria
### The question
- AC1: `kinobu remove` takes Kinobu off the whole computer: the shared part and the part of who runs it. `kinobu remove user` takes off only the part of who runs it, without a password.
- AC2: `kinobu plan remove` and `kinobu plan remove user` show what would go and what would stay with the answers that come by default, and change nothing.
- AC3: One list asks which programs go. The ones a person may be using are **not ticked**: they stay. The ones that only Kinobu uses (icon packs, extensions, its tools) are ticked. The ones that may be older than
  Kinobu are not ticked and say so. The person's own themes, wallpapers and sounds made or chosen in Seasons are not ticked either.
- AC4: Before anything changes, one screen says what goes and what stays, names the other users of the computer who have Kinobu, and waits for Enter. With Q, or without a terminal, nothing has changed.
### What goes
- AC5: GNOME's settings that Kinobu changed go back to the value from before Kinobu, one by one. A setting that the person changed afterwards **stays as they left it**. The look (theme, icons, cursor, fonts, wallpaper) goes back whole; a
  wallpaper of the person's own, from outside Kinobu's folders, stays.
- AC6: Kinobu's keys, folders of the app grid and extensions leave the lists they share with the person's; the person's stay, in their order.
- AC7: Kinobu's part leaves the shared files (`~/.bashrc`, `gtk.css`, Claude Code's `CLAUDE.md` and `settings.json`, VS Code's `settings.json`) and the rest of each file is untouched. If Java stays, `~/.bashrc` keeps the two lines that make it work.
- AC8: The login screen, the start-up screen, the sounds, the services and the groups go back to Ubuntu's.
- AC9: The ticked programs go with their vendor's source and key. The ones that stay keep theirs, so Ubuntu keeps updating them.
- AC10: No package goes if it would take out one that the person installed or one the desktop needs: it stays, and the end says which and why.
- AC11: At the end nothing of Kinobu's is left but, in `~/.local/state/kinobu`, the logs, a copy of the settings as they were just before and the old copies. On a computer where everything was ticked, the files,
  packages, snaps, settings, services and groups are the ones from before the install, except for what "Out of scope" names.
### When things are not perfect
- AC12: It works without internet and with a full disk.
- AC13: If it stops halfway, the same command goes on from there. Kinobu's own files are the last to go, so the command is still there.
- AC14: A file that the person changed after Kinobu wrote it stays, and the end says so.
- AC15: `kinobu remove` works with a computer whose list is missing (it is rebuilt: ../installed/ AC8), also run from the downloaded folder of this version.
- AC16: After `kinobu remove user`, Kinobu does not set that user up again at their next login, nor play its sounds. `kinobu user` brings it back.
- AC17: `kinobu install` after `kinobu remove` works as on a fresh computer, and a later `remove` goes back to the desktop from just before that second install.
- AC18: Someone whose computer lost Kinobu's shared part (another person ran `kinobu remove`) can still take out their own with `./kinobu remove user` from the downloaded folder.

## What it never touches
Documents and anything else in the home folder that Kinobu did not put there; disks, partitions and GRUB; the drivers; each program's own data (mail, browser, conversations with Claude, Docker's images, virtual machines), also when the
program goes, except for Ollama's models, which go with it.

## Out of scope
- Taking back Ubuntu's updates, and putting back `sssd`, `networkd-dispatcher` and `cloud-init` (tools for servers and companies that Kinobu takes out): the end gives the command that does it.
- Some 35 packages that the programs brought with them (`gcc`, `make`, libraries), with everything ticked: APT keeps what one of Ubuntu's own packages recommends or suggests, and telling it not to would also take 454 of Ubuntu's (seen in the test VM, 2026-12-12).
- A program that stays keeps what Kinobu set for it: Geary, for example, goes on watching for mail after closing it.
- The account picture: it is the person's now.
- A button for it in an app.

## Decisions
- D1: Programs stay unless they are ticked, because losing a program one uses is worse than one too many; the list makes the opposite a matter of a minute (`A` ticks all).
- D2: Back to "before Kinobu" value by value, not by loading the first copy of the settings: that would throw away everything the person set up since then.
- D3: The terminal's look (Oh My Bash, its font, the prompt) goes always, without asking: it is part of the look.
- D4: Snaps go without `--purge`, so snapd keeps a copy of their data for a month. APT's packages go with `purge`: it takes their files from `/etc` (Chrome's leaves its source behind otherwise) and nothing from the home folder.
- D5: For other users nothing is done from here: their home folders are theirs. They are named, with what to do.
- D6: The `user` form leaves a mark (`~/.config/kinobu/removed`) because the shared part sets up, at each login, whoever does not have the current version.

## Open questions
None.
