# `kinobu remove` — how
Part of [spec.md](spec.md). Names, signatures, order and texts here are decided. The list and its kinds: [../installed/plan.md](../installed/plan.md).

## Pieces
| Piece | What |
|---|---|
| `src/kinobu/undo.py` (new) | `stays(ctx, item)`, `undo(ctx, item)`: one thing of the list put back. `../rollback/` uses it too |
| `src/kinobu/removal.py` (new) | The question, the screen of what goes and what stays, the other users |
| `src/kinobu/blocks/remove.py` (new) | `BLOCKS`: the steps, with the same engine as an install |
| `src/kinobu/system/apt.py` | `simulate`, `remove` with its guard, `autoremove` |
| `src/kinobu/system/files.py` | `without_block(path, begin, end) -> str`, `prune_made(path, made) -> None` |
| `src/kinobu/look/command.py` | `kinobu-theme remove` and `kinobu-theme own` |
| `src/kinobu/tools/launch.py` | `user_setup()` and `sound()` do nothing with the mark |
| `src/kinobu/{cli,check}.py`, `engine/step.py`, `ui/term.py` | The command, the modes `REMOVE = "remove"` and `REMOVE_USER = "remove-user"`, `Report.stays` |

## The command
- `cli.EXTRAS`, the words each command accepts after it (today any command takes any): `update`: none, `--continued`; `plan`: none, `install`, `update`, `user`, `remove`, `remove user`; `remove`: none, `user`; `list`: none, `all`; the rest: none.
  Anything else → `E_USAGE`.
- `requirements(ui, sys, paths, user_mode, is_online=online, light=False)`: with `light`, free space and internet are neither asked nor shown. `remove` uses it. For `remove user`, `user_mode=True`, and the line "Kinobu on this computer" is left out: someone left behind by
  another person's `kinobu remove` has only their own part (AC18).
- `Ctx.user_mode` is true for `REMOVE_USER` too. `ctx.chosen` holds the ids of what goes: programs, and `own` for the person's own things.
- Help: `remove     Take Kinobu off this computer and put Ubuntu back as it was ("kinobu remove user": only for your user)`.
- Order in `run_command`: banner → `requirements` → not installed (nor a user part) → `E_NOT_INSTALLED` "Kinobu is not on this computer: there is nothing to take out" → the list opened and, when missing, rebuilt in memory → the question → (`REMOVE`)
  `sudo_start()` and the other users → the screen → Enter → `apply()`. Until `apply()` nothing is written, the list neither.
- `apply()` for these modes: the same lock, log and version check; in place of `backup_settings`, `dconf dump /` into `state/removed-<run id>.ini`; at the end, `ui.summary` with that copy.
- `again_command`: `kinobu remove`, `kinobu remove user`.

## The question (`removal.choose(ui, ctx) -> set[str] | None`)
One `checklist(ui, "What goes with Kinobu", "Tick what you want to take out. What is not ticked stays, and Ubuntu keeps it up to date.", "", items)`. An item per program (id = the program's) that has a thing of kind `apt`, `snap`, `tool`, `extension`
or the Java `tree` in the lists this mode handles; `None` when the person quits. Headings without items are left out:
| Heading | Which | Ticked |
|---|---|---|
| `Programs` | The ones of the menus and of `PROGRAMS` with `only_kinobu` false; description: `catalogue.program_desc`; Claude Code: `your conversations and your account stay`; Ollama: `with its models` | no |
| `Only Kinobu uses these` | `extensions`, `looks`, `support` | yes |
| `They may be older than Kinobu` | Those with any thing that is not sure | no |
| `Yours` | `own`: `Your own themes, wallpapers and sounds`, description `2 themes, 3 pictures, 1 sound`; only when `kinobu-theme own` prints something | no |

Without a terminal: `plan` takes what is ticked by default; `remove` stops with `E_TTY`.

## The screen (`removal.show(ui, ctx, others)`), then `wait_enter`
`This goes` — `Kinobu and its apps` · `Its look, shortcuts and settings: GNOME goes back to how it was before Kinobu` · `Its login screen, start-up screen and sounds` (REMOVE) · `Its part in Claude Code and in the terminal` · `Programs: <names>`
`This stays` — `Your documents and projects: none of them is touched` · `Programs: <names>, with their updates` · `What you changed yourself in Settings after Kinobu` · `The drivers: <names>` (REMOVE, when there are) · `Each program's own data` · `Your face, if you added it: …` (REMOVE_USER, with `kinobu-face`: taking it out needs root) ·
`Your own themes, wallpapers and sounds, in ~/.config/kinobu and ~/.local/share/kinobu` (when they stay) · `The logs and a copy of your settings as they are now, in ~/.local/state/kinobu`
With other users: `! <names> also use Kinobu here. Their desktop keeps the settings but loses what they point to. Better: each of them runs "kinobu remove user" first.`
(`Afterwards they can still do it, with ./kinobu remove user in the downloaded folder.`)
Notes: `Save your work and close your apps first: an open one may close when its icons change.` · `Log out and in when it ends.`
Question: `Press Enter to take it out, or Q to leave everything as it is.`

`others(ctx) -> list[str]`: the lines of `getent passwd` with a uid from 1000 to 59999 but one's own, where `sudo test -f <home>/.config/kinobu/version` succeeds.

## The steps (`blocks/remove.py`)
`BLOCKS`, in this order; `blocks.for_mode(REMOVE)` gives all, `REMOVE_USER` the ones marked *user*. Each step takes its things from the list: `check` → those that `goes()` picks, or `None`; `apply` → for each one, `why = stays(ctx, item)`; `why` →
`ui.report.stays.append(f"{tilde(item.name)}: {why}")`, else `undo(ctx, item)`; in both cases `ledger.drop(item)`. So a second run only finds what is left (AC13), and `plan` shows `stays` without doing anything.
`goes(ctx, item)`: for `apt`, `snap`, `tool` and the Java `tree`, `item.program in ctx.chosen`; for anything else, `not item.program or item.program in ctx.chosen`.

| Block | Steps, in order |
|---|---|
| 1 `Your desktop` *user* | `remove.mode`: the note of the mode that is dressed (`look.mode`) goes first, or Kinobu's extension, which GNOME takes a while to turn off, would take the settings that go back for "Dark Style" and put the theme on again (seen in the VM, 2026-12-24). `remove.wallpapers`: the list of the wallpapers (`wallpapers.json`), for the same reason: as each of the other extensions goes, GNOME turns Kinobu's off and on, and with its list there it wrote its own picture, whose file goes with Kinobu, over the one that had gone back (seen in the VM, 2026-12-25). `remove.extensions`: the shared lists of extensions. `remove.settings`: every other `setting`. `remove.palettes`: the terminal's (below). **Each of the three reaches GNOME as one change** (`Dconf.together`; the risk below). `remove.units`: `user:` units. `remove.choices`: browser, npm. `remove.scroll`: deletes `~/.config/systemd/user/org.gnome.Shell@.service.d/kinobu-scroll.conf` and its folder when empty, then `systemctl --user daemon-reload` |
| 2 `Your files` *user* | `remove.look` (`always`): `theme remove`. `remove.shell`: the block of `~/.bashrc`. `remove.agents`: the block and the JSON of Claude Code, the links, the subagent. `remove.files`: the rest of the user's list (`json`, `file`, `tree`, `link`, `extension`). `remove.tools`: `claude`, `uv` |
| 3 `Programs` | `remove.packages`, `remove.unused` (`always`): APT. `remove.arch` (`optional`), after both: no more packages of 32 bits. `remove.snaps`: one by one, `optional`. `remove.ollama` |
| 4 `The computer` | `remove.login`: while `login_dir` or `/usr/share/gdm/dconf/95-kinobu-login` is there, `login-screen --remove`. `remove.boot`: while `/usr/share/plymouth/themes/kinobu` is there, `boot-splash --remove`. `remove.system-units`: `system:` and `global:` units. `remove.groups`. `remove.system-files`: `file`, `tree` and `link` of the system's list but the ones under `paths.bin`; then `systemctl daemon-reload` and, if the udev rule went, `udevadm control --reload-rules` |
| 5 `Kinobu itself` *user* | `remove.own-user`: the user's folders (below). `remove.own-system` (`root`): `$PREFIX/lib/kinobu`, the commands of `paths.bin`, and last `system_dir` |

- `theme`, `login-screen` and `boot-splash` are run from the copy that is running (`python3 -I -X utf8 <ROOT>/src/kinobu/run.py <tool> …`), not through the commands in `paths.bin`, which may be gone already.
- `remove.packages`, when `handy` goes: first `pkill -x handy`, and `~/.config/autostart/Handy.desktop`, which Handy writes, goes with it.
- Both `remove.own-*` start with `ledger.forget(part)`: the runner saves the list after each step, and it must not come back.
- `remove.own-user`: `~/.cache/kinobu` (and `kinobu-notify` and `kinobu-willow` beside it, made where there was no folder of the session), and `config` and `user_data` without the paths of `kinobu-theme own` when `own` is not ticked (asked **before** block 2, and kept in the run); in `state`, everything but `*.log` and `removed-*.ini`, and `dconf-*.ini` become
  `old-dconf-*.ini` (AC17: the next install starts its own "first copy"). `REMOVE_USER` then writes `config/removed` with the version.
- `blocks/finish.py`, in `versions`: a step `finish.back` deletes `config/removed` when it is there (`install`, `update` and `user` are asked for by the person; the screen before `update` says `You took Kinobu off your user: this brings it back`).
- Nothing is imported after `system_dir` is gone: `removal.py`, `undo.py`, `ui/*` and `traceback` are imported at the start of the command.
- `report.need_reboot("the start-up screen")` when `remove.boot` ran; always `next_step("Log out and in: GNOME lets go of Kinobu's extension then")`; with `gone` packages, `next_step("To have back what Kinobu took out of Ubuntu: sudo apt install --no-install-recommends <them>")`;
  `REMOVE`: `next_step("If you want Kinobu again: https://github.com/<REPOSITORY>")`.
- `ui.summary` gains the section `This stays` with `report.stays` (settings: one line with how many, their keys in the log).

## Putting one thing back (`undo.py`)
| kind | `stays(ctx, item) -> str` (why; `""` = it can go) | `undo(ctx, item) -> None` |
|---|---|---|
| `file` | `there` → `it was there before Kinobu`; in the home with another SHA-256 → `you changed it` | `remove`/`remove_user`, then `prune_made` |
| `tree` | `there` | The same |
| `link` | Not a link to `target` → `you changed it` | `remove`/`remove_user`, then `prune_made` |
| `block` | Its marks are gone → nothing to say, dropped; only the end one is → `the end of Kinobu's part is not marked in it: take it out by hand`; it cannot be read → `it cannot be read` | `change_theirs(path, without_block(…))`; only blank text left and `created` → the file goes. For `~/.bashrc` with a `tree` under `/opt/java` that stays, or in `REMOVE_USER`, the block's place takes three lines: `# Java (GraalVM)`, `export JAVA_HOME=<tree>`, `export PATH="$JAVA_HOME/bin:$PATH"` |
| `json` | Not plain JSON → `it has comments: take out <keys> by hand`; it cannot be read → `it cannot be read` | Each key as a setting (below); `null` → the key goes, and the objects left empty by it; `{}` left and `created` → the file goes |
| `setting` | See below | `write` or `reset` |
| `extension` | | Its folder under `~/.local/share/gnome-shell/extensions/` |
| `unit` | The state is not `now` → `you changed it` | `enabled` → `disable` (`user:` with `--now`); `masked` → `unmask`, then `start` if it was `enabled`; `disabled` → `enable` |
| `group` | | `gpasswd -d <user> <group>` |
| `arch` | Not sure (a list made again) → `it may be older than Kinobu`; a package of it that somebody may need is there → `there are still some` | `Apt.disallow`: what is left and nobody needs goes (`Apt.of_nobody`: APT keeps it for ever), then `dpkg --remove-architecture <name>` |
| `choice` | The value is not `now` | `browser`: `xdg-settings set default-web-browser <was>`; `npm-prefix`: `npm config set prefix <was>`, or `npm config delete prefix` with `""` |
| `tool` | | `claude`: `~/.local/bin/claude`, `~/.local/share/claude`. `uv`: `~/.local/bin/uv`, `uvx`, `~/.local/share/uv`, `~/.cache/uv`, `~/.config/uv/uv-receipt.json`. `ollama` (root): `systemctl disable --now ollama`; `/etc/systemd/system/ollama.service`, `/etc/systemd/system/ollama.service.d`, `/usr/local/bin/ollama`, `/usr/local/lib/ollama`, `/usr/share/ollama`; `userdel ollama`; `groupdel ollama` (both `check=False`) |
| `apt`, `snap` | | By their steps: `Apt.remove`, `snap remove <name>` |
| `gone`, `driver` | Always `""`; only dropped | Nothing |

The `.kinobu.bak` next to a file of `block` or `json` goes with it. `prune_made(path, made)`: from the folder of `path` up to `made`, `rmdir` while it is empty. Every path **that comes from a list** is checked before it is deleted: the user's list only inside the home, the system's only under `$PREFIX`,
`/etc`, `/opt/java` and `/usr/share/keyrings`, three levels deep at least; otherwise `E_FILE`, because a damaged list must never delete anything else.

### Settings, the first rule that fits
1. Under `…/custom-keybindings/kinobu-<n>/` → the folder is reset. Under `/org/gnome/desktop/app-folders/folders/Settings/`, when Kinobu added that folder → the same (its name is a file of Kinobu's).
2. Shared list → the value now, without `added`, plus the `taken` that are not there; empty and `was` not set → reset. When `extensions` stays: only `shell@kinobu.os` goes, and `disable-user-extensions` stays as it is.
3. `look`: the three `picture-uri`, when the file they name is outside `user_data` and `system_dir`, or is one of `own` that stays → stays, without a word. Any other → `was`.
4. The value is not `now` → stays: `you changed it`.
5. `was`, or reset when it is `null`.

`remove.palettes`: each `/org/gnome/Ptyxis/Profiles/<uuid>/palette` in `dconf dump` (not from `profile-uuids`: when Kinobu made the first profile, the step before has reset that list) that begins with `'kinobu-` is reset.

## APT
```python
PROTECTED = ("ubuntu-desktop-minimal", "ubuntu-desktop", "ubuntu-minimal", "ubuntu-standard", "ubuntu-session", "gdm3", "gnome-shell",
             "gnome-session", "gnome-control-center", "nautilus", "network-manager", "snapd", "sudo", "systemd", "python3", "linux-generic")
def simulate(self, *args: str) -> set[str]           # LC_ALL=C apt-get -s <args>: the names of its "Remv" and "Purg" lines; no root
def beyond(self, names: list[str]) -> set[str]       # what purging them takes that is neither in names nor automatic (apt-mark showmanual), or is PROTECTED
def remove(self, names: list[str], purge: bool = False) -> dict[str, str]    # what stayed → the package it would have taken
def autoremove(self) -> None                         # nothing when simulate("autoremove") touches PROTECTED: a warning
```
`remove`: `go` = the names installed. While `beyond(go)` is not empty: each name whose own `beyond([name])` is not empty leaves `go` with one of those packages as the reason; when none has one by itself, the last name of `go` leaves. Then one `apt-get purge` (or `remove`) with what is left.
What the install takes out goes through it too, so Kinobu can never take a metapackage again. A package that stays: `<name>: <package> needs it`.

## The look (`look/command.py`)
- `kinobu-theme own`: one path per line: the folders of `USER_THEMES`; the files of `WALLPAPERS_DIR` but `wallhaven-<id>.*` with an id that a factory theme names (`theme_wallhaven`, both modes); the files under `OWN_SOUNDS`.
- `kinobu-theme remove`: only files, never settings, when nobody is putting a theme on (`alone`): `gtk-{4,3}.0/kinobu.css` and the block in each `gtk.css` (the file goes when only blank text is left); the links named in `icon-links` and `cursor-links` that are links; `~/.icons/default/index.theme` with Kinobu's mark; the folders of
  `~/.local/share/icons` for which `ours()` is true; `palettes/kinobu-*.palette`; and the folders it leaves empty among `~/.icons/default`, `~/.icons`, `palettes`.

## Risks
| Risk | Answer |
|---|---|
| A damaged or edited list deletes what is not Kinobu's | The paths' check; programs only when ticked; APT's guard |
| The running code deletes itself | It is the last step, everything is imported before; tried in the VM |
| GNOME keeps the extension in memory until the session ends | The extensions are turned off first, then their folders go; the end asks to log out |
| GNOME Shell can stop for ever, or crash, when a setting changes while it frees others (facts.md, 2026-12-19) | Some 160 settings go back in three changes, not one by one |
| The power goes out between `login_dir` and the unit | Kinobu's unit already puts Ubuntu's login screen back when Kinobu is not there |
| Another user keeps hooks and `LD_PRELOAD` to files that are gone | Claude Code shows the hook's error and goes on; the loader ignores a missing library and GNOME starts. The screen names them (AC4) |

## Versions and docs
facts.md, "Taking Kinobu out" (2026-12-12): each vendor's own instructions, what `purge`, `snap remove` and `unmask` do, and a real removal in the test VM.

## Since 0.7.0 (2026-12-23, the whole review)
- **What a step puts back leaves the list once GNOME has it**: the settings reach GNOME at the end of the step, so a run that is cut before does them again (`put_back`).
- **What is the person's inside a folder of Kinobu's keeps it whole** (`shell.theirs_in`): something of theirs in Oh My Bash (`git status` says it), a font that is not Kinobu's next to the terminal's. The end says so.
- **Kinobu's hooks are known by what they run**, wherever the person has them now and whatever they changed in them; a hook of theirs stays, also in a group of Kinobu's.
- **A path where Kinobu writes nothing is left alone and said** (`undo.in_place`); it does not stop the run. `undo.checked` is still the last wall.
- **When it cannot be known which themes are theirs** (`kinobu-theme own` fails), all that there are count as theirs: they would go without a word, and stopping would leave somebody whose Seasons does not start with no way out.
- When git cannot say whether there is something of theirs in Oh My Bash, it stays, and it is said.
- **With a full disk** (AC12), `~/.cache/kinobu` and Willow's voices go before anything is written (`removal.make_room`).
- Of `/usr/local/bin` go Kinobu's commands (`TOOLS`) and the ones in the list, not everything with its name. The start-up screen's folder is the last of its step: a run that is cut finds it and does it again.
- **When systemd does not answer, it stops** and says it: going on would leave a service on with nobody that knows it. Run again, it goes on from there.
