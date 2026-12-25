# Grove: how
Status: draft (2026-12-25). What and why: [spec.md](spec.md). What is here was looked at; what is missing for the tasks is in §5.

## 1. The window
- `Adw.NavigationSplitView` with an `Adw.Sidebar` (libadwaita 1.9, which Ubuntu 26.04 has) and an `Adw.NavigationPage` for each section, made the first time. A breakpoint folds it.
- Tried in a drawing made with the real pages (2026-12-25): those of Ripple, Echo, Seasons and Willow's settings come out of their windows and work inside another one with no change of their own. Seasons' six tabs go to the header (`Adw.ViewSwitcher`).
- `apps/grove.py` has the window and the column only. Each section is a module with one function that gives its page, and says what it is when there is nothing to set up.
- `run.py` and `tools/launch.py`: `themes`, `gestures`, `notices` and `face` become `grove --page X`; one instance (`os.kinobu.Grove`), and the page asked for goes to it with the command line.

## 2. What each one needs
| Section | From | To be done |
|---|---|---|
| Look | `seasons*.py` | Its window lends its place for dialogs, for messages, and for "closed while something is being changed" (`on_close`, `working`): what it asks of `self` as a window goes to a small object that Grove gives |
| Touchpad | `ripple.py`, `choices.py` | `Choices` gives a page and not a window. The banner "no touchpad" becomes the empty page; `has_touchpad` is asked again when the window is in use |
| Notices | `echo.py`, `choices.py` | The same |
| Willow | `willow_settings.py` | The hard one. It is a window of Willow's process and asks it (`talk`) for the models and what is left of the plan. In another process: `voice.json` is what both read, and Willow has to follow it while it is open |
| Face unlock | `iris.py` | The camera follows the page that is seen, and not only the window |
| At login | new, `autostart.py` (no window) and its page | §3 |

## 3. At login
- **GNOME 50.1 pays no heed to `X-GNOME-Autostart-Delay`**: the word is not in `gnome-session-service` nor in systemd's generator, and an entry with 10 began in the same second as those with none (2026-12-25, by the journal of a login). So the wait is in the command: `Exec=sh -c "sleep 10; exec …"`, as [../daily-use/spec.md](../daily-use/spec.md) already says for Spotify. It needs nothing of Kinobu (AC17).
- Kept beside it, so that it can be shown and undone: `X-Kinobu-Exec` (the command as it was) and `X-Kinobu-Wait` (the seconds). If `Exec` is not the one that those two make, somebody else wrote it: what is shown is what it says now (AC18). Never `X-GNOME-Autostart-Delay`: a GNOME that read it again would wait twice.
- Off is `X-GNOME-Autostart-enabled=false`, which `gnome-session-service` reads and GNOME's Settings write (each app's page has there a switch, "Autostart", with no wait and no list).
- An app is added as a copy of its `.desktop` file, with no field codes (`%u`, `%F`) in its command.
- The page of `~/.config/autostart` is a folder of the person's: nothing in it is ever written by a run of the installer that it did not write before, and Kinobu's own there (Geary's, the welcome's) are shown as any other.

## 4. What names today's apps
Some 45 files: the four `.desktop` files and their icons, `blocks/desktop.py` (the Settings folder of the app grid), `blocks/own.py`, `look.py`, `face.py`, `shortcuts.py`, `run.py` (`WINDOWS`), `launch.py`, `do.py`, `willow/settings_tools.py`, the welcome tour, the extension's texts, six languages, three skills, README, the tests of the windows. In an update the four old icons go and the new one takes the place of Seasons in the app grid, only if the person had not moved them out of the folder.

## 5. To be looked at before the tasks
- How Willow follows `voice.json`, and where the models and the plan come from when it is closed.
- Whether the wait counts from the login or from the start of the session's services, and what a logout does to a `sleep` that is still waiting.
- The entries that snaps leave (`~/snap/*/current/.config/autostart`), which another program of Ubuntu's opens.
- The arrow of a row that opens points up when it is closed, with Yaru's icons: theirs, or something of the theme's.
- How a rollback to 0.7.x finds the four icons again.

## 6. In what order
1. The window, with Touchpad and Notices; the old names open it. 2. Look. 3. Willow and Face unlock. 4. At login, with Willow's tool. 5. The installer, the documents and the whole trial in the VM. Each one leaves the program working.
It shares almost nothing with [../gaming/](../gaming/spec.md) (APT, the catalogue, the drivers): either can go first.
