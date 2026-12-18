# The keyboard shortcuts, for who comes from Windows, macOS or Omarchy
Status: **what is added is approved** (the author, 2026-12-18), for 0.5.4; **what would change its place is to be debated**, not decided, and nothing of it is built. One file: it is small.
Read that day: GNOME 50's own keys, Omarchy 4.6's manual (hotkeys), [Apple's list](https://support.apple.com/en-us/102650) and [one of Windows 11](https://www.winhelponline.com/blog/master-list-keyboard-shortcuts-windows-11).

## Goal
Keys that most people already know. The author's own habits do not count more than that.

| Keys | For | As in |
|---|---|---|
| Super + key | The system and the windows | Windows, macOS |
| Super+Shift + letter | Opens an app; S, R and T take something from the screen | Omarchy |
| Super+Ctrl + letter | A page of Settings | Omarchy |
| Super+Alt | Mute | Kinobu |

## Added (approved)
- AC1: Super+W closes the window too; Super+Shift+R records the screen (GNOME's own recorder).
- AC2: Super+Shift + B browser, F files, A agent, E mail, C calendar, M music, N text editor. Each opens the person's default app; with none, a notice says so. The keys of today stay.
- AC3: Super+Ctrl + A sound, B Bluetooth, N network, D displays, P power, in Settings; T, the themes, in Seasons.
- AC4: Super+Ctrl+Space changes the keyboard's language. **Today no common key does it**: `RELEASES` took Super+Space from it and left only `XF86Keyboard`.
- AC5: Trail shows them all, in the six languages. No key is there twice, and a key that GNOME loses is in `RELEASES`.

## To be debated (the author, 2026-12-18: not now)
| Keys | Today | Proposed | As in |
|---|---|---|---|
| Super+Space | Dictation (Handy) | Search | macOS, Omarchy |
| Super+H | Minimise | Dictation (Handy) | Windows |
| Super+M | Quick settings | Minimise | macOS, Omarchy; in Windows, all of them |
| Super+A | All apps | Quick settings | Windows |
| Super+Alt+Space, or Super twice (GNOME's own) | Nothing | All apps | Omarchy |

They go together: each one takes the key that another leaves. With them, a notice once after the update says that the keys have changed and that Super+K shows them.

## Stays, though someone expects another thing (decided)
- Super+1 to 9, the dock's apps, as in Windows and Ubuntu. Omarchy changes workspace with them; Kinobu has four, each with its wallpaper, and is not made for many.
- Super+V, the clipboard's history, as in Windows; copying and pasting stay with Ctrl+C and Ctrl+V. With Super it would mean pretending to press keys in each app.
- Super+Shift+Enter, the agent: Super+Enter opens the terminal, and with Shift the better terminal. The browser is Super+B.
- Super+L locks.

## Tasks
- [ ] T1: AC1 to AC5
  - Files: `blocks/shortcuts.py` (a `launch:` gets only its first key today: one custom shortcut for each), `tools/launch.py` (mail, calendar, music, editor, a page of Settings), `files/i18n/*.json` (`trail`), `apps/welcome.py`, README.md, the skill
  - Check: unit: no key twice, an update from 0.5.3 keeps a key that the person changed, `test_remove.py`; the VM: each key pressed, with and without a default app
