# Notices — what Windows tells and Ubuntu keeps quiet about
Status: done (2026-12-12), everything seen working in the test VM; N3 also read on a real USB-C adapter, which is not told, as
expected. How it is built: [plan.md](plan.md), [tasks.md](tasks.md).

## Goal
Someone who comes from Windows is told when something is wrong with what they plugged in or with their
disk, in plain words and with what to do. And they can tell by ear an agent's notice from the computer's.

The author's rule: a notice is done well or not at all. Here that means: it works on any computer that gives
the data, it was seen working in the test VM or on real hardware, and it does not cry wolf.

## What there was before
- Echo (GNOME extension, `notices.js` and `rules.js`): a charger that is not enough (the battery goes down while
  plugged in), a fast USB **drive** in a slow port, a drive unplugged without ejecting it. They make no sound.
- The agents (`kinobu-notify`), until their own sounds came: `complete`, `dialog-warning` and `message-new-instant`, Ubuntu's own sounds.

## New notices
| # | Notice | How it is known | Seen |
|---|---|---|---|
| N1 | **A Windows drive that does not open** | Pulled out of Windows without ejecting it, an NTFS drive is "dirty": the kernel refuses it and GNOME only writes it in the log. The person sees nothing | VM, whole: the fault, the repair, the drive open and written |
| N2 | **The disk is failing** (NVMe) | UDisks reads its health every 10 minutes and announces `SmartCriticalWarning`. GNOME's own notice (`gsd-disk-utility-notify`) only looks at SATA disks | VM: `degraded` announced, GNOME silent |
| N3 | **Any fast USB device in a slow port**, not only drives (network adapters, docks, cameras) | The same rule of today (`bos_descriptors`, `speed`), for every device plugged in | VM, the data, with a pretend device |

### Acceptance criteria
- AC1 (N1): When a removable NTFS drive is plugged in and does not open by itself, Echo says so within 15 seconds and
  offers to repair it. Nothing is repaired without the person's yes.
- AC2 (N1): After the yes, UDisks repairs it (`Filesystem.Repair`, no password for who is at the computer) and the drive
  opens. The text says that Windows' own check is the complete one.
- AC3 (N1): If the repair fails or the drive still does not open, Echo says it and recommends checking it in Windows.
- AC4 (N1): No notice for a drive that asks for a password (LUKS, BitLocker), with no known format, already open, or when
  GNOME's automatic opening is off.
- AC5 (N2): When an NVMe disk announces a critical warning, or has it when the session starts, Echo says which disk
  and to copy the important files now. Once when it happens and once at each login, until it is gone.
- AC6 (N2): Temperature alone is not told as a failing disk.
- AC7 (N3): No notice for hubs (their slow half always says it can go faster) nor for what is fixed inside the
  computer (`removable` = `fixed`).
- AC8 (N3): What is read is the device's own data, never that of a hub above it.
- AC9: Each notice has its switch in Echo, and one is told once each time it happens.

## Sounds
- AC10: The agents have their own family of sounds, drawn by code like the login's (`tools/agent_sounds.py`, `files/branding/sounds/agent-*.oga`), under a
  second each, for every notice they give. Wooden notes, nearly dry and all equally loud, so that they are heard from a distance, and
  the number of notes says what happened: **three quick ones up**, finished; **three quick ones down**, failed; **two**, like a
  question ("what do I do?"), waiting for an answer; **one** ("hey, listen"), permission.
- AC11: The computer's notices sound with Ubuntu's own theme (`dialog-warning`), so Ubuntu's sound always means the computer.
- AC12: Echo has a section for the agents: the sounds on or off, and Listen.
- AC13: All of them stay silent with Do Not Disturb or with GNOME's alert sounds off.

## Looked at and left out
- **Ubuntu already tells** (read in GNOME 50's and Ubuntu's own programs): battery low, also of Bluetooth devices; disk almost
  full; an app closed because the memory ran out; a failing SATA disk; printer without paper or ink; a restart
  pending after updates (an icon at once, a notice after 24 hours); Thunderbolt devices to authorise.
- **A USB-C adapter the port cannot serve** (video, Thunderbolt; N4 in the first draft): the device says it with a
  USB "Billboard". With a real adapter in a port that does give video it says "configured", as expected (facts.md), but the fault
  itself could not be seen: every USB-C port at hand gives video. For when there is a computer with one that does not.
- **"USB device not recognised": Linux only writes it in the log. It can be guessed from the port's `state` (seen in the
  VM), but a fast device that falls back to slow looks the same for a while. A kernel change that announces it
  properly is under review, aimed at Linux 7.3 (facts.md): wait for it.
- **A power surge on a USB port**: the kernel announces it, but it cannot be tried without breaking something.
- **"Use another USB-C port", "the device needs more power", "audio adapter not supported"**: only with the USB-C
  controller's own data (UCSI), which many computers do not give.

- **A slow charger** (the author, 2026-12-12): from what goes into the battery nobody can tell a weak charger from a good
  one that is giving little (a busy computer, a battery that limits itself), and most computers do not say what the charger can
  give. Only what is measured is told: the battery goes down although it is plugged in. One plugged in with the screen locked is measured after it (2026-12-24); one that was there when the session began, no.

## Out of scope
Repairing disks other than a removable NTFS one; anything that reads the system's log all the time.

## Decisions
- D1: Every agent notice has its sound, not only the ones that need the user, because the aim is to know by ear what
  happened (the author, 2026-12-12).
- D2: N4 is out until its fault is seen with a real adapter in a port without video (the author, 2026-12-12).
- D3: No slow charger, see above (the author, 2026-12-12).
- D4: Wood, out of three families (celesta, wood, chime), because the notes stand out; and a note count per event, so
  that it is understood without seeing the screen (the author, 2026-12-12).
