# Kinobu rebuild — tasks
In order. Tick a task only when `tests/run` passes with it. Each task ends with a signed commit
on the local branch `rebuild` (never pushed) and CONTEXT.md rewritten. Reference for behaviour:
`git show dev:<path>` (the Bash 0.3.3 code). Read core.md §10 rules before writing code.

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
- [ ] T11 Integration tests (testing.md §3); remove `kinobu.sh`, `lib/`, `tests/run.sh`, the
      Bash helpers; docs: README.md, AGENTS.md (short), move `docs/facts.md` and
      `docs/themes.md` to `specs/`, delete CHANGELOG.md, ROADMAP.md, GUIDE.md, docs/;
      skills (`files/skills/kinobu/*.md`) updated for the new commands and paths.
- [ ] T12 Test VM (testing.md §5): create, snapshots, runs 1–6; fixes from them.
- [ ] T13 After the rebuild: ask the owner for the bugs found in daily use of 0.3.3 (CONTEXT.md).
- [ ] T14 Release checklist for the owner: release key, version 0.4.0, GitHub release, merge.
