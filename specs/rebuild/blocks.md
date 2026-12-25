# Kinobu rebuild — the blocks
Part of [spec.md](spec.md): what each block does, and why it is so. The code says the rest: a module of `blocks/` for each one. A **Change**
is what is not as it was in Bash (0.3.3), whose functions are named beside each title: `git show 49cf62a:lib/<file>.sh`.

## Order and modes
| Block | install | update | user (first) | user (update) | 0.3.3 function |
|---|---|---|---|---|---|
| kinobu (Kinobu itself) | ✔ | ✔ | – | – | `install_system` (core.sh) |
| apt (optimised packages) | ✔ | – | – | – | `enable_apt_v3` (apps.sh) |
| apps | ✔ | ✔ (update form) | – | – | `manage_applications` / `update_applications` |
| ai | ✔ | ✔ (update form) | ✔ (agents only) | – | `install_ai_tools` / `update_ai_tools` (ai.sh) |
| voice (Willow) | ✔ | ✔ | ✔ | ✔ | `install_voice` (ai.sh) — **Change**: its own block |
| drivers | ✔ | – | – | – | `install_drivers` (drivers.sh) |
| gaming (what 32-bit games need of the graphics card) | ✔ (with Steam) | ✔ (with Steam) | – | – | new: [../gaming/plan.md](../gaming/plan.md) |
| face (Face unlock) | ✔ (if chosen) | ✔ (if installed) | – | – | new: Howdy repacked as `kinobu-face`, its camera; its page is in Grove ([../face/plan.md](../face/plan.md)) |
| services | ✔ | – | – | – | `configure_services` (services.sh) |
| shell (was "user") | ✔ | ✔ (update form) | ✔ | ✔ (update form) | `configure_user` / `update_user_files` (user.sh) |
| desktop | ✔ | – | ✔ | – | `configure_desktop` (desktop.sh) without the look |
| own (Kinobu's apps) | ✔ | ✔ | ✔ | ✔ | new: Grove, the GNOME extension, the scroll library |
| look | ✔ | ✔ | ✔ | ✔ | `install_look` + `apply_look` (look.sh) |
| branding | ✔ | ✔ | – | – | `install_login_screen`, `install_boot_splash`, `install_session_sounds` |
| shortcuts | ✔ | ✔ | ✔ | ✔ | `configure_shortcuts` (shortcuts.sh) |
| context | ✔ | ✔ | ✔ | ✔ | `install_context` (context.sh) |
The finish (app grid, welcome tour, versions, next steps) is `finish_run` (core.sh).
A user run: only the software that installs in the user's folder (coding
agents) is offered, and every step marked `root` is skipped.

## What the person took out, or has in another way (2026-12-23)
One rule for every step: **the list knows what Kinobu put, so what is not there any more, or is another thing, was somebody's doing, and it stays so.**
- *Another value* (a GNOME setting, an extension turned off or on, the default browser, a service, Claude Code's `verbose`, Handy's settings, a package Kinobu had
  taken out): neither an update nor another install touches it (`Dconf.theirs`, `Dconf.undone`, `Ledger.undone`).
  A setting of the desktop that has another value than Kinobu's and that the list says nothing of is theirs too, where the user was set up before (`desktop.theirs`): it was so when the list
  began, or Kinobu found it as it wanted it. One with no value at all is put.
- *Taken out* (the block of `~/.bashrc`, a note, a link, a hook, the subagent, a program put with APT, the login screen, the boot splash, a group): an update
  leaves it so and says it (`Ctx.left_out`, `unless_out`); an install puts it back, which is the way to have all of Kinobu's again.
- What Kinobu needs to work (its own files for every user, its mandatory packages) is not in this: it comes back.
- The list keeps it as an `out` ("kind:name") from the run that finds it missing until it is there again; not after a run that was cut, when nobody can say who it was, nor for
  what Kinobu's own windows delete (`adopt.ENDS`: the start of the welcome tour, the scroll speed back at GNOME's).
- **The dock and the order of the apps are the person's alone** (the author, 2026-12-25): no run writes `favorite-apps` nor `app-picker-layout`. Until 0.8.0 an install did.
  Where the dock is stays Kinobu's (the author, 2026-12-26): at the bottom, not a panel, hiding behind the windows that reach it (`files/desktop/dconf.ini`).
- What is only a beginning (the gestures, the account picture, Handy's settings, the three folders of the app grid) is for a user's first time (`Ctx.first`).

## Check (before anything) — `check_requirements`, `check_hardware` (check.sh)
Same checks and texts: regular user (not root), administrator rights (sudo/admin group; in a
user mode: Kinobu installed instead), Ubuntu 26.04 (other Ubuntu = warning), amd64, a GNOME
session (XDG_CURRENT_DESKTOP has GNOME and WAYLAND_DISPLAY or DISPLAY), free space ≥ 25 GB
(5 once Kinobu is there, for an update or a setup that was cut; not in user modes), internet (TCP 443/80 to Ubuntu's servers, 3 s each, any of four; an `update` goes on
without it: what is installed is applied again, AC16).
Hardware facts: x86-64-v3 (`/lib64/ld-linux-x86-64.so.2 --help`), KVM (`/dev/kvm`, vmx/svm),
discrete GPU (`lspci` + `NVIDIA|Radeon (RX|Pro)|Arc`), Secure Boot (`mokutil --sb-state`).
**Change**: `plan` and `check` run it too; `plan` does not stop on a failed requirement (it
shows the failures and the plan anyway).

## Kinobu itself (block `kinobu`) — `install_system`, `bootstrap`
1. bootstrap: `curl ca-certificates gnupg` when missing (apt update + install). Without them it goes no further. Any `packages_step` that finds a
   package that no source has asks for the lists once and looks again: an Ubuntu just installed has none.
2. The version: developer mode (git checkout) copies launcher, `src/`, `files/`, LICENSE into
   `versions/<v>` (temp + rename), else the self-update already did it; `current` → it. What a cut run left halfway of any version goes.
3. Wrappers in `$PREFIX/bin` (core.md §2), 0755.
4. Login entry `/etc/xdg/autostart/kinobu-user.desktop` (`$PREFIX/etc/xdg/autostart` for a
   test prefix), from `files/apps/user-setup.desktop` (runs `kinobu-launch user-setup`);
   that login also puts on whole a theme that was cut half way (`look.applying`, in the state folder, is there while `look.apply` works).

## apt — `enable_apt_v3`
With x86-64-v3: `/etc/apt/apt.conf.d/99enable-amd64v3` = `APT::Architecture-Variants
"amd64v3";`. Without: info line.

## apps — `manage_applications` (apps.sh)
Steps in order: repositories of the chosen apps → apt update + full-upgrade → base packages +
chosen apps of Ubuntu's (missing ones only; unavailable = warning) → each app of a maker's own repository (a step apart,
optional: one that fails does not stop the rest) → virt-manager extras when chosen
(it asks for the password; default network autostart) → snaps (with
flags) → vendor .debs → Handy → Handy settings → GraalVM → purge unneeded (sssd kept when
configured; Ubuntu's Help, yelp, is left alone: `ubuntu-desktop-minimal` needs it) → autoremove, clean → default browser.
**Changes**:
- `apps.upgrade`: a source that has nothing for this Ubuntu (an old PPA of the person's, a maker that is down) is a warning that names it, and
  the rest is updated. Before `full-upgrade` it is simulated: when it would take out the desktop (`PROTECTED`) or a package that somebody asked for,
  only what takes nothing out is put (`upgrade --with-new-pkgs`), with a warning. A simulation that fails counts as a no. Sources that APT cannot
  even read (two files with another key for the same address) stop it, with their name; in an update this step is optional, so that one without
  internet still renews the rest.
- `packages_step`: before asking for them, one simulation (`apt.that_fit`): APT puts all or none, so when they clash with what the computer has, or
  would take out something that the person asked for, they are tried one by one, and the ones that cannot be are a warning. `whole` (a maker's app,
  face unlock): all or none, also when no source has one of them. What no source has is a change and a warning, never "already installed". Ubuntu's `npm` is not asked for when there is
  another one (the Node.js of its maker, nvm).
- **virt-manager asks for the password** (`door_step`, 2026-12-23; AC13). Ubuntu lets in whoever is in the group `libvirt`, without a password and with
  root's power, and its package puts every administrator there at each of its updates; out of the group nobody is asked anything: it does not connect.
  Kinobu took the person out of the group, so it did not work until an update of libvirt opened it whole. Now the group does not matter: a polkit rule that
  goes before Ubuntu's asks for an administrator's password (GNOME's window; kept for five minutes), the daemon is told to ask polkit, with everything else
  of `/etc/libvirt/libvirtd.conf` as it is, and its socket is open to all, but only while the file that makes the daemon ask is there. Three files of the
  program's (`files/libvirt/`): they stay with it and go with it. Who was in the group before is left as they are; an update only renews the files that are there.
- What is taken out (the purge, autoremove) is optional: a package that fails there does not stop a setup.
- The default browser is the first of the chosen ones **that is there**.
- **What could not be put on the day of the install** (2026-12-23): its warning names the command that brings it, `AGAIN` (an update does) or `LATER` (only an
  install); `test_who_tries_again` compares them with what each one does. An update brings no apps, but it does bring uv, that Willow's voice needs.
- `files/apt/vscode.sources` is, letter by letter, what its package writes at each of its updates.
- Repositories: each REPOS entry gets the pinned key fingerprint(s) (`apt.key_file`, AC11); the key that is there is looked at in the same way, so one
  left empty by a power cut, or of before its maker changed it, is brought again, in an update too (`apps.key.*`): a key that ended leaves its app
  without updates, and for APT it is only a warning. A source that the person has already, in another file and on, is the one used, and Kinobu's is not
  written (or goes): with another key for the same address APT reads no source of the computer.
  The fingerprints are looked up from the vendor's official page and recorded in facts.md with
  the date; a vendor that rotates keys gets a warning and its app is skipped.
- **Steam** (specs/gaming/; the menu "Gaming", not ticked): `apps.i386` lets Ubuntu install 32-bit packages before the sources, only when it was not
  allowed; then its source and its two packages, like any maker's app. Its source file and its key are, byte for byte, the ones of its own package, so that
  there is one of each. The block `gaming`, after `drivers` and in updates too, brings the 32-bit half of Mesa and of the NVIDIA driver that there is.
  `gaming.terminal` hides XTerm's two launchers with copies of them that say `NoDisplay=true`, in `$PREFIX/share/applications`, while it is there only because of Steam; it goes in the list, so that it goes with Steam.
  When it is there in another way (Ubuntu's package, the snap, a Flatpak) nothing of it is put, and a line says which.
- Handy: the release's `.deb` asset is verified against the GitHub asset `digest` (sha256) when
  the API gives it; without a digest it is not installed automatically (warning + link).
- Chrome and LM Studio: their makers publish no checksum for their `.deb`, so it comes by HTTPS from its maker's own address and the name of its
  package is looked at (`dpkg-deb -f`; one that cannot be read is not installed). An exception that the author accepted (AC11). Chrome's adds Google's
  signed repository, which updates it; LM Studio's adds none: nothing updates it, and Kinobu says so.
- GraalVM: downloaded to `~/.cache/kinobu/`, where a download that was cut goes on in the next run; the archive goes once it is unpacked. `GRAAL_SHA256` is in the code: read once from Oracle's `<url>.sha256` (facts.md).
- After the upgrade: `apt.reboot_required()` → `need_reboot("system updates (new kernel)")`.
- Update form (`update_applications`): upgrade, snap refresh, Handy (configure only when new),
  GraalVM when present, autoremove/clean. No new apps.

## ai — `install_ai_tools`, `update_ai_tools` (ai.sh)
npm prefix `~/.local`; `~/.local/bin` on PATH for the run; Claude Code's own installer downloaded and run as the user (a failure = warning); LM Studio .deb;
uv installer; default agent file `~/.config/kinobu/agent`. Update form: `claude update`, `uv self update` (15 minutes each at most).
npm's folder is changed only when it is the system's: not one of the person's in their home, nor with nvm, which does not go with it.

**Ollama is put by Kinobu, not by its installer** (`ollama.py`, 2026-12-23), as its page says to do it by hand, only in system runs: its release on GitHub with
the checksum that GitHub gives (with the AMD libraries when there is such a card), unpacked beside the one that is there and swapped once it is whole and on the disk; its own user
(in `render` and `video`), the person in its group, `ollama.service` as its installer writes it. An update gets it only when there is a newer one, and starts the service again only if it was on.
What it does not do, and its installer does: take the old one out first, bring 1.8 GB each time, add NVIDIA's repository. Nor does it touch one that is there in another way (a snap, `~/.local`): it says so.

## voice (Willow) — `install_voice` (ai.sh)
Kokoro model and voices, Piper voices of the desktop language (en otherwise), `willow.py
--prepare` (uv: Python 3.12 + the packages of `tts_worker.py.lock` in uv's cache, each checked by its sum), `voice.json` created
with `"engine": "kokoro"` when missing, the `.desktop` and icon (system run); for a new user, Handy's settings as `apps` writes them for the first one. Downloads keep
resuming (`fetch`); a model that is there with another size than its own (`SIZES`) was cut, and is brought again. **Changes**: no Qwen3-TTS, no llama.cpp, no `VOICE_QWEN`; model files get pinned SHA-256s
(Kokoro's release and Piper's Hugging Face files, of one commit of theirs).

## drivers — `install_drivers` · services — `configure_services`
`ubuntu-drivers devices` says, for each device, every version that would do and the one it recommends: there is something to install only when a device with a
recommended one has none of them (`list` gives up to ten for one card, and `install` puts one). Then `ubuntu-drivers install`, reboot, MOK note with Secure
Boot. Optional: a driver that fails does not stop a setup. Services: the uinput udev rule, ydotool user service + retry drop-in, openvpn.service
disabled, but where somebody has a tunnel in `/etc/openvpn/*.conf`. ModemManager is left as Ubuntu has it.
With the rule and ydotool, a program of the person's that nothing confines can type and click in any window, Gate's too; on Wayland it could not without them. It is
the price of dictating in any app, and why Gate is a fence and not a wall: it stops an agent that does what it says, not a program that wants to get round it.

## shell (was "user") — `configure_user`, `update_user_files` (user.sh)
The terminal's tools (`shell.tools`, an update brings them too), Oh My Bash at the commit that `OMB_COMMIT` names (never its installer; without the person's settings of git, which could send it to another address, and with no question that nobody
would see; one that was cut goes and comes again; an update brings an older one to that commit, with what the person has in it, and leaves a newer one, that is theirs; its own question at a terminal is off: closed there, it left a lock that stopped every terminal after it), the Nerd Font (pinned SHA-256; unpacked beside its folder, and there only with its four styles), the `~/.bashrc`
managed block (`files/shell/bashrc.sh`; Java's only when the person has not named another one), fastfetch (a config without the "Managed by" line is
the user's), Ptyxis font + palette profile + `restore-session false`, VS Code terminal font
(only when unset), JetBrains terminal font (product-info.json rules), the account picture
(AccountsService; only the first time). No terminal is told to use a font that could not be put. Update form: bashrc block, fastfetch, Ptyxis fresh start,
ydotool retry (for a new user too), and the font when Ptyxis names it and it is not there.

## desktop — `configure_desktop` (desktop.sh), without the look
Extensions (EGO download for the GNOME Shell major + Ubuntu's own; merged with the user's
enabled/disabled lists; Ubuntu's two searches in the app grid turned off, `OFF_EXTENSIONS`; the list of those that are off is written first and alone, facts.md), dconf.ini (clock, weather city from the time zone, by `zone.tab`, that has them all
(`zone1970.tab` lacks Amsterdam, Stockholm and 104 more), workspaces, power,
files), Geary in the background (its login entry, changed by somebody, is theirs). A setting the user
changed after Kinobu set it, or had already before the list, stays theirs in another install (`desktop.theirs`).
**Change (F4)**: each EGO extension is its own optional step: a failed download or install is a
warning ("<uuid> could not be installed: try again later"), the run goes on.

## own — new with the daily-use list
Grove in the app grid, and nothing that still names the four apps that it was until 0.8.0 (`own.old-names`; [../grove/plan.md](../grove/plan.md) §5); Kinobu's extension (`files/extension/shell@kinobu.os`, which also makes the lock and the unlock quicker: `restyle.js`) in
`$PREFIX/share/gnome-shell/extensions/`, for every user (GNOME sees it at the next login), turned on
unless the user turned it off (it is said); the extension that put the wallpapers of each workspace until 0.7.0 taken out, unless the person has it on (`own.old-extension`; [../wallpapers/plan.md](../wallpapers/plan.md) §7); User Themes off when no theme is chosen in it (specs/quick-lock/); the scroll library built into `$PREFIX/lib/kinobu/`; what the touchpad starts with, only the first
time of each user (`own.touchpad`, [../daily-use/spec.md](../daily-use/spec.md) I1); the package
`gir1.2-gudev-1.0` for the notice of the USB devices and the three of the text of the screen, optional (a package an update must bring goes here: `apps` installs its own only the first time). Apart from
desktop because updates run it: desktop's settings are the user's after the first install.

## look — `install_look`, `install_look_packs`, `apply_look` (look.sh)
System part: the `kinobu-theme` wrapper, the Show Apps icon
(Yaru + hicolor), the LOOK_PACKS (pinned SHA-256, unchanged). **Change**: the themes, the CSS
templates and the translations are no longer copied: the engine reads them from
`current/files/`. User part:
`kinobu-theme refresh` (a look file with a theme) or `kinobu-theme set kinobu`.

## branding — login screen, boot splash, session sounds (look.sh + helpers)
- Login screen (D5, AC14). `kinobu-login-screen` (tools/login_screen.py):
  Ubuntu's Yaru `gnome-shell-theme.gresource` copied with only `#lockDialogGroup`'s background
  replaced by Kinobu's picture, registered as the `gdm-theme.gresource` alternative (priority
  50); GDM settings file `/usr/share/gdm/dconf/95-kinobu-login` (no logo, green accent) +
  `generate-config`. **Changes**:
  - No apt hook. A system unit `kinobu-login-screen.service` (Type=oneshot,
    `Before=display-manager.service`, `WantedBy=graphical.target`) runs `kinobu-login-screen
    --if-needed` at every boot; a path unit `kinobu-login-screen.path`
    (`PathChanged=/usr/share/gnome-shell/theme/Yaru/gnome-shell-theme.gresource`) runs it after
    Ubuntu updates its theme.
  - Fail-safe: the stamp holds the SHA-256 of Ubuntu's source, of the picture, the build version
    and `gnome-shell --version`. `--if-needed` with a stale stamp rebuilds; if the build fails or
    its result lacks a resource of the source (`gresource list` compared), the alternative is
    **removed** (Ubuntu's screen comes back) and the reason goes to the journal.
  - **There is always a login screen**: GNOME Shell does not start on one whose theme is missing, empty, without its style or closed to its user, so
    each thing that touches it ends by asking the only question that matters, whoever broke it: *can somebody who is not root read `gdm.css` in it?*
    The service runs the wrapper with `--if-needed`, then `setpriv --reuid nobody … gresource list THEME | grep gdm.css`, and without it takes the
    alternative out: also with Kinobu's folder deleted by hand. The tool asks the same (`seen`) before it trusts the stamp and before a new theme
    takes its place, on the disk and `0644` by then, in a folder `0755` whatever the person's umask.
  - The theme is deleted only when the link does not lead to it any more (`release`): with a full disk `update-alternatives` fails, and Kinobu's stays;
    `--remove` says so and ends with 1. GDM's settings are written apart and renamed: with a file cut halfway in that folder GDM does not start.
- Boot splash: `kinobu-boot-splash` (tools/boot_splash.py): own two-step theme with the maker's logo, frames of `files/branding/plymouth`,
  chosen by hand with `update-alternatives --set`, initramfs rebuilt only when frames change.
- Session sounds: an autostart entry for login, and `kinobu-logout-sound.service`, a user unit enabled `--global` that does nothing in the
  login screen's own session.

## shortcuts — `configure_shortcuts` (shortcuts.sh)
SHORTCUTS table, SHORTCUT_RELEASES, custom keybindings `kinobu-N`, `free_kinobu_keys`, the
cheat sheet data `SYSTEM_DIR/data/shortcuts.tsv`, the welcome tour `.desktop`. One that the person changed stays theirs; one that they deleted or put
back to GNOME's own (it is empty then) stays so in an update, and an install brings it again: it is the way back. Trail and Willow say the keys
that GNOME has now (`sheet.py`), and nothing of one that was taken out, nor of dictation without Handy. **Change**:
stale `custom-keybindings/kinobu-N/` entries beyond the table are reset (`dconf reset -f`).

## context — `install_context` (context.sh)
Skills rendered into `SYSTEM_DIR/skills/{kinobu-system,kinobu-dev,kinobu-council}` (the shortcut table
in shortcuts.md from SHORTCUTS), links in `~/.claude/skills`, the read-only subagent
(`~/.claude/agents/kinobu-inspector.md`, `adm` group once), the note in `~/.claude/CLAUDE.md`
(managed block, the user's language), Concise output style unless chosen, `verbose` false, the
hooks in `~/.claude/settings.json` (replaced only the entries that run kinobu-notify and nothing else, `is_ours`: one of the person's that
names it, or that runs it after something of its own, is theirs).
**Change**: kinobu-notify is `tools/notify.py`; Gate is `apps/gate.py`.
**A yes in Gate is to the whole of what will be done, and it is shown as it will be done** (`notify.asked`, 2026-12-23): Bash its command letter by letter, and first, in words, that it asks to leave its sandbox; Read its path, WebFetch its
address, Write and Edit the path and what is written; any other tool all its input as JSON, never only its own words for it ("description"). What is on no screen (`unseen.written`: what turns a line round, what has no width, a loose carriage
return, other blanks) is written as `⟨U+202E⟩`. It goes in a 0600 file. The box scrolls, with its bar in sight and "There is more below" until the end is reached. When an input cannot be told there is no "Allow". `short` is only for notices. The scene to look at it: `tests/desktop/scenes/gate.sh`.

## Finish — `finish_run` (core.sh)
The three folders for Ubuntu's own apps (System, Settings, Utilities: a user's first time only, also in `kinobu user`; an app that the person has in a folder of their own stays there), welcome tour once after the first install,
`SYSTEM_DIR/version` (system runs) and `~/.config/kinobu/version`, next steps.

## Decisions that go through all of them
Two layers (system + each user, no `/etc/skel`, no dconf system defaults); `kinobu user` for
other users; quiet screen with the log; a failing agent installer warns; weather city from the
time zone; the app grid's three folders; Gate's focus rule (no initial focus, 0.8 s; the first Tab goes to what allows nothing, and a letter typed takes the keyboard off the buttons and begins the 0.8 s again); Willow's
powers (its own tools now, specs/willow/), no memory of the user; the agents' note short
and the skills read on demand; the boot splash under the maker's logo, chosen by hand; session
sounds drawn by code; themes as data (specs/themes.md); always installed: Python, Node.js,
GraalVM, the GNOME apps, Handy; app names never translated, technical IDs `os.kinobu.*`.
