# Games: Steam and Heroic
Status: **draft, with its boxes agreed** by the author (2026-12-24), for 0.7.1. How: [plan.md](plan.md). In what order: [tasks.md](tasks.md). Not a line of code before 0.7.0 is on the author's computers and [../cleanup-070/](../cleanup-070/spec.md) is done.

## Goal
Who works on this computer can also play on it: they tick a box in the installer, and Steam opens and runs games without looking for drivers or typing commands. Kinobu does not become a system for gamers.

## User stories
- As someone who comes from Windows, I tick "Steam", and afterwards I only have to sign in.
- As someone with an NVIDIA card, I do not have to know that games need a second, 32-bit half of the driver.
- As someone with games in Epic or GOG, I tick "Heroic" and I find them there.
- As someone who does not play, I leave it all unticked and nothing of it comes.

## Acceptance criteria
### The menu
- AC1: The installer has one menu more, "Gaming", with its boxes. None comes ticked the first time.
- AC2: With nothing ticked in it, nothing of this comes: no package, no source, no 32-bit packages allowed.
- AC3: `kinobu list`, `kinobu plan` and `kinobu update` treat them as any other app: what the person took out stays out.

### What they need
- AC4: With any box ticked, Ubuntu is allowed to install 32-bit packages (`i386`) before anything else, and the person is not asked about it.
- AC5: If the computer uses NVIDIA's driver, the 32-bit libraries of **that same version** come too, also when the driver was installed in that same run.
- AC6: When Ubuntu moves the computer to another branch of that driver, the next `kinobu update` brings the 32-bit libraries of the new one.
- AC7: With an AMD or Intel card, the 32-bit half of Mesa comes. No driver from outside Ubuntu is ever added.

### Steam
- AC8: Steam comes from Valve's own source, its key checked by fingerprint, and is updated with the system.
- AC9: The first time it is opened it asks for neither a password nor a package: only its own download and the person's account.
- AC10: If Steam is already there in another way (Ubuntu's package, the snap, a Flatpak), it is left as it is and no second one comes.

### Heroic
- AC11: Heroic comes from its latest release in GitHub, checked against GitHub's digest; with no digest it is not installed, and it says so. `kinobu update` brings the new ones.

### When it goes wrong, and going back
- AC12: If one of them cannot be installed (no network, the source does not answer), it is a warning, the rest of the run goes on, and the next run tries again.
- AC13: `kinobu remove` takes out the programs, the source and the 32-bit packages that they brought. 32-bit packages stop being allowed only if it was Kinobu that allowed them and none is left.
- AC14: The games and their saves, in the person's folder, are never touched.
- AC15: `kinobu rollback` to 0.7.0 leaves the programs where they are, and works.

## Out of scope
- Fortnite and any anti-cheat that asks for changes in how the computer starts (the author, 2026-12-24): it is a beta, and Kinobu does not touch GRUB. To be looked at again when it is stable.
- Epic's own launcher: it exists for Linux since October 2026, but as a preview.
- GameMode, MangoHud, Gamescope, Lutris, other versions of Proton, other kernels or drivers from outside Ubuntu.
- Saying which games work.

## Decisions
- D1 (agreed, 2026-12-24): **a box for each program, and none for "components"**: what they need comes by itself with any of them. APT already brings most of it, and a box apart could be left unticked: Steam would be there and the games would not open, and somebody new would not know why.
- D2: Valve's package and not Ubuntu's (`steam-installer`): Ubuntu's one shows as "Install Steam", and its first window is in English with "Cancel" chosen. Not the snap: Valve asked in 2024 for its own package to be used (nothing newer found).
- D3: Heroic and not Epic's launcher, for now: it is out of preview, it is open, it has GOG too, and its downloads can be checked.
- D4: Nothing ticked by default: it brings about 170 packages, and most people here come to work.

## Open questions
None.
