# Ideas for later

Open ideas and checks carried over from 0.3.3's roadmap (the roadmap file is gone: work in progress
lives in a spec's `tasks.md`, the state in `CONTEXT.md`). An idea becomes work only with a spec
agreed with the author.

## For 1.0, the first release (the author, 2026-12-12)

Not to be forgotten when it is prepared, with T14 of [rebuild/tasks.md](rebuild/tasks.md).

- [ ] **Echo tells when there is a new Kinobu** (the author, 2026-12-12). It needs published releases, and the first one will be 1.0. With it, `kinobu update` must tell "nothing is published yet" (GitHub answers 404) from "GitHub could not be asked": today it says the second for both.
  - What the user sees: a notice, "Kinobu 1.1 is available" and "To install it, type kinobu update in the terminal" (a sample was shown to the author on 2026-12-12); once per version, never again for the same one. A fourth switch in Echo, on by default; off means that nothing is asked.
  - How: GitHub is asked for the latest release at most once a day, through `selfupdate.latest()` (it warns on screen when it cannot ask: here it must stay silent). Nothing about the user or the computer is sent.
  - To decide: what asks. A systemd user timer (daily, `Persistent=true`, with a random delay) running a small tool, with the notice given by it, is the first candidate: GNOME's extension must not go to the network. Also whether the notice has a button that opens a terminal with the update.
  - Work: the tool and its wrapper in `run.py`, the timer in the block `own`, `NOTICES` in `echo.py`, the texts in every `files/i18n/*.json`, where the last version told is kept (`~/.local/state/kinobu/`), and README. Tests: newer, same and older version, no internet, switch off, told once.

## From Omarchy (the author, 2026-12-18)

Agreed, with its spec: [from-omarchy/](from-omarchy/spec.md). In 0.5.4: the text from the screen (Super+Shift+T), a better terminal, files to an Android phone (Packet), and Sprout's page. With it, the new shortcuts: [shortcuts/](shortcuts/spec.md). After 0.6: Kinobu's actions in GNOME's search, and Déjà Dup. Not decided, seen that day:

- **Claude Code's own sandbox**, which limits what its commands can touch ([its docs](https://code.claude.com/docs/en/sandboxing)). It needs `bubblewrap`, `socat` and, on Ubuntu, a profile for AppArmor. Kinobu would leave it ready, and the person would turn it on: Kinobu never changes the agents' permissions.
- **fish as a profile of the terminal**, for who asks for it (D1 of its spec).

## For 0.5 (the author, 2026-12-12)

Built: [cleanup/](cleanup/spec.md), [screen-lock/](screen-lock/spec.md), [installed/](installed/spec.md) (`kinobu list`), [remove/](remove/spec.md), [rollback/](rollback/spec.md) and [face/](face/spec.md) (face unlock).

## For 0.6 (the author, 2026-12-12): being built in the branch `willow`

The big step of Willow: much more able. Running the AI on the computer itself was left out on 2026-12-13 (D9 of its spec). Since 2026-12-13 it is Talk first ([willow/](willow/spec.md), with what Willow does today in [willow/today.md](willow/today.md)); the window to develop by voice is on hold, not cancelled ([willow/work.md](willow/work.md), and why in [willow/debate.md](willow/debate.md)).

- [ ] **Willow with more responsibility over the computer.** Today its talk runs on Haiku at low effort (`MODES` in `willow/settings.py`; Sonnet at medium with "strong") and the only thing that changes the computer is `kinobu-do`, a short list of small actions. The author finds that it does little. What it may do alone, what waits for a yes and what it never does: in the spec.

## After 0.6 (the author, 2026-12-13)

- [ ] **What was cut from Willow 0.6** (2026-12-18): optional, for 0.6.1 on if it is missed, and what is out but not ruled out. In [willow/tasks.md](willow/tasks.md), "Later, if it is missed" and "Out, not ruled out".
- [ ] **Willow clicking and typing inside any app** (A4 of its spec), not decided. Seen on 2026-12-18, read and not tried: OpenAI's Skydive (2026-12-14) does it by voice, only on a Mac and not in the European Economic Area; Claude's own is not in its Linux app ([its docs](https://code.claude.com/docs/en/desktop-linux)).
  On GNOME with Wayland there are free tools that press the real buttons through the accessibility tree, and can do it in a second, hidden GNOME session ([Deskwright](https://pypi.org/project/deskwright/)). To be tried first in the test VM, and never with the person's session unwatched.

- [ ] **One sound, when the computer starts** (asked for and looked into on 2026-12-13; the author leaves it for when Willow is done). The goodbye sound goes: it is heard only when logging out. The welcome one plays on the login screen the first time it appears after turning the computer on, as Windows does, not at each login.
  - It can be done with no new permission: tried in the test VM, [facts.md](facts.md), "A sound on the login screen". A user unit with `ConditionGroup=gdm` and a mark in `/run`.
  - Proposed, to be confirmed before the spec: silent when the computer was left muted (read from `/var/lib/alsa/asound.state`); with automatic login it plays on entering, once per start too; cut short by a very quick login, left so. One sound for the whole computer, as the login screen cannot read a person's home: Seasons keeps one card (on or off, Kinobu's or a file, Listen) and changing it asks for the password (`pkexec`, as Iris does).
  - Work: the block `branding`, `sound` in `tools/launch.py`, a small root tool for Seasons, `SoundGroup` in `seasons.py`, `theme.py` (the two keys of `look.toml`), the texts in every language, the skill, README, `adopt.py` and `undo.py`. An update takes out the goodbye's unit and the old autostart entry. `kinobu rollback` must be able to read what it leaves.
  - To try by ear, on real computers: the speakers, HDMI (the first three seconds may be lost, as at login) and Bluetooth.

## Look

- [ ] Possible, not required: **Kinobu's own alert sounds** for GNOME's alerts (the agents' notices have theirs, [notices/spec.md](notices/spec.md)), drawn by `tools/login_sound.py` in the same family as the login sound, as a sound theme that inherits Ubuntu's (Yaru) so any sound not drawn keeps Ubuntu's; chosen in the same Seasons section.

- [ ] Later for your own themes, if they are missed: the terminal's own colours, a new palette in a theme, and the theme's own icons, cursor, fonts and wallpapers in the editor (decided on 2026-11-19 to leave them in Seasons' tabs, where they are the user's over any theme; `theme.toml` already takes them by hand).

## Willow, the voice assistant

The author considered Willow done on 2026-11-19; on 2026-11-26 they asked for the voice agent below. On 2026-11-23 they dropped comparing the powers and the two separate agent settings, and asked for the real check below.

- **Willow drives the full agent by voice** (proposed on 2026-11-26): on hold since 2026-12-13, with all its design in [willow/work.md](willow/work.md). What 0.6 takes from it is Willow's voice for the Claude Code that runs in a terminal (V of [willow/spec.md](willow/spec.md)).

- [ ] A whole conversation, and the real download of the models (about 450 MB): started on 2026-11-23 in a throwaway home and stopped by a cut in the internet (which led to the download fix). The check: a question spoken by the voice worker, transcribed by Handy, answered by Willow's agent and voiced by each engine. Run it again when the connection is good.

## Later

- **`kinobu-assets`: icon packs that only ship their source** (Fluent, WhiteSur, Tela and Colloid; out of the setup until then, decided on 2026-11-17). Their `install.sh` does not just copy a folder: it assembles each variant (WhiteSur's makes 84 copies, `sed` recolourings and links). Nobody publishes them ready-made in a form a setup can pin: not Ubuntu, Debian or Arch's official repositories, and gnome-look.org's download links expire. The plan, so that no third-party script ever runs on a user's computer:
  1. A public repository `galvezsh/kinobu-assets` (GPL-3.0, the packs' licence), with `packs.toml`: for each pack its upstream repository, the tag or commit, the SHA-256 of that source archive, the `install.sh` options and the variants to keep (for example Fluent `standard` with its `-dark` and `-light`, WhiteSur `-t default`, Tela `standard`, Colloid default).
  2. A GitHub Actions workflow (`.github/workflows/build.yml`, on manual dispatch and on a tag): on `ubuntu-latest`, for each pack it downloads `https://codeload.github.com/<repo>/tar.gz/<tag>`, checks its SHA-256 against `packs.toml` (stops on a mismatch), runs `bash install.sh -d "$OUT/<pack>" <options>` as a normal user with no network beyond that download, and packs the result reproducibly (`tar --sort=name --mtime=@0 --owner=0 --group=0 -cJf <pack>-<version>.tar.xz`).
  3. A GitHub release per build with the archives, a `SHA256SUMS` file, the upstream source archives themselves (GPL: the source goes with the binaries) and `SOURCES.md` (upstream URL, tag, commit, licence and authors of each pack). Each pack keeps its `COPYING` and `AUTHORS` inside its folder.
  4. In Kinobu, one line per pack (`name|URL of the release archive|SHA-256|folders it contains`), next to the other icon and cursor packs: the setup downloads, checks and unpacks into `$PREFIX/share/icons`; `kinobu update` replaces a pack when its line changes.
  5. Updating a pack: change its tag and SHA-256 in `packs.toml`, run the workflow, copy the new SHA-256 into Kinobu.
  6. Then: the Windows theme back on Fluent and the macOS theme on WhiteSur. The same repository can serve the themes' wallpapers.
- **More agents**, once Claude Code is complete and there is an account of each to test with (the author, 2026-12-12): Codex, then Antigravity CLI (installer, skill, note, subagent, hooks, the approval window and Willow in their headless modes). They were integrated in early 0.1 and taken out to finish one agent first; the facts found for them are in `specs/facts.md`.
- **The boot menu (GRUB)**: left alone for now (decided on 2026-11-18). A theme and showing Windows would touch the boot, with Secure Boot on; only with a test in a virtual machine first.
- **Version names.** From 1.0 on, each major version is named after a fruit (`Kinobu v1.0 (Yuzu)`).
- Willow: more languages, a private mode with a local model (not in 0.6: D9 of [willow/spec.md](willow/spec.md)), and interrupting it by voice while it speaks (it would hear itself without echo cancellation; the stop button, Esc and the shortcut do it today).
- A desktop notice when Ubuntu's automatic updates start in the background.
- [ ] Iris turns on the infrared light of the laptops that need it (`linux-enable-ir-emitter`, see facts.md), if someone finds one that does.
- [ ] **Passkeys with the face or the fingerprint**, as Windows Hello does on web pages (the author, 2026-12-12). Not possible yet: the Linux desktop has no standard way for browsers to ask for them. [Credentials for Linux](https://fosdem.org/2026/schedule/event/credentials-for-linux-bringing-passkeys-to-linux) (`credentialsd`, a portal) is working on it, unfinished in 2026. Look again when GNOME or Ubuntu ship it. Meanwhile: a phone (the QR code the browser shows), a security key or a password manager.
