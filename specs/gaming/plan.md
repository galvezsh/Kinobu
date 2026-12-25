# Games: how
What and why: [spec.md](spec.md). The rules of [AGENTS.md](../../AGENTS.md) hold: blocks go through `ctx.sys`, and what changes the computer is written down before it is done.

What was checked before writing it is in [facts.md](../facts.md), "Steam's own source" and "What games need".

## Pieces
| File | What changes |
|---|---|
| `catalogue.py` | `MENUS` gets `"gaming"` at its end; its title ("Gaming") and its text; `Software` for `steam` (`apt:steam-launcher steam-libs-i386:i386`), not ticked; the `Repo` of Steam |
| `files/apt/steam-stable.list` | Byte for byte the file of Valve's package, so that dpkg finds its own and there is one source and not two |
| `system/apt.py` | `architectures() -> set[str]` (`dpkg --print-foreign-architectures`, with `proc.ask`), `allow(arch)` and `disallow(arch)` (`dpkg --add-architecture`, `--remove-architecture`); `there_for(arch) -> set[str]`: the packages there of it. `all_there()` names them too, as `libgl1:i386`: without them the list would have taken them for taken out by the person |
| `system/ledger.py`, `adopt.py`, `undo.py`, `listing.py` | The kind `arch` (system part, name `i386`): written before the command, only when it was not allowed, with `steam` as its program (it goes with it, and a rollback passes over it); it `stays` while there is a package of 32 bits that somebody may need; its `undo` is `disallow`, which takes out first the ones that APT keeps for nobody (`of_nobody`) |
| `blocks/apps.py` | `i386_step`, before the sources; `steam_elsewhere`: how Steam is there in another way |
| `blocks/gaming.py` | New block, after `drivers`, in `INSTALL` and `UPDATE`: the 32-bit half of the driver |
| `blocks/remove.py` | The step that puts `arch` back, after the packages |

## How it goes
- **`i386_step`** (`apps.i386`): only with `steam` in `ctx.chosen` (install). Allowed already: nothing. It goes before `apps.upgrade`, which asks for the lists again.
- **Steam in another way** (AC10): `ctx.sys.snap_installed("steam")`; `steam-installer` installed; the folder `com.valvesoftware.Steam` in `/var/lib/flatpak/app` or `~/.local/share/flatpak/app`. Then neither its source nor its packages: a `Note` that says which one there is and that it stays.
- **Block `gaming`**: only with `steam-launcher` installed, and `i386` allowed. It asks for `mesa-vulkan-drivers:i386`, `libgl1-mesa-dri:i386` and `libgl1:i386`, and one `libnvidia-gl-<branch>:i386` for each `libnvidia-gl-<branch>` that is installed (`^libnvidia-gl-(\d+(?:-server)?)$` over `apt.all_there()`). With `packages_step`, optional, `program="steam"`.
  In an update it is what brings the new branch's (AC6). If the two versions do not match yet in Ubuntu's archive, APT cannot do it: a warning, and the next update tries again.
- **What stays out** (AC3): the packages go by `ctx.left_out("apt", …)`, as everywhere, but for the 32-bit half of NVIDIA's driver: APT takes it out by itself
  with each change of branch, so that it is gone does not say that the person did it, and going 595 → 620 → 595 between two updates would have left it out for
  ever (`gaming.of_the_driver`, `adopt.open_list`). Who takes it out by hand and keeps Steam has it again with the next update: without it the games do not open.
- **Going back to 0.8.0**: the kind `arch` is not one that it knows, so it keeps it and does nothing with it. The menu's new key is one that it does not read. It does not see the packages of 32 bits (its `all_there` left them out)
  and takes them for taken out by the person: the next update has them again, by the version that wrote them down (`adopt.seen_again`, until `ROLLBACK_FROM` is 0.8.1; found in the test VM, 2026-12-25).
- **All or none**: Ubuntu has a `steam-libs-i386` of its own, that came alone when Valve's source did not answer. What is `whole` in `packages_step` is not begun when no source has a part of it.

## Risks
| Risk | What is done |
|---|---|
| Two versions of the same library, the 64-bit one newer: APT refuses | The step comes after `apps.upgrade`; `that_fit` says it and the rest goes on |
| `steamdeps` asks for something all the same | T5 looks at it in the test VM; what it asks for goes into the catalogue's line |
| Valve changes its keys | The run says that the source could not be added; the fingerprint is raised by hand |
| `amd64v3` packages beside `i386` ones | The simulation had it on, and it fits; T5 does it for real |
