# Clean-up — tasks

In order; each one leaves `bash tests/run` green. Read [spec.md](spec.md) first. No `plan.md`: nothing new is built but AC1's check.

- [ ] T1: The version is 0.5.0, and a computer older than 0.4.0 is stopped (AC1, AC2, AC3)
  - Files: `src/kinobu/__init__.py`, `errors.py`, `cli.py`, `README.md` (the version line), `tests/unit/test_core.py`
  - Does: `VERSION = "0.5.0"`; `UPDATES_FROM = "0.4.0"  # the oldest version this one can update`; `E_TOO_OLD = "E-TOO-OLD"`.
    `cli.check_not_too_old(system: System, paths: Paths) -> None`: no `paths.system_version` file → returns; `version_tuple(text) < version_tuple(UPDATES_FROM)`
    (an unreadable text gives `()`, which is smaller) → `KinobuError(E_TOO_OLD, f"This computer has Kinobu {found}, and this version can only update {UPDATES_FROM} and later.",
    hint)`, where `found` is the text of the file ("of an unknown version" when it is not a version) and the hint is `"install Kinobu 0.4.0 first
    (https://github.com/{REPOSITORY}/archive/refs/tags/v0.4.0.tar.gz: unpack it and run ./kinobu update in its folder), then run this again"`.
    Called in `run_command` for every command but `check`, right after `installed` is known and before the banner.
  - Check: `test_core.py`: version files `0.2.0`, `nonsense`, `0.4.0`, `0.5.0` and none, for `install`, `update`, `user`, `plan` and `check` → the error only for the first two and never for `check`;
    no command was run as root.
- [ ] T2: Kinobu's own errors end in one line (AC7)
  - Files: `cli.py`, `tests/unit/test_core.py`
  - Does: in `main`, `except KinobuError as e` around `run_command`: `ui.write(f"\n  ✖ {e.message}" + (f"\n    {e.hint}" if e.hint else "") + "\n")`, returns `EXIT_ERROR`. The same function
    prints the usage error of `parse` (exit code 2 stays). `apply()` keeps its own `ui.failure`, which shows the log.
  - Check: `run_command` raising `KinobuError(E_NOT_INSTALLED, …)` → code 1, the message once, no "Traceback".
- [ ] T3: The leftovers of 0.3.3 go from the blocks (AC4, AC5)
  - Files: `blocks/finish.py`, `blocks/context.py`, `blocks/voice.py`, `blocks/look.py`, `blocks/shell.py`, `blocks/common.py`, their tests
  - Does: deletes
    - `finish.py`: `OLD_SYSTEM`, `OLD_APT_HOOK`, `leftovers`, the heading "Leftovers of earlier…" and the step `finish.leftovers`; the docstring.
    - `context.py`: `OLD_NAMES`, `old_names`, `old_names_step` and its `yield`.
    - `voice.py`: `QWEN_LEFTOVERS`, `qwen_leftovers`, `leftovers_step` and its `yield`; `config_change` becomes `{"engine": "kokoro", **data}` (an engine that is there is kept) and its texts no longer name Qwen.
    - `look.py`: `ACCENT_LEFTOVER`, `accent_leftover`, `drop_accent_leftover`, the step `look.accent-leftover`.
    - `common.py`: `removed()` (nobody calls it) and "as 0.3.3 wrote them"; `shell.py`: "(0.3.3's block "user")".
    - Tests: `TestVoice.test_qwen_config_and_files` (in its place, `test_config_kept`: a config with `"engine": "piper"` stays, an empty one gets `kokoro`), `TestContext.test_old_names_removed`
      and `test_own_old_names_kept`.
  - Check: `bash tests/run`; `test_install_then_again_changes_nothing` still shows 0 changes the second time.
- [ ] T4: The old options and the old look formats go (AC5, AC6)
  - Files: `cli.py`, `apps/theme.py`, `apps/seasons.py`, `tests/unit/test_core.py`, `test_apps.py`, `test_desktop.py`, `tests/desktop/themes-apply.sh`
  - Does:
    - `cli.py`: `ALIASES = {"-v": "version", "--version": "version", "-h": "help", "--help": "help"}`; the `--manual` case goes; docstrings ("0.3.3" in `version_tuple`'s example becomes "0.4.0").
    - `theme.py`: in `normalise`, the branch for themes without `palettes` (it becomes: `palettes = theme.get("palettes")`, not a dict → `{}`; `validate` already says what is wrong with such a theme);
      `MOVED` and `moved`; in `read_look`, `look["mode"]` and the `variant` case; `current()` gives `(theme, palette)`; its callers (`apply`, `pick`, `own_wallpapers`, `delete_theme`, `main`'s `list`,
      `current`, `refresh`) stop passing a mode that came from the file; `--variant` of `set`. `apply(theme_id, palette, mode)` keeps `mode`: it is `kinobu-theme set --mode`.
    - `seasons.py` (lines 1390–1400): the `moved` case goes; `engine.resolve(theme, None, None, look["palette"] if …)`.
    - Tests: `test_commands_and_legacy_options` becomes `test_commands` (the four options left, and `--install` refused), `test_manual_is_gone` goes; `test_no_qwen` and `test_no_qwen_texts` go; in
      `test_apps.py` line 612 and `test_core.py` line 199, "0.3.3" becomes "0.4.0" and "an older version"; in `themes-apply.sh` the lines of `look-dracula.toml`, `look-kept.toml`, `dracula-moved` and `old-look`,
      and their two asserts in `test_desktop.py`.
  - Check: `bash tests/run`; `bash tests/desktop/shots.sh` with Seasons' scene → the window opens with the theme in use marked.
- [ ] T5: yelp is hidden, and ModemManager is left alone (AC8, AC9)
  - Files: `blocks/apps.py`, `blocks/services.py`, `blocks/shortcuts.py`, `files/apps/` (a new launcher), `tests/unit/test_blocks.py`
  - Does: `APT_REMOVE` goes; `unneeded(c) -> list[str]` gives only what is purged. A `system_file` with the same file name as yelp's own launcher (read it in the VM `clean`: `dpkg -L yelp`) in `paths.applications`, which GNOME reads before `/usr/share`, with `NoDisplay=true`
    and `Hidden` absent, so that other apps can still open their help. In `services.py`, the ModemManager part and `has_modem` go.
  - Check: a fresh install in the simulated Ubuntu leaves `yelp` installed and `ModemManager.service` `enabled`; in the VM, Help is not in the app grid and `yelp` opens from a terminal.
- [ ] T6: The test VM and the documents
  - Files: `tests/vm/vm.sh`, `specs/rebuild/{core,blocks,testing,tasks}.md`, `README.md`, `AGENTS.md`, `CONTEXT.md`
  - Does:
    - `vm.sh`: `push-dev` goes. `push [REF]`: without REF, the working tree as today; with REF, that commit, with `git archive`. With `KINOBU_VM_VERSION=X.Y.Z`, the `VERSION` line of the copy is rewritten
      (the tests of specs/rollback need two versions).
    - `core.md` §1 ("legacy option aliases"), §2 (the sentence about 0.3.3's copies), §5 (AC1's check in the order of the run); `blocks.md`: step 5 of "Kinobu itself", the voice's and the context's 0.3.3 parts, the accent leftover, yelp;
      `testing.md` §2 (the cli line, qwen), §5 (`push-dev`, the snapshot `v033` and run 2, which becomes "`v040` → this version's update").
    - `rebuild/spec.md`: one line under its status, "What only served the step from 0.3.3 (AC17, D4) was taken out in 0.5.0: ../cleanup/". Its text is the record of that work and stays.
    - `README.md`: the warning (a version in development), "also from 0.3.3" → "a Kinobu older than 0.4.0 goes to 0.4.0 first"; `AGENTS.md` §1: 0.4.0's paragraph says where the design is, without the rebuild's story.
    - T15 of `rebuild/tasks.md`: `[x]`, "done in ../cleanup/".
  - Check: AC5's `grep`.
- [ ] T7: The whole step, in the test VM (AC1, AC4)
  - Does: from the snapshot `v040`: `vm.sh push`, `vm.sh session 'kinobu/kinobu update'`, then `kinobu plan`. Then, in the VM, `echo 0.2.0 | sudo tee /usr/local/share/kinobu/version` and `kinobu update`.
  - Check: no warnings; `plan` says "Everything is up to date"; `kinobu-theme current` is the same before and after; the last run ends with AC1's text and code 1.
