# Grove: one window for Kinobu's settings
Status: **draft** (2026-12-25; the idea is the author's, and they have seen no drawing yet). For 0.8.0. How, as far as it is known: [plan.md](plan.md). The tasks are written once the drawings are agreed.

## Goal
What GNOME's Settings leave out is in one place, laid out as GNOME's Settings are: a column of sections and the page of each one at its right. Today it is in five (Seasons, Ripple, Echo, Iris and Willow's own window), each with a name that says nothing to somebody new. It brings one page more: what opens at the login.

## User stories
- As somebody new, I look for a setting of Kinobu in one place, by a name that says what it is.
- As somebody without a touchpad or an infrared camera, I am told so there, and I do not see options that do nothing.
- As somebody who wants an app open when they come in, I choose it from a list, and how many seconds it waits.

## Acceptance criteria
### The window
- AC1: The column has, in this order: Look, Touchpad, Notices, At login; and after a line, Willow and Face unlock.
- AC2: In a narrow window there is the column, and each page comes over it with a way back.
- AC3: Everything that Seasons, Ripple, Echo, Iris and Willow's settings do today is done in its page, with the same files behind: nobody's choices change in the update.
- AC4: The app grid has one icon in place of the four. Typing "Seasons", "Ripple", "Echo" or "Iris" in the overview still finds it.
- AC5: `kinobu-launch themes [page] | gestures | notices | face` and their keys open it on their section, also when it is already open. "Settings…" in Willow's capsule does it too.
- AC6: It opens as quickly as Seasons today: a page is made the first time that it is seen.

### What this computer does not have
- AC7: With no touchpad, Touchpad stays in the column, and its page says only "No touchpad was found". One that is plugged in with the window open makes its options appear.
- AC8: With no infrared camera, Face unlock does the same: "No infrared camera was found". With a camera and without face unlock installed, it says how to install it.
- AC9: Without Willow installed, its page says so, and how to install it.
- AC10: The installer puts the gestures as today, with a touchpad or without one, and without one it says in a line that there is none.
- AC11: The camera works only while its page is the one that is seen, in the window that is in use.

### At login
- AC12: The page has the entries of the person (`~/.config/autostart`), each with its icon, its name and a switch.
- AC13: "Add an app" shows those that are installed, with a search. "Add a command" asks for a name and the command.
- AC14: Each one can wait from 0 to 120 seconds after the login, and it does: tried in a session that begins.
- AC15: Taken out of the list, the app stays installed. One that was there before Grove goes to the trash.
- AC16: If two entries open the same program, the page says it and offers to take one out.
- AC17: What it writes works without Kinobu: after `kinobu remove`, or a rollback to a version without Grove, the apps open just the same.
- AC18: An app that writes its own entry again (Nextcloud) is shown as it is now, never as Grove remembers it.

### The rest
- AC19: Willow can do it: "open Spotify when I log in, ten seconds later", and undo it.

## Out of scope
- **Extensions** (the author, 2026-12-25): GNOME's own Extensions app stays in the app grid, and does it well also when GNOME has turned them all off.
- What GNOME's Settings already have. No copy of them, and no more of GNOME Tweaks than the login (its other options can come later, one by one, with a reason).
- The order in which they open, conditions, and what opens for every user.
- What is not a setting stays apart: Gate, Trail, Sprout, Willow's capsule, and Echo's window that repairs a drive.

## Decisions
- D1 (the author, 2026-12-25): one big app, and not one more small one.
- D2 (the author, 2026-12-25): a section without its hardware is not hidden: it says that nothing was found.
- D3 (proposed): the sections have plain names (Look, Touchpad…), and Seasons, Ripple, Echo and Iris stop being names on the screen. Willow keeps its own, because one talks to it.
- D4 (proposed): the system's own entries are not shown. There are 18 in a clean Ubuntu, with names as "AT-SPI D-Bus Bus": nobody needs them, and to turn one off breaks something. The drawing has them in a row that opens: it would go.

## Open questions
1. The name: "Grove", with "Kinobu's settings" under it, as in the drawings?
2. D3 and D4, once the drawings are seen.
