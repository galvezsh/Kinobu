# Grove: how
What and why: [spec.md](spec.md). In what order: [tasks.md](tasks.md).

## 1. The window
- `apps/grove.py` has the window, the column and nothing else: an `Adw.NavigationSplitView` with an `Adw.Sidebar` (libadwaita 1.9, which Ubuntu 26.04 has), and a `Section` for each page: its bar, with the page's tabs and buttons, and the page. A section is made the first time that it is seen (AC6).
- Two breakpoints, both in `sp`, so that large letters count as a narrow window: under 1080 the tabs of Look go from the bar to the foot; under 720 there is one thing at a time. The window is never under 440: the widest thing of a page, a theme's card, needs 418.
- One instance, `os.kinobu.Grove`: `run.py grove [SECTION [TAB]] [--edit THEME]`. A second call brings the open window to that section.

## 2. A page that lives in any window
`apps/page.py`. A `Page` (an `Adw.Bin`) knows neither its window nor whether there are others beside it. What it offers to whoever holds it: `tabs`, `buttons`, `close()` (True: it is still changing something, and the window goes out of sight until `done()`) and `asked(tab, theme)`. What it is told: `look()` when it comes to sight, when it goes, and when its window is in use again; `watch()` each 2 seconds while it is in sight, for what is plugged in. `in_use()` is what the camera needs (AC11).
A `Host` is a window of pages: Grove, or `Alone`, which is each one of today's four windows. When Grove takes their place, `Alone` goes (G10).

| Section | Its page | What it had to change |
|---|---|---|
| Look | `seasons.LookPage` | Dialogs, the pointer and the keyboard's place are asked of its window; its pages can be scrolled to the sides, and the wallpapers go one under another when there is no room for two |
| Notices | `echo.NoticesPage`, on `choices.Choices` | Nothing |
| Startup apps | `startup_page.StartupPage`, new; `startup.py` has no window | §3 |
| Touchpad | `ripple.TouchpadPage`, on `choices.Choices` | Without a touchpad, the page that says so in place of the banner over options that do nothing. Ripple does it already |
| Face unlock | `iris.FacePage` | The camera follows the page. A third state: a camera, and face unlock not installed |

## 3. What opens at the login
- **GNOME 50.1 pays no heed to `X-GNOME-Autostart-Delay`** (facts.md), so the wait is in the command: `Exec=sh -c "sleep 10 || exit; exec spotify"`. It needs nothing of Kinobu (AC17). Without `|| exit` a logout in those ten seconds stopped the `sleep` and the app opened just then (seen in the VM).
- **The file is the only thing that counts** (AC18): nothing is kept beside it. `Command.read` understands that form, `sleep 10; …` and `sleep 10 && …`, and says what is left without the wait: an app with its words, or a line of the shell. What Grove writes is read back the same, which is a test, and so is that GLib opens it with every word whole.
- GNOME's Settings have a switch for each app (Apps, Autostart; a patch of Ubuntu's). On, it leaves in the folder a **link** to the app's launcher; off, it deletes the file, or writes `X-GNOME-Autostart-enabled=false`. So a change here of an entry that is a link puts a file in its place: written through the link, it would be the app's launcher that changes. And an entry of Grove's turned off in Settings is lost with its wait: it was their file as much as ours.
- On, or off: what `gsm-app.c` looks at (`X-GNOME-Autostart-enabled`, `Hidden`, `OnlyShowIn`, `NotShowIn`, `X-systemd-skip`, `X-GNOME-HiddenUnderSystemd`, `X-GNOME-Autostart-Phase`). Turning one on takes out what was stopping it.
- `DBusActivatable` goes when a command is written: with it GNOME asks the app to open itself, and does not look at the command.
- An app is added as a short entry of its own (name, icon, command, `TryExec`, `Path`, `Terminal`) with the file name of its launcher, by which GNOME's Settings finds it. A whole copy would grow old: a snap's launcher has its revision in it.
- A line for `bash` stays bash's (`exec bash -c …` after the wait): `sh` does not understand `source`, `[[` and others. Another program takes `TryExec` out, which named the one of before.
- A file that GLib cannot read whole does not open, for GNOME neither: its row says so and only lets it be taken out. Written over, what it had after the fault would be lost.
- Whose it is: one with the name of an entry of the system's (`/etc/xdg/autostart`, `/usr/share/gnome/autostart`) is the system's, changed by the person, and is not shown (D4).
- The same thing twice: the same program, and all the words of one are in the other. Two scripts of one Python, or two web apps of one browser, are not the same.
- A command is given to `sh -n`, which runs nothing, and its first word has to be there.
- The command of an entry can be changed too, when it is not just what the app's own launcher says: then it would say nothing to anybody.

## 4. What named the four apps
Some 45 files: the four `.desktop` files and their icons, `blocks/desktop.py` (the Settings folder of the app grid), `blocks/own.py`, `look.py`, `face.py`, `shortcuts.py`, `run.py` (`WINDOWS`), `launch.py`, `do.py`, `willow/settings_tools.py`, the welcome tour, the extension's texts, six languages (also inside the pages: "Echo tells you…"), three skills, README, the tests of the windows. The modules keep their names (`ripple.py`, `echo.py`, `iris.py`, `seasons*.py`), and so do the person's files (`ripple.json`, `echo.json`), which the version of before reads too.

## 5. In the place of four (`blocks/own.py`)
**Since 0.8.1 (2026-12-25) none of this is there** but the names of the modules and of the person's files: both steps and that part of the rollback are out, every computer being at 0.8.0. In their place, until every computer has passed 0.8.1, `own.old-names` takes the four names out of the dock, of the app grid's folders and of the list, where a removal would put them back from. A list that is the person's goes on being theirs, in its order.
`kinobu-launch` has only `grove [SECTION [PAGE]]`, and `themes`, which is the word of Super+Ctrl+T; `gestures`, `notices` and `face` are out. "Seasons", "Ripple", "Echo" and "Iris" go on finding Grove when they are typed (AC4).

What 0.8.0 did:
- `own.before-grove`: the four launchers and their icons go, as Kinobu's files that they are.
- `own.grove-place`, only for a user that comes from before 0.8.0: Grove goes just before Seasons (or the first of the four that is there) in the dock and in one folder of the app grid, wherever the person had put it. A list that they had made theirs goes on being theirs: what Kinobu does there is not written down as its own (`ledger.quiet`). An update never arranges the app grid (that is `desktop`, only in an install).
- **The four old names stay in those lists**: GNOME passes over an app that is not there, and with a rollback to 0.7.x, whose own steps put the four launchers again and take Grove's, they are where they were. A whole install writes the folder clean, if it is not the person's.
- `kinobu-launch themes | gestures | notices | face`, the words of before, go on opening their section: a key or a notice of a session that began before the update has them.
- **Grove's launcher and icon go before the hand-over** of a rollback to one before 0.8.0 (`rollback.switch`): until 0.7.1 a list rebuilt from the computer took any `os.kinobu.*` for its own, so they stayed, and opened nothing (seen in the test VM, 2026-12-25). Now they are looked for by name (`own.APPS`): a new app goes in that list.
- Both steps go once every computer has passed 0.8.0, and that part of the rollback with them.

## 6. Not ours
- The arrow of a row that opens points up when it is closed, with Yaru's icons: Ubuntu's link sends the new arrow of libadwaita to the old "down" one, in every app.
