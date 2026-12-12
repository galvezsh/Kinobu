# Kinobu rebuild — tasks
In order. Tick a task only when `tests/run` passes with it. Each task ends with a signed commit
on the branch `rebuild` (merged into `dev` on 2026-12-12) and CONTEXT.md rewritten. Reference for behaviour:
`git show 49cf62a:<path>` (the Bash 0.3.3 code). Read core.md §10 rules before writing code.

- [x] T0 Specs (this folder) committed.
- [x] T1 Skeleton: `kinobu` launcher, `src/kinobu/{__init__,__main__,cli,errors,paths}.py`,
      `ui/term.py`, `engine/{step,runner}.py`, `system/` facade with `proc`, `files`, `net`,
      `dconf`, `hw`; `tests/unit/fake.py`; `tests/run`; pyproject.toml (ruff settings only).
      `kinobu help|version|check` work against the real computer (read-only).
- [x] T2 `ui/checklist.py` + `catalogue.py` + the software menus; `plan` end to end on the fake.
- [x] T3 Block `kinobu`: versions dir, `current`, wrappers, `run.py` dispatcher, login entry,
      0.3.3 leftovers cleanup; downgrade guard; lock.
- [x] T4 Blocks `apt` and `apps` (keys with fingerprints, Handy digest, GraalVM checksum,
      Chrome decision, reboot-required) + update form.
- [x] T5 Blocks `ai` and `voice` (no Qwen; leftovers; voice.json fallback).
- [x] T6 Blocks `drivers`, `services`, `shell` (+ update form).
- [x] T7 Blocks `desktop` (per-extension optional steps), `look`, `branding` (login screen
      tool + units + fail-safe, boot splash tool, session sounds).
- [x] T8 Blocks `shortcuts` and `context`; `tools/notify.py`; finish + summary.
- [x] T9 Apps into the package: move `files/apps/*.py` and `files/agents/kinobu-notice.py` to
      `src/kinobu/apps/`, replace every `@MARK@` with `kinobu.paths`; `tools/launch.py` and
      `tools/do.py` from the Bash helpers; Willow without Qwen/llama.cpp.
- [x] T10 `selfupdate.py` + `tools/release.py` (archive, SHA256SUMS; signature when the key
      exists). `kinobu rollback` left for later (optional; the previous version stays in
      `versions/`, so it can be added without a migration).
- [x] T11 Whole runs on a simulated Ubuntu (testing.md §3); `kinobu.sh`, `lib/`, the Bash tests
      and stubs removed; README.md and a short AGENTS.md; `docs/facts.md` and `docs/themes.md`
      moved to `specs/`, the roadmap's open ideas to `specs/ideas.md`; CHANGELOG.md, ROADMAP.md,
      GUIDE.md and docs/ removed; skills, welcome texts and specs updated for the new commands.
- [x] T12 Test VM (testing.md §5): create, snapshots, runs 1–6; fixes from them.
      - [x] VM created unattended, snapshots `clean` and `installed`.
      - [x] Run 1: install, restart, `kinobu plan` (it now tells the every-run steps apart).
      - [x] Run 2: 0.3.3 → `kinobu update`: the theme, the picks, the dock, the user's own shortcut,
            `.bashrc` and Claude Code's settings kept, the leftovers gone; after a restart `kinobu plan`
            finds nothing. It also found the crash of open GTK 3 apps (facts.md), fixed.
      - [x] Run 3: a second user: `kinobu user` opens at their first login, 2 minutes, no password.
      - [x] Run 4: desktop in English: 36 minutes, voices and texts in English, no failed services after a
            restart; a second run takes 12 s.
      - [x] Run 5: the network cut for 100 s while Willow's voices come down, and apt and dpkg killed while
            they unpack: both runs end in Done and leave `dpkg --audit` empty (`Apt.repair`).
      - [x] Run 6: the login screen's fail-safe.
- [x] T13 The owner's bugs and wishes from daily use of 0.3.3: [../daily-use/spec.md](../daily-use/spec.md),
      to be done after T12 and before the release.
- [ ] T14 Release checklist for the owner (the agent prepares, the owner does each step). **No release before 1.0** (the
      author, 2026-12-12): until then the work is on `dev`, and what follows waits, with 1.0.0 for 0.4.0:
      0. Decided (2026-12-12): the list of what Kinobu installed goes in 0.5 and Echo's notice of a new version with 1.0
         (../ideas.md). The slow charger's notice is taken out; a charger that is not enough is still told.
      1. The release key (optional, recommended): a signing-only GPG key for releases; its
         public part exported to `files/release-key.asc` and committed. From the version that
         ships it on, every later release must carry `SHA256SUMS.asc` or updates stop.
      2. `bash tests/run` green; the VM runs of testing.md §5 reviewed.
      3. [x] `rebuild` merged into `dev`, signed (2026-12-12). `dev` into `main` when published.
      4. Tag `v0.4.0` (signed), then `python3 tools/release.py [--sign]` and the
         `gh release create v0.4.0 …` line it prints, with release notes written on GitHub.
      5. The owner's computer goes from 0.3.3 to 0.4.0 before the release, from the checkout (`./kinobu plan`,
         `./kinobu update`); from then on `kinobu update` alone. The first update that comes from GitHub
         (0.4.0 to the next) is tried in the test VM first.
- [ ] T15 After 0.4.0 (the author, 2026-12-12): once the owner's computers are on 0.4.0, take out
      everything that only serves the step from 0.3.3, with its tests:
      - `blocks/finish.py`: `OLD_SYSTEM`, `OLD_APT_HOOK`, `leftovers` and their step.
      - `blocks/context.py`: `OLD_NAMES`, `old_names`, `old_names_step`.
      - `blocks/voice.py`: `QWEN_LEFTOVERS`, `qwen_leftovers`, `leftovers_step`, the `qwen` case of the engine.
      - `blocks/look.py`: `ACCENT_LEFTOVER`, `accent_leftover`, `drop_accent_leftover` and their step.
      - `cli.py`: `--manual` and the old options in `ALIASES` (keep `--help` and `--version`).
      - README: the paragraph "Already on 0.3.3?". `grep -rn "0\.3\.3" src files README.md` finds the rest.
      - In its place, one check: a computer whose `SYSTEM_DIR/version` is older than 0.4.0 is told to install
        0.4.0 first, and nothing is changed.
