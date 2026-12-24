# Games: the tasks
In order; each leaves the tests green. What and why: [spec.md](spec.md). How: [plan.md](plan.md).

- [ ] T1: The second source of Valve's keys (AC8)
  - Does: the two fingerprints of plan.md are looked for in a place that is not `repo.steampowered.com` (Debian's or Arch's packaging of Steam, Valve's repositories in GitHub). Not found: said to the author, who decides whether that server alone is enough.
  - Check: facts.md has both, with where and when.
- [ ] T2: APT allows and stops allowing 32-bit packages, and the list knows it (AC2, AC4, AC12, AC14) `[high]`
  - Files: `system/apt.py`, `system/ledger.py`, `adopt.py`, `undo.py`, `listing.py`, `tests/unit/fake.py`, `world.py`
  - Does: `architectures`, `allow`, `disallow`, `wanted32`; the kind `arch`. A list rebuilt from the computer writes it down with `sure=False`, and then `kinobu remove` leaves it.
  - Like: the kind `group`
  - Check: unit tests: allowed before Kinobu → it stays after a removal; allowed by Kinobu → it goes, but not with a 32-bit package there; a run cut between the note and the command leaves the list right.
- [ ] T3: The menu "Gaming" and Steam (AC1, AC2, AC3, AC8, AC10, AC11)
  - Files: `catalogue.py`, `files/apt/steam-stable.list`, `blocks/apps.py`, `tests/unit/test_blocks.py`
  - Does: the menu, `steam`, its `Repo`, `i386_step`, `there_in_another_way`.
  - Like: `spotify` in `REPOS`
  - Check: a whole run in `world.py` with it ticked, again (nothing to do), with none (no `dpkg --add-architecture`), and with each of the other three Steams there; a line in `TestTakenOut`.
- [ ] T4: The 32-bit half of the driver (AC5, AC6, AC7)
  - Files: `blocks/gaming.py`, `blocks/__init__.py`, `tests/unit/test_blocks.py`
  - Check: unit tests with no NVIDIA, with one put in that same run, and with the branch changed between two updates.
- [ ] T5: For real in the test VM (AC1 to AC14 but AC5 to AC7 with a card) `[high]`
  - Does: from `clean`, an install with Steam ticked; Steam opened: no password, no terminal; `kinobu plan` with nothing to do; an update; `kinobu rollback` to 0.7.0 and back; `kinobu remove`, with the comparison of the whole computer.
  - Check: each one in the notes of the trial, and what `steamdeps` said.
- [ ] T6: With an NVIDIA card (AC5, AC6), by the author, with an agent that only reads
  - Does: on the branch that the computer has: `kinobu install` with Steam ticked, a free game of 64 bits and one of 32 (Steam's own store says which), each with Proton and without. Then the branch changed with Ubuntu's own "Additional Drivers", a restart, `kinobu update`, and both games again.
  - Check: `vulkaninfo` names the card; `dpkg -l 'libnvidia-gl-*'` has the same version for `amd64` and `i386`; the two games open.
- [ ] T7: The documents
  - Files: `README.md`, `AGENTS.md` (layout, the kind `arch`), `specs/facts.md`, `specs/trust.md` (Valve's source), `specs/rebuild/blocks.md`, `files/skills/kinobu-system/software.md`
  - Check: `bash tests/run`.
