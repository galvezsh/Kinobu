# The keyboard shortcuts, for who comes from Windows, macOS or Omarchy
Status: **what is added is approved** (the author, 2026-12-18), and is in 0.6.0; **no key of before changes its place** (debated and decided, 2026-12-22). One file: it is small.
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
- AC6: **Trail begins with how they are remembered** (asked by the author, 2026-12-18), so that a person learns the rule and not only the list: a first group, "How to remember them", with the four rows below, in the six languages. It comes with AC2 and AC3 and never before: without them it is not true.

| Row | Keys shown | In Spanish |
|---|---|---|
| The system, the windows and what is used most | Super + key | El sistema, las ventanas y lo que más se usa |
| Open an app; with S, R and T, take something from the screen | Super + Shift + letter | Abrir una aplicación; con S, R y T, capturar algo de la pantalla |
| Open a page of Settings | Super + Ctrl + letter | Abrir una página de Configuración |
| Mute | Super + Alt + letter | Silenciar |

## Debated: nothing changes its place (the author, 2026-12-22)
The rule: **a key is there because it is needed, and never repeats a simpler one**. Being as in Windows, macOS or Omarchy only decides between two that are equally good.
- Super+Space stays the dictation: to search, Super alone is enough. No Super+Alt+Space for all the apps: that is Super twice.
- Super+N, the notifications, and Super+M, the quick settings (M for menu): side by side on the keyboard in the same order as in the top bar, the notifications in the middle and the menu at the right.
- Super+H minimises and Super+A shows all the apps, as in GNOME.

## Stays, though someone expects another thing (decided)
- Super+1 to 9, the dock's apps, as in Windows and Ubuntu. Omarchy changes workspace with them; Kinobu has four, each with its wallpaper, and is not made for many.
- Super+V, the clipboard's history, as in Windows; copying and pasting stay with Ctrl+C and Ctrl+V. With Super it would mean pretending to press keys in each app.
- Super+Shift+Enter, the agent: Super+Enter opens the terminal, and with Shift the better terminal. The browser is Super+B.
- Super+L locks.

## Tasks
- [x] T1: AC1 to AC6, 2026-12-19. Each key pressed in the VM (`tests/vm/shortcuts.py`), all well; the two that had failed, Super+W and Super+Ctrl+Space, were faults of the trial: it pressed before the window had the keyboard, and read the language where GNOME does not allow it
  - Files: `blocks/shortcuts.py` (a `launch:` gets only its first key today: one custom shortcut for each), `tools/launch.py` (mail, calendar, music, editor, a page of Settings), `files/i18n/*.json` (`trail`), `apps/keys.py` (the group of AC6), `apps/welcome.py`, README.md, the skill
  - Check: unit: **the rule of AC6 holds for every key of `SHORTCUTS`** (one that breaks it later fails there; T, the text from the screen, is of from-omarchy T2: its row names it only if it is in), no key twice, an update from 0.5.3 keeps a key that the person changed, `test_remove.py`; a picture of Trail, light and dark (`shots.sh`); the VM: each key pressed, with and without a default app
