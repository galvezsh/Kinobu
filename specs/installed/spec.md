# The list of what Kinobu installed
Status: **built** and tried in the test VM (2026-12-12). How it is built: [plan.md](plan.md), [tasks.md](tasks.md). It comes after
[../cleanup/](../cleanup/spec.md); [../remove/](../remove/spec.md) and [../rollback/](../rollback/spec.md) are built on it.

## Goal
Kinobu writes down everything it adds or changes, so that it can be shown, undone (`kinobu remove`) and told apart from what was on the computer before.
Today nothing tells a package Kinobu installed from one that was already there.

## User stories
- As someone who has used Kinobu for months, I want to see what it put on my computer, in plain words, without changing anything.
- As an agent helping that person, I want a file that says who installed something and what a setting was before.
- As `kinobu remove` and `kinobu rollback`, I need to know exactly what to undo and to what value.

## Acceptance criteria
### What is written down
- AC1: When a step adds something that was not there (a package, a snap, a tool, a file, a folder, a link, an extension, a vendor's source), it is written down with its
  kind, its name, the Kinobu version, the date and the program it belongs to. Something that **was there before** is never written down as Kinobu's.
- AC2: When a step changes a value (a GNOME setting, a key of a JSON file, a service, the default browser, npm's prefix), what it was before the **first** change by
  Kinobu and what Kinobu left are written down. Later changes by Kinobu only update the second.
- AC3: In lists that Kinobu shares with the user (extensions turned on and off, custom shortcuts, folders of the app grid, hooks of Claude Code), what is written down is which
  items Kinobu added and which it took out, never the whole list.
- AC4: When Kinobu takes a package out of Ubuntu, that package and the ones that went with it are written down.
- AC5: Nothing can be left out by mistake: the places that write to the computer (`system/`) are the ones that write it down, not each block. A test runs a whole install on the simulated Ubuntu
  and finds no file, package, snap, setting, unit or group that changed and is neither in the list nor inside one of Kinobu's own folders.
- AC6: The list is saved right after each step. If the run is cut (power, Ctrl+C, a failure), what was done is in the list; a package, snap or tool is written down before its
  installation starts, and taken off if it did not get installed. The list is on the disk before it takes its name: a power cut leaves the one of before or the new one, never an empty one.

### Keeping it true
- AC7: When something in the list is no longer there (removed by hand), it leaves the list at the start of the next run.
- AC8: If the list is missing or cannot be read (a computer that comes from 0.4.0, a deleted file, a first install that was cut and left it unreadable), the next run rebuilds it from what is on the computer. What is Kinobu's by its name is sure;
  a program that may have been there before is marked as **not sure**. A list that cannot be read is kept next to the new one, as `installed.json.broken`.
- AC9: There is one list for the computer (root's, readable by everyone) and one for each user (only theirs). `kinobu user` writes only the user's.

### Showing it
- AC10: `kinobu list` shows it in groups, in plain words, without a password, internet or the GNOME session, and changes nothing. `kinobu list all` also shows each file and each setting,
  with what it was and what it is.
- AC11: On a computer without Kinobu, `kinobu list` says that there is nothing and ends with code 0.
- AC12: While the list does not exist yet (AC8, before the next run), `kinobu list` shows the one it would build, and says that it was made from what is on the computer now.

## Out of scope
- What the person installs or changes by themselves, also with Seasons, Ripple or an agent. (The look goes back as a whole: ../remove/.)
- Ubuntu's own updates, dependencies that APT brings by itself (APT already tells them apart: they are automatic), the packages that `autoremove` takes.
- A window for it. The welcome tour and the apps do not mention it.

## Decisions
- D1: Written by the `system/` layer, because a rule that each block must remember gets forgotten once; not by each block, as ideas.md proposed.
- D2: A list that is missing is rebuilt from the computer itself, and **not from the logs** (ideas.md said the logs). Only the computers that come from 0.4.0 need it; the logs are in plain text for
  people, they rotate, and what they would add is only the date and to be sure about programs, which `kinobu remove` keeps unless the person ticks them.
- D3: JSON, because Kinobu, an agent and a person can read it; not SQLite.
- D4: A new command, `kinobu list`, and not a part of `kinobu plan`: plan says what would change, list what is there.
- D5: What was there before and Kinobu writes over (a file with the same path) is marked `there` and stays when Kinobu leaves: its old content is not kept.

## Open questions
None.
