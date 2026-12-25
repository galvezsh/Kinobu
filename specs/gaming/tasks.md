# Games: the tasks
In order; each leaves the tests green. What and why: [spec.md](spec.md). How: [plan.md](plan.md).
T5 goes before T6: nothing of this is put on the author's computer before the test VM has had it whole, with its way back.

- [x] T0: The folder of `workspace-wallpapers` goes (left off by 0.7.1 for a rollback: [../wallpapers/plan.md](../wallpapers/plan.md), §7)
  - Does: only once each of the author's computers says 0.8.0. A step of `own`, with the folder, its line in the list and its setting, unless the person has it on; what 0.7.1 does to come from and to go back to an older one goes too, with the two steps of 0.8.0 for who comes from the four apps (`own.before-grove`, `own.grove-place`), and `UPDATES_FROM` and `ROLLBACK_FROM` become 0.8.0. `LAST_0_7` (`__init__.py`, `cli.py`) becomes the last commit of 0.8.0, one that is in GitHub: an older computer is sent to it.
  - The test VM may be on another computer, or not made yet: `tests/vm/vm.sh create`, `push` with that last commit of 0.8.0, `kinobu install` in its session, `snap v080` (testing.md, §5; Kinobu's install alone takes half an hour).
  - Check: from a `v080` of the test VM: an update, a rollback to 0.8.0 and the update again; with it on, it stays.
  - Seen (2026-12-25), with what a computer that comes from 0.7 has, made up on a new 0.8.0: the folder, its setting and the four names go in the update, a rollback does not bring them, and with the extension on it stays. `kinobu plan` clean each time.
- [x] T1: The second source of Valve's keys (AC8)
  - Does: the two fingerprints of plan.md are looked for in a place that is not `repo.steampowered.com` (Debian's or Arch's packaging of Steam, Valve's repositories in GitHub). Not found: said to the author, who decides whether that server alone is enough.
  - Check: facts.md has both, with where and when.
  - Found (2026-12-25): the old one in Arch's packaging; the new one by a chain that begins in Arch's copy of the old one (facts.md, "Steam's own source"). Both are pinned.
- [x] T2: APT allows and stops allowing 32-bit packages, and the list knows it (AC2, AC4, AC12, AC14) `[high]`
  - Files: `system/apt.py`, `system/ledger.py`, `adopt.py`, `undo.py`, `listing.py`, `tests/unit/fake.py`, `world.py`
  - Does: `architectures`, `allow`, `disallow`, `wanted32`; the kind `arch`. A list rebuilt from the computer writes it down with `sure=False`, and then `kinobu remove` leaves it.
  - Like: the kind `group`
  - Check: unit tests: allowed before Kinobu → it stays after a removal; allowed by Kinobu → it goes, but not with a 32-bit package there; a run cut between the note and the command leaves the list right.
- [x] T3: The menu "Gaming" and Steam (AC1, AC2, AC3, AC8, AC10, AC11)
  - Files: `catalogue.py`, `files/apt/steam-stable.list`, `blocks/apps.py`, `tests/unit/test_blocks.py`
  - Does: the menu, `steam`, its `Repo`, `i386_step`, `there_in_another_way`.
  - Like: `spotify` in `REPOS`
  - Check: a whole run in `world.py` with it ticked, again (nothing to do), with none (no `dpkg --add-architecture`), and with each of the other three Steams there; a line in `TestTakenOut`.
- [x] T4: The 32-bit half of the driver (AC5, AC6, AC7)
  - Files: `blocks/gaming.py`, `blocks/__init__.py`, `tests/unit/test_blocks.py`
  - Check: unit tests with no NVIDIA, with one put in that same run, and with the branch changed between two updates.
- [x] T5: For real in the test VM (AC1 to AC14 but AC5 to AC7 with a card) `[high]`
  - Does: from `clean`, an install with Steam ticked; Steam opened: no password, no terminal; `kinobu plan` with nothing to do; an update; `kinobu rollback` to 0.8.0 and back; `kinobu remove`, with the comparison of the whole computer.
  - Check: each one in the notes of the trial, and what `steamdeps` said.
  - Seen (2026-12-25): the install with no warning and `kinobu plan` clean after it (AC1, AC2, AC4, AC7, AC8; `dpkg -V` finds the source and the key as the package has them); Steam opened as far as its own sign-in, with
    neither a password nor a terminal, and `steamdeps` with nothing to ask for (AC9). Taken out by hand, no update brings it back (AC3). A Flatpak and Ubuntu's package, left as they are (AC10; the snap only in the unit tests).
    Valve's server down: a warning, the rest goes on, and the next install puts it (AC11). A removal with everything ticked: nothing of 32 bits left, not even allowed, and a game in the home is still there (AC12, AC13). A rollback to 0.8.0 and back (AC14).
  - With NVIDIA's packages and no card (AC5, AC6): 595, then 620, then 595 again: each update brings the half of the one that there is, of the same version, and `steamdeps`, told that there is a card, stops asking for it.
  - Four faults found and mended: the 32-bit packages that APT keeps for nobody (`Apt.of_nobody`), those that 0.8.0 took for taken out (`adopt.seen_again`), Ubuntu's `steam-libs-i386` put alone (`packages_step`), and the half of a driver that goes and comes back (`gaming.of_the_driver`, in T4).
- [x] T6: With an NVIDIA card (AC5, AC6), by the author, with an agent that only reads
  - Does: on the branch that the computer has: `kinobu install` with Steam ticked, a free game of 64 bits and one of 32 (Steam's own store says which), each with Proton and without. Then the branch changed with Ubuntu's own "Additional Drivers", a restart, `kinobu update`, and both games again.
  - Check: `vulkaninfo` names the card; `dpkg -l 'libnvidia-gl-*'` has the same version for `amd64` and `i386`; the two games open.
  - Seen (2026-12-25, NVIDIA's 595): the same version for `amd64` and `i386`, `vulkaninfo` names the card, Steam opens and asks for nothing, and a large game of 64 bits with Proton is installed and played on that card with no fault in the journal. It is slower than on Windows and takes far more memory: neither is Kinobu's (facts.md, "Playing on a real NVIDIA card").
  - **Not tried on a real card**, and closed so by the author: a game of 32 bits, one without Proton, and the change to another branch (AC6), whose packages the test VM did change both ways (595, 620, 595).
- [x] T7: The documents
  - Files: `README.md`, `AGENTS.md` (layout, the kind `arch`), `specs/facts.md`, `specs/trust.md` (Valve's source), `specs/rebuild/blocks.md`, `files/skills/kinobu-system/software.md`
  - Check: `bash tests/run`.
- [x] T8: XTerm out of sight (AC15)
  - Files: `blocks/gaming.py` (`hidden`, `to_hide`, `hide`; the step `gaming.terminal`), `adopt.py`, `TestSteamsTerminal`
  - Seen (2026-12-25): GNOME's own library (`Gio.DesktopAppInfo.should_show`) says no to both with the files of Kinobu before those of the package, and still opens them. Not tried in the test VM.
