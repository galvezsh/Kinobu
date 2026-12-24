# `kinobu rollback` — back to the version before
Status: **built** and tried in the test VM (2026-12-12). How it is built: [plan.md](plan.md), [tasks.md](tasks.md). It needs the list of [../installed/](../installed/spec.md) and the undoing of
[../remove/](../remove/spec.md).

## Goal
When an update of Kinobu goes wrong, one command brings back the Kinobu from before, which is still on the computer.

## User stories
- As someone whose desktop went strange after `kinobu update`, I want the version that worked, now, also without internet.
- As that same person, I do not want the next `kinobu update` to bring the bad one again by surprise.

## Acceptance criteria
- AC1: `kinobu rollback` says from which version to which it goes, what comes back and what does not, and waits for Enter. With Q nothing has changed.
- AC2: After it, the active Kinobu is the older one: `kinobu version`, its apps, its commands, its GNOME extension, the agents' skills, the shortcuts and the login screen.
- AC3: What only the newer version added (files, settings, services, shortcuts) goes, put back as `kinobu remove` would. What the older one also had is written again as the older one wants it.
- AC4: The person's look, choices, programs and files stay as they are. Ubuntu's packages, the apps and the agents are not taken back to older versions, and the screen says so. A program that the newer version brought stays, and the end names it.
- AC5: It works without internet and with a full disk.
- AC6: If there is no earlier version on the computer, or it is older than 0.5.0 (they do not know how to come back), it says so and changes nothing (exit code 1).
- AC7: Later, `kinobu update` does not bring by itself the version the person went back from: if it is still the latest, it asks (Enter tries it again, Q stays); without a terminal it stays. A version newer than that one comes as always.
- AC8: The other users of the computer go back at their next login, as with any change of version.
- AC9: If it stops halfway, `kinobu rollback` again finishes it.
- AC10: When the newer version does not even start, the older one can do it: `sh /usr/local/share/kinobu/versions/<older>/kinobu rollback`.
- AC11: When an update fails and there is a version to go back to, the failure's text names `kinobu rollback`.
- AC12: After going back and then updating to a newer version, the version kept as "the one before" is the one that worked, never the one the person went back from.

## Out of scope
- More than one step back: the computer keeps two versions.
- Going back between two copies with the same number. Until 1.0, the versions in development replace each other under one number: the way back is to download the commit again.
- Files of the person's that a newer version converted to a new form: see D3.
- `kinobu plan rollback`.

## Decisions
- D1: The older version does the work, with its own code: it is the one that knows how it wants things. The newer one only hands over.
- D2: It runs as an update without Ubuntu, the apps and the agents, so there is one way of setting a computer up and not two.
- D3: New rule (AGENTS.md): **a version must be able to read what the next one writes**: in the configuration files and in the list, new keys are added, the known ones keep their meaning, the unknown ones are ignored and kept (in `look.toml` a new key is one line, never a table). A change that cannot
  be read back says so in its spec, and its version refuses to go back with a plain message.
- D4: The version left is remembered (`data/skipped`) until it is installed again on purpose or a newer one arrives.

- D5 (2026-12-24): The versions before 0.7.0 take out all that has a number above their own but the programs, so with one of them kept beside this one (`rollback.by_number`) the list gives its number, and not this version's, to what the person would lose: what a program added with this version lives on
  (its source and key, its door, its service, the browser chosen), and the whole part of a user who begins with this version. What this version put back after the person had taken it out keeps the number that it had. From 0.7.0 on, the older version looks itself at what it wants (`finish.newer`), and this goes when `ROLLBACK_FROM` is 0.7.0.
  What cannot be mended in them: back at 0.6.4 or before, Iris's icon and the terminal's font in VS Code come back with the next update or install, and somebody with face unlock has a warning in each update, after some minutes (it wants its own revision of the package, and APT does not go back): their face goes on working.

## Open questions
None.
