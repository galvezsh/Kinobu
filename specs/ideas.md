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
Its spec is there, in `specs/willow/`, and so is the state of these points (AGENTS.md §2, "Two branches").

The big step of Willow: much more able, and with the possibility of running the AI on the computer itself (a local model, also under "Later"). With its own spec before any code.

- [ ] **Willow with more responsibility over the computer.** Today its talk runs on Haiku at low effort (`POWERS` in `willow.py`; Sonnet at medium with "strong") and the only thing that changes the computer is `kinobu-do`, a short list of small actions. The author finds that it does little. Two paths that fit together: more actions in `kinobu-do` and a stronger model when the request needs it, and "Willow drives the full agent by voice", below. To decide in the spec: what it may do alone, what waits for a yes, and what it never does.

## Look

- [ ] Possible, not required: **Kinobu's own alert sounds** for GNOME's alerts (the agents' notices have theirs, [notices/spec.md](notices/spec.md)), drawn by `tools/login_sound.py` in the same family as the login sound, as a sound theme that inherits Ubuntu's (Yaru) so any sound not drawn keeps Ubuntu's; chosen in the same Seasons section.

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
- Willow: more languages, a private mode with a local model (now wanted for 0.6, above), and interrupting it by voice while it speaks (it would hear itself without echo cancellation; the stop button, Esc and the shortcut do it today).
- A desktop notice when Ubuntu's automatic updates start in the background.
- [ ] Iris turns on the infrared light of the laptops that need it (`linux-enable-ir-emitter`, see facts.md), if someone finds one that does.
- [ ] **Passkeys with the face or the fingerprint**, as Windows Hello does on web pages (the author, 2026-12-12). Not possible yet: the Linux desktop has no standard way for browsers to ask for them. [Credentials for Linux](https://fosdem.org/2026/schedule/event/credentials-for-linux-bringing-passkeys-to-linux) (`credentialsd`, a portal) is working on it, unfinished in 2026. Look again when GNOME or Ubuntu ship it. Meanwhile: a phone (the QR code the browser shows), a security key or a password manager.
