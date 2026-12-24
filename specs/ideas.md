# Ideas for later

Open ideas and checks carried over from 0.3.3's roadmap (the roadmap file is gone: work in progress
lives in a spec's `tasks.md`, the state in `CONTEXT.md`). An idea becomes work only with a spec
agreed with the author.

## For 1.0, the first release (the author, 2026-12-12)

Not to be forgotten when it is prepared, with T14 of [rebuild/tasks.md](rebuild/tasks.md).

- [ ] **Echo tells when there is a new Kinobu** (the author, 2026-12-12). It needs published releases, and the first one will be 1.0. With it, `kinobu update` must tell "nothing is published yet" (GitHub answers 404) from "GitHub could not be asked": today it says the second for both.
  - What the user sees: a notice, "Kinobu 1.1 is available" and "To install it, type kinobu update in the terminal" (a sample was shown to the author on 2026-12-12); once per version, never again for the same one. A fourth switch in Echo, on by default; off means that nothing is asked.
  - How: GitHub is asked for the latest release at most once a day, through `selfupdate.latest()` (it warns on screen when it cannot ask: here it must stay silent). Nothing about the user or the computer is sent.
  - The author, 2026-12-22: it must not need a program that is always running. It does not: something that runs for a second when the computer starts and once a day, and ends.
  - To decide: what asks. A systemd user timer (daily, `Persistent=true`, with a random delay) running a small tool, with the notice given by it, is the first candidate: GNOME's extension must not go to the network. Also whether the notice has a button that opens a terminal with the update.
  - Work: the tool and its wrapper in `run.py`, the timer in the block `own`, `NOTICES` in `echo.py`, the texts in every `files/i18n/*.json`, where the last version told is kept (`~/.local/state/kinobu/`), and README. Tests: newer, same and older version, no internet, switch off, told once.

## From Omarchy (the author, 2026-12-18)

Agreed, with its spec: [from-omarchy/](from-omarchy/spec.md). In 0.6.0, a better terminal, Sprout's page and the new shortcuts; in 0.6.1 (0.5.4 was never a version of its own): the text from the screen (Super+Shift+T). The shortcuts: [shortcuts/](shortcuts/spec.md). Later: Kinobu's actions in GNOME's search, and Déjà Dup.

## Open, not confirmed (the author, 2026-12-22)

They went through every idea that day: these stay for some day, and none is agreed. Willow's and the agents' (below, "Later") stay as they were.

- **Files between the phone and the computer**: Packet for Android, which would bring Flatpak (its whole design is written: D10 of [from-omarchy/](from-omarchy/spec.md)), and LocalSend for the iPhone (D5).
- **One sound, when the computer starts**, as Windows 11, in place of those of coming in and leaving: "After 0.6", below.
- **Claude Code's own sandbox, left ready**: it limits what its commands can touch ([its docs](https://code.claude.com/docs/en/sandboxing)). It needs `bubblewrap`, `socat` and, on Ubuntu, a profile for AppArmor. The person would turn it on: Kinobu never changes the agents' permissions.
- **A notice when Ubuntu updates itself in the background**, one of GNOME's: that it is updating, so if the internet goes slower for a while, that is why. To be seen: how to know it (APT's daily services, and the snaps, which are another thing), that it comes only when there is something large to download, and that it is not one more notice each day: a switch in Echo.
- **A theme for the start-up menu (GRUB)**: they would like it, and know that it is hard. It touches the boot, with Secure Boot on, and a large update of Ubuntu must not be able to break it. Never without trying it first in a virtual machine, a change of Ubuntu's version too. Until then, the rule stays: Kinobu does not touch GRUB.
- **More icon packs**: `kinobu-assets`, below.
- **More options for the themes**, perhaps: "Look", below.
- **One bar at the bottom for the Windows theme** (the author, 2026-12-22): the top bar and the dock in a single one, as in Windows, and chosen in Seasons. Hard, and perhaps not possible as it should be.
  To begin with: the extension [Dash to Panel](https://extensions.gnome.org/extension/1160/dash-to-panel/) does this and names GNOME 50 and 51 (looked at that day; not tried; Ubuntu has no package of it). To be seen in the VM: that a theme can put it and take it out without logging out and leaves the person's dock as it was; Kinobu's colours in the panels, Willow's capsule (it stands on the dock), the blur, the cube and the menus Applications and Places; and what happens in a GNOME that it does not name yet.

Dropped that day, not to be offered again: fish as a profile of the terminal, Kinobu's own alert sounds, passkeys with the face or the fingerprint, and `kinobu update` telling that the folder has a newer Kinobu.

## For 0.6 (the author, 2026-12-12): built in a branch of its own, merged on 2026-12-19

The big step of Willow: [willow/](willow/spec.md).

## After 0.6 (the author, 2026-12-13)

- [ ] **What was taken out of Willow 0.6** (2026-12-18), only if it is missed: the list is D33 of [its spec](willow/spec.md), the whole design is in `git show 6717849:specs/willow/`, and for clicking inside any app, in `git show 6717849:specs/ideas.md`.
- [ ] **Willow looks after the computer: programs, repairs, files, and a mail begun** (the author, 2026-12-19). It has its spec, approved that day and built after 0.6: [care/](care/spec.md).
- [ ] **One sound, when the computer starts** (asked for and looked into on 2026-12-13; the author leaves it for when Willow is done). The goodbye sound goes: it is heard only when logging out. The welcome one plays on the login screen the first time it appears after turning the computer on, as Windows does, not at each login.
  - It can be done with no new permission: tried in the test VM, [facts.md](facts.md), "A sound on the login screen". A user unit with `ConditionGroup=gdm` and a mark in `/run`.
  - Proposed, to be confirmed before the spec: silent when the computer was left muted (read from `/var/lib/alsa/asound.state`); with automatic login it plays on entering, once per start too; cut short by a very quick login, left so. One sound for the whole computer, as the login screen cannot read a person's home: Seasons keeps one card (on or off, Kinobu's or a file, Listen) and changing it asks for the password (`pkexec`, as Iris does).
  - Work: the block `branding`, `sound` in `tools/launch.py`, a small root tool for Seasons, `SoundGroup` in `seasons_sounds.py`, `look/sounds.py` (the two keys of `look.toml`), the texts in every language, the skill, README, `adopt.py` and `undo.py`. An update takes out the goodbye's unit and the old autostart entry. `kinobu rollback` must be able to read what it leaves.
  - To try by ear, on real computers: the speakers, HDMI (the first three seconds may be lost, as at login) and Bluetooth.

## Look

- [ ] The wallpapers kept ready ([wallpapers/](wallpapers/spec.md)) in copies of the size of the screen: a picture of 5120x2880 takes 59 MB, one of 1920x1200, 9. Only if the memory is missed in a computer with little (2026-12-24).
- [ ] Later for your own themes, if they are missed: the terminal's own colours, a new palette in a theme, and the theme's own icons, cursor, fonts and wallpapers in the editor (decided on 2026-11-19 to leave them in Seasons' tabs, where they are the user's over any theme; `theme.toml` already takes them by hand).

## Willow, the voice assistant

The author considered Willow done on 2026-11-19; on 2026-11-26 they asked for the voice agent below. On 2026-11-23 they dropped comparing the powers and the two separate agent settings, and asked for the real check below.


- [ ] A whole conversation, and the real download of the models (about 450 MB): started on 2026-11-23 in a throwaway home and stopped by a cut in the internet (which led to the download fix). The check: a question spoken by the voice worker, transcribed by Handy, answered by Willow's agent and voiced by each engine. Run it again when the connection is good.

## Later

- [ ] **The heavy programs of Kinobu in a quicker language, Rust for example** (the author, 2026-12-19). Not now: first they exist and are used; then, only those that turn out heavier than they should, one by one.
  Measure before choosing one: in Willow's wait, Python is not what weighs (Handy writing down, Claude's servers and Kokoro making the voice; facts.md, "From the end of a sentence to the voice"), so there it would hardly be noticed. Where it could be: the memory of an app that is always open, and the 0.2 s that Python with GTK takes to start.
- **`kinobu-assets`: icon packs that only ship their source** (Fluent, WhiteSur, Tela and Colloid; out of the setup until then, decided on 2026-11-17). Their `install.sh` does not just copy a folder: it assembles each variant (WhiteSur's makes 84 copies, `sed` recolourings and links). Nobody publishes them ready-made in a form a setup can pin: not Ubuntu, Debian or Arch's official repositories, and gnome-look.org's download links expire. The plan, so that no third-party script ever runs on a user's computer:
  1. A public repository `galvezsh/kinobu-assets` (GPL-3.0, the packs' licence), with `packs.toml`: for each pack its upstream repository, the tag or commit, the SHA-256 of that source archive, the `install.sh` options and the variants to keep (for example Fluent `standard` with its `-dark` and `-light`, WhiteSur `-t default`, Tela `standard`, Colloid default).
  2. A GitHub Actions workflow (`.github/workflows/build.yml`, on manual dispatch and on a tag): on `ubuntu-latest`, for each pack it downloads `https://codeload.github.com/<repo>/tar.gz/<tag>`, checks its SHA-256 against `packs.toml` (stops on a mismatch), runs `bash install.sh -d "$OUT/<pack>" <options>` as a normal user with no network beyond that download, and packs the result reproducibly (`tar --sort=name --mtime=@0 --owner=0 --group=0 -cJf <pack>-<version>.tar.xz`).
  3. A GitHub release per build with the archives, a `SHA256SUMS` file, the upstream source archives themselves (GPL: the source goes with the binaries) and `SOURCES.md` (upstream URL, tag, commit, licence and authors of each pack). Each pack keeps its `COPYING` and `AUTHORS` inside its folder.
  4. In Kinobu, one line per pack (`name|URL of the release archive|SHA-256|folders it contains`), next to the other icon and cursor packs: the setup downloads, checks and unpacks into `$PREFIX/share/icons`; `kinobu update` replaces a pack when its line changes.
  5. Updating a pack: change its tag and SHA-256 in `packs.toml`, run the workflow, copy the new SHA-256 into Kinobu.
  6. Then: the Windows theme back on Fluent and the macOS theme on WhiteSur. The same repository can serve the themes' wallpapers.
- **More agents**, once Claude Code is complete and there is an account of each to test with (the author, 2026-12-12): Codex, then Antigravity CLI (installer, skill, note, subagent, hooks, the approval window and Willow in their headless modes). They were integrated in early 0.1 and taken out to finish one agent first; the facts found for them are in `specs/facts.md`.
- **Version names.** From 1.0 on, each major version is named after a fruit (`Kinobu v1.0 (Yuzu)`).
- Willow: more languages, a private mode with a local model (not in 0.6: D9 of its spec), and interrupting it by voice while it speaks (it would hear itself without echo cancellation; the stop button, Esc and the shortcut do it today).
- [ ] Iris turns on the infrared light of the laptops that need it (`linux-enable-ir-emitter`, see facts.md), if someone finds one that does.
