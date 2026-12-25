<!-- Managed by Kinobu: rewritten on every run and update. Do not edit it, changes are lost: add your own skills next to this one. -->
# Desktop (GNOME on Wayland)

In this guide: Settings (workspaces, screen lock) · Extensions (gestures, Willow's window, text of the screen, notices, dock,
clipboard) · Accounts, mail and calendar · Dictation (Handy) · Shell and terminal · Sounds · Power and startup.

## Settings

Read and change them as the user, inside the graphical session:

```bash
gsettings get org.gnome.desktop.interface color-scheme
dconf dump /org/gnome/shell/extensions/     # every extension's settings
```

The look (accent, icons, cursor, fonts, wallpapers) comes from a theme: change it with
`kinobu-theme`, never by hand; the size of all the text has its own setting (both in look.md).

- Workspaces are fixed: `org.gnome.mutter dynamic-workspaces` and
  `org.gnome.desktop.wm.preferences num-workspaces`.
- A new user's app grid has the System, Settings and Utilities folders; their place, what is in them later and the dock are the user's: no run of Kinobu writes them
  (`org.gnome.desktop.app-folders`); the apps follow where GNOME or the user puts them.
- Screen lock: the screen that turns off by itself comes back without a password
  (`org.gnome.desktop.screensaver lock-enabled` false); a suspend (`ubuntu-lock-on-suspend` true) and
  Super+L always lock. To lock the idle screen too: `lock-enabled` true.
- GNOME turns the extensions off at each lock and on again at each unlock; @APP_NAME@'s extension keeps that
  quick. Ubuntu's two searches in the app grid, the web and the Snap shop, are turned off by a first setup (still on where that was
  before 0.5.1): `gnome-extensions enable|disable web-search-provider@ubuntu.com` (or `snapd-search-provider@canonical.com`).
- Clock: 24 h with weekday and date. Weather: the location set in GNOME Weather
  (`org.gnome.shell.weather locations`).

## Extensions

```bash
gnome-extensions list --enabled
gnome-extensions enable|disable <uuid>
gnome-extensions prefs <uuid>
```

The ones that @APP_NAME@ brings: Caffeine (its button in the quick settings keeps the screen on), clipboard-indicator, desktop-cube,
CoverflowAltTab, blur-my-shell and weatheroclock; and its own, `shell@kinobu.os` (the theme in GNOME's panels, the gestures, a wallpaper for each workspace).

Touchpad gestures with 3 and 4 fingers, and with the thumb and three as they close (`4-pinch`) or open (`4-spread`): Grove > Touchpad (`@LAUNCHER@ grove touchpad`) writes `~/.config/kinobu/ripple.json`
(`{"gestures": {"3-sides": "windows", "4-up": "desktop"}}`; a missing one is GNOME's own; `nothing` does nothing) and the
extension `shell@kinobu.os` follows it at once. For up, down and those two also `overview`, `apps`, `maximise`, `minimise`, `close`, `notifications`,
`quick-settings`, `screenshot`, `lock`, `play`, `terminal`, `browser`, `agent` and `willow`; for the sides, `windows` or `tracks`. With `apps` or `overview`
in `4-pinch` or `4-spread`, GNOME follows the hand, and inside the overview the contrary gesture closes it. A new user starts with three fingers down `desktop`, four to the sides
`windows`, up `maximise`, down `minimise`, closing the hand `apps`, opening it `desktop`, and with the scroll at 50 (on a computer with a touchpad). The scroll speed (`~/.config/kinobu/scroll-speed`, a
percentage of GNOME's) needs a library in GNOME Shell, loaded by
`~/.config/systemd/user/org.gnome.Shell@.service.d/kinobu-scroll.conf` from the next login on; without
that file GNOME Shell starts as Ubuntu ships it.

Willow's window stays at the bottom, over the others, through the same extension: over the dock when it comes out, and where the person
leaves it if they drag it, until the session ends. The window in front keeps the keyboard, but Esc is Willow's while it is on the screen
(it closes it), and Delete while there is something heard to erase. Without the extension it is an ordinary window.

Super+Shift+T copies the text of an area of the screen, or what its QR code says (`@LAUNCHER@ text`): the same extension marks it and
Tesseract reads it on this computer. It says so when a piece is missing: `kinobu update` brings the packages, a new login the extension.

The notices about the computer come from the same extension (Grove > Notices); the ones turned off are in
`~/.config/kinobu/echo.json` (`{"off": ["charger", "disk", "usb", "unplugged", "windows"]}`). They sound like Ubuntu's alerts; the
agents' have their own sounds ([agents.md](agents.md)). `disk` is the health of NVMe disks (UDisks' `SmartCriticalWarning`; see it
with `udisksctl info -d DRIVE`). `windows` is an NTFS drive unplugged without ejecting it: its notice opens
`@LAUNCHER@ repair DEVICE` (such as `sdb1`), a window that repairs it with UDisks.

User extensions live in `~/.local/share/gnome-shell/extensions/`; new ones load after logging out
and in. The dock is Ubuntu Dock (`dash-to-dock` settings; its icons are `org.gnome.shell favorite-apps`), with @APP_NAME@'s logo on its Show Apps
button. Clipboard history: the clipboard-indicator extension (Super+V). It keeps the last 15 things copied, passwords and
dictated words too, in clear in `~/.cache/clipboard-indicator@tudmotu.com/`: Ctrl+F8 is its private mode, and `excluded-apps`
of its settings (`/org/gnome/shell/extensions/clipboard-indicator/`) leaves out what is copied in the windows of those classes.

## Accounts, mail and calendar

A user with no account picture gets one of GNOME's at random when @APP_NAME@ sets them up (only
then: a chosen one is never replaced); Settings > System > Users changes it.

Settings > Online Accounts connects Google, Microsoft and others; Contacts and Calendar then show
them. Geary reads that mail and runs in the background (`org.gnome.Geary run-in-background`,
started hidden from `~/.config/autostart/geary-autostart.desktop`), so new mail is notified; with no account yet it opens its window at login.

## Dictation (Handy)

Handy transcribes on this computer (Super+Space). On Wayland GNOME owns the shortcut and
`ydotool` types the text. If nothing is typed: `systemctl --user status ydotool`,
`ls -l /dev/uinput`, and Handy's Advanced > typing tool must be ydotool. Handy pastes with Ctrl+V: in a terminal, Claude Code
reads the clipboard itself, with `wl-paste` (package `wl-clipboard`, which @APP_NAME@ installs).

## Shell and terminal

Bash with Oh My Bash (`~/.oh-my-bash`, set in @APP_NAME@'s block of `~/.bashrc`; aliases defined
after it win). The prompt's icons need a Nerd Font, set in Ptyxis (`org.gnome.Ptyxis font-name`),
VS Code (`terminal.integrated.fontFamily`) and the JetBrains IDEs
(`~/.config/JetBrains/<IDE><version>/options/terminal-font.xml`). Another terminal app needs the
same font, or the prompt shows boxes.

For a person typing, never in an agent's shell: fzf (Ctrl+R, Ctrl+T), zoxide (`z`), `lt` (eza), `bat` and `fd` (Ubuntu's
`batcat` and `fdfind`), with the terminal's own colours. Also `tldr` (`tldr -u` fetches its pages
the first time). `cd`, `ls`, `cat` and `>` are the usual ones; `cp` and `mv` ask before writing over a file. `kinobu update` brings Oh My Bash to the version that @APP_NAME@ has checked;
a newer one of the user's (`upgrade_oh_my_bash`) stays.

Ptyxis opens only the window asked for (its session restore is off). New windows show fastfetch once (`~/.config/fastfetch/config.jsonc`); `ff` shows it again in
the theme's colours. Deleting the `Managed by` line at the top of that config keeps the user's own
changes on updates.

## Sounds

@APP_NAME@ plays a soft chord when a session starts (`/etc/xdg/autostart/kinobu-login-sound.desktop`)
and its goodbye when it ends (user service `kinobu-logout-sound.service`), both
`@LAUNCHER@ sound login|logout`. GNOME's alert sounds switch
(`org.gnome.desktop.sound event-sounds`) silences both. Each user chooses in Grove > Look > Sounds
(`@LAUNCHER@ grove look sounds`) or with `kinobu-theme pick login-sound|logout-sound kinobu|off|FILE`:
the choice is in `~/.config/kinobu/look.toml`, a file of their own is copied into
`~/.local/share/kinobu/sounds/`; `kinobu-theme sound login` prints what will play.

## Power and startup

- Screen off: `org.gnome.desktop.session idle-delay` (seconds).
- Suspend: `org.gnome.settings-daemon.plugins.power sleep-inactive-ac-timeout` and
  `sleep-inactive-battery-timeout` (seconds). The power button suspends. Never while reading or watching: Caffeine.
- Night light: `org.gnome.settings-daemon.plugins.color night-light-enabled`, its hours (`night-light-schedule-automatic` and `-from`,
  `-to`) and `night-light-temperature` (lower is warmer).
- Startup apps: Grove > Startup apps (`@LAUNCHER@ grove startup`), which writes `~/.config/autostart/*.desktop`. A wait is in the entry's own
  command: `Exec=sh -c "sleep 10 || exit; exec APP"` (GNOME ignores `X-GNOME-Autostart-Delay`). The welcome tour opens once after the setup;
  again with Super+F1.
