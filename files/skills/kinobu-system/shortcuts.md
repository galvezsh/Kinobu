<!-- Managed by Kinobu: rewritten on every run and update. Do not edit it, changes are lost: add your own skills next to this one. -->
# Keyboard shortcuts

Set by @APP_NAME@. Super+K shows them on screen.

| Group | Shortcut | Action |
|---|---|---|
@TABLE@

## How they work

- How they are chosen: Super + key, the system and the windows; Super+Shift + letter, an app (S, R and T take something from
  the screen); Super+Ctrl + letter, a page of Settings; Super+Alt + letter, mute.
- App shortcuts are custom keybindings at
  `/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/@APP_ID@-N/` (and `-N-2`, the second key of the same one), running
  `@LAUNCHER@ <action>`; the rest are GNOME keys such as `/org/gnome/desktop/wm/keybindings/close`.
- @APP_NAME@ applies them again on every update and they win: a GNOME key or a user's shortcut on
  the same keys loses them. So give the user's own shortcuts free keys (Settings > Keyboard > Custom Shortcuts): they are kept.
- Is a key free? The table has only @APP_NAME@'s: look also in `gsettings list-recursively | grep -i '<super>'` (GNOME's and the dock's)
  and in the user's own (the `dconf dump` below).
- One of its own that the user changed, deleted or put back to GNOME's own stays as they left it, and its keys are free.
  `kinobu install` brings back the ones that were deleted or reset.

```bash
dconf dump /org/gnome/settings-daemon/plugins/media-keys/
gsettings get org.gnome.desktop.wm.keybindings close
```
