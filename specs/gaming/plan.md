# Games: how
What and why: [spec.md](spec.md). The rules of [AGENTS.md](../../AGENTS.md) hold: blocks go through `ctx.sys`, and what changes the computer is written down before it is done.

## What was checked on 2026-12-24 (to go to facts.md with T7)
Read and simulated with a private copy of APT's lists, for Ubuntu 26.04; nothing was installed and no game was run.

| Asked of APT, with `i386` allowed | Packages | Of 32 bits | Download |
|---|---|---|---|
| `steam-launcher` alone | 7 | **0** | 21 MB |
| `steam-launcher steam-libs-i386:i386` | 168 | 152 | 168 MB |
| The same and `libnvidia-gl-595:i386`, with NVIDIA's 595 there | 170 | 155 | 218 MB |
| `mesa-vulkan-drivers:i386 libgl1-mesa-dri:i386 libgl1:i386` | 60 | 51 | 96 MB |

- Nothing is taken out in any of them. `steam-launcher` alone does not bring its 32-bit half though it recommends it: **it is asked for by name**. The same with NVIDIA: neither the driver nor Steam brings `libnvidia-gl-<branch>:i386`.
- Going from NVIDIA's 595 to its 620 takes out 16 packages, puts 17, and none is of 32 bits: that is why AC6 exists.
- Valve's source: `https://repo.steampowered.com/steam/ stable steam`, `steam-launcher` 1.0.0.87, key at `https://repo.steampowered.com/steam/archive/stable/steam.gpg` (binary, two primary keys):
  `BA1816EF8E75005FCF5E27A1F24AEA9FB05498B7` (2012) and `DB23C56BF0F377FD02970A2A84706F31879D59CB` (2025). Confirmed from outside that server on 2026-12-25 (facts.md, "Steam's own source").
- The package carries, as its own files, `/etc/apt/sources.list.d/steam-stable.list` (a conffile), `/usr/share/keyrings/steam.gpg` and `/usr/bin/steamdeps`, which at the first start asks for the password if something is missing. It conflicts with Ubuntu's `steam-installer` and `steam-devices`.
- Ubuntu's NVIDIA branches do not wait for the hardware enablement of each February: 620.73.04 came to 26.04 on 2026-12-03, with its module signed by Canonical (`linux-modules-nvidia-620-open-generic-hwe-26.04`). The kernel 7.3 is there too, as `linux-generic-hwe-26.04-edge`.
- `ubuntu-drivers install` puts a driver where there is none; Kinobu does not move a computer from one branch to another (`drivers.missing`), and this does not change it.

## Pieces
| File | What changes |
|---|---|
| `catalogue.py` | `MENUS` gets `"gaming"` at its end; its title ("Gaming") and its text; `Software` for `steam` (`apt:steam-launcher steam-libs-i386:i386`), not ticked; the `Repo` of Steam |
| `files/apt/steam-stable.list` | Byte for byte the file of Valve's package, so that dpkg finds its own and there is one source and not two |
| `system/apt.py` | `architectures() -> set[str]` (`dpkg --print-foreign-architectures`, with `proc.ask`), `allow(arch)` and `disallow(arch)` (`dpkg --add-architecture`, `--remove-architecture`); `there_for(arch) -> set[str]`: the packages there of it. `all_there()` names them too, as `libgl1:i386`: without them the list would have taken them for taken out by the person |
| `system/ledger.py`, `adopt.py`, `undo.py`, `listing.py` | The kind `arch` (system part, name `i386`): written before the command, only when it was not allowed, with `steam` as its program (it goes with it, and a rollback passes over it); it `stays` while a package of 32 bits is there; its `undo` is `disallow` |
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
- **Going back to 0.8.0**: the kind `arch` is not one that it knows, so it keeps it and does nothing with it. The menu's new key is one that it does not read.

## Risks
| Risk | What is done |
|---|---|
| Two versions of the same library, the 64-bit one newer: APT refuses | The step comes after `apps.upgrade`; `that_fit` says it and the rest goes on |
| `steamdeps` asks for something all the same | T5 looks at it in the test VM; what it asks for goes into the catalogue's line |
| Valve changes its keys | The run says that the source could not be added; the fingerprint is raised by hand |
| `amd64v3` packages beside `i386` ones | The simulation had it on, and it fits; T5 does it for real |
