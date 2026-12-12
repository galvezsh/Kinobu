# Ideas for later

Open ideas and checks carried over from 0.3.3's roadmap (the roadmap file is gone: work in progress
lives in a spec's `tasks.md`, the state in `CONTEXT.md`). An idea becomes work only with a spec
agreed with the author.

## For 0.5 (the author, 2026-12-12)

Each of these gets its own spec before any code; the notes here are where to start.

- [ ] **Echo tells when there is a new Kinobu** (moved here from the 0.4.0 release by the author, 2026-12-12; until it ships, whoever has 0.4.0 runs `kinobu update` by themselves to find out).
  - What the user sees: a notice, "Kinobu 0.5.0 is ready", with what to run (`kinobu update`); once per version, never again for the same one. A fourth switch in Echo, on by default; off means that nothing is asked.
  - How: GitHub is asked for the latest release at most once a day, through `selfupdate.latest()` (it warns on screen when it cannot ask: here it must stay silent). Nothing about the user or the computer is sent.
  - To decide: what asks. A systemd user timer (daily, `Persistent=true`, with a random delay) running a small tool, with the notice given by it, is the first candidate: GNOME's extension must not go to the network. Also whether the notice has a button that opens a terminal with the update.
  - Work: the tool and its wrapper in `run.py`, the timer in the block `own`, `NOTICES` in `echo.py`, the texts in every `files/i18n/*.json`, where the last version told is kept (`~/.local/state/kinobu/`), and README. Tests: newer, same and older version, no internet, switch off, told once.
- [ ] **The list of what Kinobu installed** (moved here with the one above; `kinobu remove` needs it, so it goes first). Today nothing tells a package Kinobu installed from one that was already there.
  - What is kept: for each thing a step adds, its kind (APT package, snap, vendor source and key, AI tool, extension, icon or cursor pack, file or folder), its name, the Kinobu version and the date. Only what was **not** there before: the check that runs before each `apply` already knows it.
  - Where: one file for the computer, root's, in `$PREFIX/share/kinobu/data/`, and one for each user in `~/.local/state/kinobu/`. Written right after each step, so a run cut in half leaves a true list.
  - Computers that come from 0.4.0: the list starts from the logs in `~/.local/state/kinobu/*.log`, which have every install command. What cannot be told for certain is marked so, and `kinobu remove` asks about it instead of removing it.
  - To decide: whether `kinobu plan` or a new command shows the list, and what happens when the user removes something by hand (it leaves the list at the next run).
  - Work: a small module in `system/`, called from the places that install (`blocks/common.py`, `apps.py`, `ai.py`, `look.py`, `desktop.py`, `voice.py`), core.md §2, and tests on whole runs (fresh, again, with an app that was there before).
- [ ] **The slow charger's notice, with a rule that works** (moved here by the author, 2026-12-12). In 0.4.0 Echo tells only when the battery goes down while plugged in or would need more than 5 hours from empty, 200 seconds after plugging in; a real phone charger of about 20 W fills a laptop's battery in less than that, so it never got a notice.
  - Estimate what the charger gives: what goes into the battery plus what the computer used just before plugging it in (UPower's `EnergyRate`, before and after). Tried on real charges with a phone's charger: right to within a few watts (the readings, in `CONTEXT.md`).
  - Tell about two minutes after plugging it in, when the three are true: the estimate is under 35 W (the author: 35 to 45; 35 leaves room for the error of a 45 W one), the battery is under 80 % (near full, a good charger gives little too), and it would need more than 2 hours from empty (a small battery takes little from any charger). A battery that goes down while plugged in is told as today.
  - To check first: that it stays quiet with a charger of 65 W or more. There are no readings of one.
  - The charger's own data (`ucsi-source-psy-*`, facts.md) would be better, at once and at any battery level, where Linux has it. It needs a computer that reports it to be tried.
  - Work: `charger()` in `rules.js`, the reading before plugging in and the times in `notices.js`, `test_extension.py`, `tests/vm/upower.py`, the texts if they change, and I3 in daily-use/spec.md.
- [ ] **`kinobu rollback`**: back to the version before, when an update goes wrong. The previous version already stays in `versions/` (core.md §8): point `current` at it and run its `update --continued`. To decide: what a newer version added and the older one does not know (it stays, or the newer one takes it out first). It does not bring back older Ubuntu packages, and says so.
- [ ] **`kinobu remove`**: for whoever is not convinced, back to a clean GNOME with one command instead of the README's table "Undoing things". It shows first what it will take out and what stays, and asks. To decide: the programs chosen in the menus (kept unless the user ticks them), the user's own themes and wallpapers, and whether one user or the whole computer. It needs to know:
  - The GNOME settings from before the first install: kept for good since 0.4.0 (the oldest `dconf-*.ini` in `~/.local/state/kinobu`; `backup_settings`).
  - What Kinobu itself installed, apart from what was there before: the list above.
- [ ] **Willow with more responsibility over the computer.** Today its talk runs on Haiku at low effort (`POWERS` in `willow.py`; Sonnet at medium with "strong") and the only thing that changes the computer is `kinobu-do`, a short list of small actions. The author finds that it does little. Two paths that fit together: more actions in `kinobu-do` and a stronger model when the request needs it, and "Willow drives the full agent by voice", below. To decide in the spec: what it may do alone, what waits for a yes, and what it never does.
- [ ] **DaVinci Resolve in the software menu** (Media creation). There is no easy way on Linux: not in APT, snap or the store; the maker gives a `.run` installer made for Rocky Linux. The idea: choose it in the menu, and Kinobu does all it can. What others report for Ubuntu 24.04 and 25.10 (read on 2026-12-12, not tried; nothing found for 26.04):
  - The installer asks for packages by names Ubuntu has changed (`libapr1t64`, `libaprutil1t64`, `libasound2t64`, `libglib2.0-0t64`); people skip its check with `SKIP_PACKAGE_CHECK=1` after installing them, and move its own old GLib out of `/opt/resolve/libs` so that it starts.
  - `makeresolvedeb` turns the `.run` into a `.deb`, which APT can remove cleanly: System76 documents that way.
  - It wants a graphics card of its own with its maker's driver (OpenCL 1.2 or CUDA) and plenty of memory: check the computer first and say so before downloading gigabytes.
  - To find out before the spec, from Blackmagic itself: whether the download can be automated or asks for the user's details in a form (then the user downloads it and Kinobu takes it from there), what its licence allows, how to check the file, today's requirements, whether it works on Wayland, and which video formats the free version opens on Linux.
  - Tried on a real computer with such a card: the test VM has none.

## Look

- [ ] Possible, not required: **Kinobu's own alert and notice sounds** (a task finished, waiting, a permission, errors, other GNOME alerts), drawn by `tools/login_sound.py` in the same family as the login sound, as a sound theme that inherits Ubuntu's (Yaru) so any sound not drawn keeps Ubuntu's; chosen in the same Seasons section.

- [ ] Later for your own themes, if they are missed: the terminal's own colours, a new palette in a theme, and the theme's own icons, cursor, fonts and wallpapers in the editor (decided on 2026-11-19 to leave them in Seasons' tabs, where they are the user's over any theme; `theme.toml` already takes them by hand).

## Willow, the voice assistant

The author considered Willow done on 2026-11-19; on 2026-11-26 they asked for the voice agent below. On 2026-11-23 they dropped comparing the powers and the two separate agent settings, and asked for the real check below.

- [ ] **Willow drives the full agent by voice** (proposed on 2026-11-26). Today a delegated task opens a terminal with `claude "task"` and the voice stops there. Instead, Willow starts a full Claude Code without a window (`claude -p` with stream-json in and out, the same as its own talk, in the project's folder and with the user's settings, so `CLAUDE.md`, `kinobu-dev` and the hooks load) and stays its voice:
  - The agent's instructions (`--append-system-prompt`): end each turn with `[[say: …]]`, one or two sentences read aloud, and ask one question at a time with `[[ask: …]]`. Code, diffs and commands are never read: a progress card in the window shows them (editing files, running tests).
  - The user's answer goes straight to the agent when it asked something; otherwise Willow answers it or passes it on. The talk stays on the cheap model; only the real work uses the full one.
  - Specs by voice: the agent's questions, the spec read in summary (what it will and will not do), the user's yes, then one notice per finished task.
  - The session is kept: "Open in terminal" resumes it (`claude --resume`); closing Willow during a task asks whether to stop it or carry on in the terminal.
  - First a spike, before touching Willow: the full agent headless with the user's settings, Gate answering its permissions there (the `PermissionRequest` hook, otherwise `--permission-prompts host` or `--permission-prompt-tool` passing them to Gate), and the resume in a terminal. Kinobu never changes the agent's permissions.
  - To decide: actions approved with a click in Gate (recommended: safer and already tested) or by voice.
  - Then: a `Worker` class next to `Agent` and `Background` in `src/kinobu/apps/willow.py`, tests for the marks, the agent's arguments and the routing, and the docs.

- [ ] A whole conversation, and the real download of the models (about 450 MB): started on 2026-11-23 in a throwaway home and stopped by a cut in the internet (which led to the download fix). The check: a question spoken by the voice worker, transcribed by Handy, answered by Willow's agent and voiced by each engine. Run it again when the connection is good.

## Later

- **Backups of the user's files**: Kinobu saves the GNOME settings, not the documents. Déjà Dup is in Ubuntu's repositories: offer it in the software menu and in the welcome tour. Not decided.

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
- Willow: more languages, a private mode with a local model, and interrupting it by voice while it speaks (it would hear itself without echo cancellation; the stop button, Esc and the shortcut do it today).
- A desktop notice when Ubuntu's automatic updates start in the background.
