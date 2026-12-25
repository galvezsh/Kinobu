# Grove: one window for Kinobu's settings
Status: **agreed** by the author (2026-12-25: the idea, the drawings with their corrections, and the way of doing it). How: [plan.md](plan.md). In what order: [tasks.md](tasks.md).
It is built in `dev` **asleep**: nothing opens it and the installer does not know it, until Steam ([../gaming/](../gaming/spec.md), 0.7.2) is done. Then it takes the place of the four apps, as 0.8.0.

## Goal
What GNOME's Settings leave out is in one place, laid out as they are: a column of sections and the page of each one at its right. Today it is in four apps (Seasons, Ripple, Echo and Iris), with names that say nothing to somebody new. It brings one page more: the apps that open at the login.

## User stories
- As somebody new, I look for a setting of Kinobu in one place, by a name that says what it is.
- As somebody without a touchpad or an infrared camera, I am told so there, and I do not see options that do nothing.
- As somebody who wants an app open when they come in, I choose it from a list, and how many seconds it waits.

## Acceptance criteria
### The window
- AC1: The column has two groups. What one sees and uses: Look, Notices, Startup apps. The hardware: Touchpad, Face unlock.
- AC2: In a narrow window there is the column, and each page comes over it with a way back. With letters of twice their size everything can still be reached.
- AC3: Everything that Seasons, Ripple, Echo and Iris do today is done in its page, with the same files behind: nobody's choices change.
- AC4: The app grid has one icon in place of the four. Typing "Seasons", "Ripple", "Echo" or "Iris" in the overview still finds it.
- AC5: `kinobu-launch themes [page] | gestures | notices | face` and their keys open it on their section, also when it is already open.
- AC6: A page is made the first time that it is seen: opening on Touchpad does not wait for the themes to be drawn.
- AC7: Closed while a theme is being put on, that ends (as Seasons does today); and what was being moved in Touchpad is kept.

### What this computer does not have
- AC8: With no touchpad, Touchpad stays in the column, and its page says only that none was found. One that is plugged in with the window open makes its options appear, without closing anything.
- AC9: With no infrared camera, Face unlock does the same. With a camera and without face unlock installed, it says so, and how to have it.
- AC10: The installer puts the gestures as today, with a touchpad or without one, and without one it says in a line that there is none.
- AC11: The camera works only while its page is the one that is seen, in the window that is in use.

### Startup apps
- AC12: The page has the person's own entries (`~/.config/autostart`), each with its icon, its name, when it opens and a switch. Not the system's, nor the person's copy of one of the system's.
- AC13: What was added can be changed later: its wait, and of a command its name and the command too. "Add an app" shows those that are installed and are not there yet, with a search. "Add a command" asks for a name and the command, which is a line of the shell; one that is cut (a quote that does not close) is not taken.
- AC14: Each one can wait from 0 to 120 seconds, and it does: tried in a session that begins.
- AC15: Taken out of the list, the app stays installed and its entry goes to the trash. The message that says it has "Undo".
- AC16: If two entries open the same program, both say it.
- AC17: What it writes works without Kinobu: after `kinobu remove`, or with a version without Grove, the apps open just the same, with their wait.
- AC18: An entry that somebody else writes or changes (the app itself, GNOME's Settings) is seen at once as it is, never as Grove remembers it. GNOME's Settings and Grove see each other's switch.
- AC19: One whose app is not installed any more says so, and can be taken out.
- AC20: If the entry cannot be written (a full disk), the person is told and the page shows what there is.

### Willow
- AC21: Willow can do it: "open Spotify when I log in, ten seconds later", and undo it.

## Out of scope
- **Willow's own settings** (the author, 2026-12-25): this window is for the system; Willow looks after itself, in its own.
- **Extensions** (the author, 2026-12-25): GNOME's own Extensions app does it well, also when GNOME has turned them all off.
- What GNOME's Settings already have, and the rest of GNOME Tweaks (one by one later, with a reason).
- The order in which the apps open, conditions, and what opens for every user.
- What an app that is a snap keeps in its own folder to open by itself (`~/snap/*/current/.config/autostart`): Ubuntu's `snap userd` opens it, and it is changed in that app.
- What is not a setting stays apart: Gate, Trail, Sprout, Willow's capsule, and Echo's window that repairs a drive.

## Decisions
- D1 (the author, 2026-12-25): one big app, and not one more small one. Its name is Grove, and under it "Kinobu's settings".
- D2 (the author, 2026-12-25): a section without its hardware is not hidden: it says that nothing was found.
- D3: the sections have plain names; Seasons, Ripple, Echo and Iris stop being names on the screen when it takes their place. Said to the author, who corrected other things and not this one.
- D4 (the author, 2026-12-25): the system's own entries are not shown. There are 18 in a clean Ubuntu, with names as "AT-SPI D-Bus Bus".
- D5 (the author, 2026-12-25): the hardware together, and the other three together.
- D6: "Startup apps" ("Aplicaciones de inicio") and not "At login": the author asked for another name.
- D7: the wait is in the entry's own command and not in a program of Kinobu's: AC17.

## Open questions
None.
