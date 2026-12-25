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
- AC6: If there is no earlier version on the computer, or it is older than 0.8.0 (since 0.8.1: what gave them back their part is out), it says so and changes nothing (exit code 1).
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

- D5 (2026-12-24): The older version looks itself at what it wants (`finish.newer`), and what the newer one wrote down has the number of the newer one. The versions before 0.7.0 went by that number alone, and the list was made to suit them: it went in 0.7.1, with
  `ROLLBACK_FROM` at 0.7.0 ([../cleanup-070/](../cleanup-070/spec.md)); since 0.8.1 it is 0.8.0. One thing that only the newer one wrote down goes though this one wants it: a group it put somebody in (`adm`). The next update puts them in again.

## Open questions
None.
