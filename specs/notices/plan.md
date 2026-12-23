# Notices — how

Only what is left to build: N1, N2, N3 and AC11 of [spec.md](spec.md). The agents' sounds are done (`tools/agent_sounds.py`,
`chime()` in `tools/notify.py`, Echo's window). A new notice of a session takes the last one away through the program that
gave it (`take_away`; why, in facts.md).

## Pieces
| Piece | What changes |
|---|---|
| `files/extension/shell@kinobu.os/notices.js` | `_tell` gains a sound and what a click does; `_watchDisks` (N2); `_watchUsb` (N3) in place of `drive-connected`; `_watchVolumes` (N1) |
| `files/extension/shell@kinobu.os/rules.js` | The decisions, pure and tested: `diskFailing(warnings)`, `slowUsb(device)`, `cannotOpen(volume)` |
| `src/kinobu/apps/repair.py` | New window of Echo: "this drive does not open", Repair, and what happened. Opened by a click on N1's notice |
| `src/kinobu/run.py`, `tools/launch.py` | `repair DEVICE` (`sdb1`: letters and digits only) |
| `src/kinobu/apps/echo.py` | `NOTICES` gains `windows` and `disk`; `usb` keeps its name and covers every device |
| `src/kinobu/blocks/own.py` | The package `gir1.2-gudev-1.0` (22 kB, Ubuntu's): tells the extension when a USB device is plugged in. Not in `apps`: an update does not install that block's packages |
| `files/i18n/*.json` | The texts, in the six languages |

## How each one works
- **All**: GNOME turns the extension off with the screen locked and on again after it, so `Notices` is made anew each time. What was
  already told (the failing disks, the USB devices) is kept in variables of the module, which live until the session ends. Every
  timer and signal is undone in `destroy()`. A notice is given through `_tell(which, title, icon, values, options)`, where
  `options` is `{critical: boolean, clicked: () => void}`, both optional.
- **Unplugged without ejecting it**: a drive that GNOME was asked to let go of in the last two minutes is not told. Longer ago it said that the drive was in use, and
  the person went on with it (`mount-pre-unmount` comes before GNOME tries).
- **When the extension does not work** Ripple and Echo say why (`shellext.problem`): log out and in for a new one; a button, "Turn it on", when it is off, which is also how GNOME
  leaves all of them after going down; that it is not made for this GNOME.
- **Sound (AC11)**: `sound: new MessageTray.Sound(null, 'dialog-warning')` in the notification. GNOME plays it with the banner and
  keeps it quiet with Do Not Disturb or with the alert sounds off. A critical notice is shown even with Do Not Disturb:
  then `_tell` gives it no sound.
- **N1**: `volume-added` of the same `Gio.VolumeMonitor`. After 10 s, if the volume is still there without a mount: UDisks'
  `Block.IdType` must be `ntfs`, its `Drive.Removable` or `Drive.ConnectionBus == 'usb'`, GNOME's `automount` on and
  `volume.should_automount()`. Then `Filesystem.Mount({})` once, for the real answer: it opens → nothing to tell; it
  fails → the notice. The error `org.freedesktop.UDisks2.Error.AlreadyMounted` counts as open, and only `Error.Failed` is told; a drive
  that opened and was closed by the person in those 10 s is left alone. Unplugging the drive takes its notice away. A click (`activated`) runs
  `<prefix>/bin/kinobu-launch repair <device>`, with `<prefix>` four folders above the extension's.
  - The window: what happens in plain words, Repair and Close. Repair calls `Filesystem.Repair({})`, then `Mount({})`, with no
    time limit and the button busy. It opens → "It opens again", with Open folder. It fails → "check it in Windows", with
    how (`chkdsk`, from the drive's properties). Drive unplugged meanwhile → said, nothing else. Pressing
    Repair looks at the drive again: only NTFS, on USB or removable, and the same one (`IdUUID`) as when the window opened.
- **N2**: `GetManagedObjects` of UDisks once, and a subscription to `PropertiesChanged` whose first argument is
  `org.freedesktop.UDisks2.NVMe.Controller`. Any of `spare`, `degraded`, `readonly`, `volatile_mem`, `pmr_readonly` is a failing disk;
  `temperature` alone is not. Told with the disk's `Drive.Model`, as critical (it stays until it is read). Locking the screen
  takes it away with the extension: if nobody clicked or closed it, it is told again after the lock.
- **N3**: `GUdev.Client` on `usb`, imported inside a `try`: without the package only this notice is missing. On `add` of a
  `usb_device`, wait 5 s (a USB 3 device may show up at USB 2 speed first) and look again: still there, `bDeviceClass` not
  `09` (hub) nor `11` (Billboard), `removable` not `fixed`, and `fasterPort(speed, bos)` with its own `bos_descriptors`. Told once
  for each device and port until it is away for 10 seconds: waking the computer up announces them all again. Its name is
  sysfs' `manufacturer` and `product` (`usbName`).

## Texts (English and Spanish; the other four languages from these)
| Key in `echo` | English | Spanish |
|---|---|---|
| `switch_usb_desc` | As today | As today: it already says "device" |
| `switch_windows` | A Windows drive that does not open | Un disco de Windows que no se abre |
| `switch_windows_desc` | When it was unplugged from Windows without ejecting it | Cuando se desconectó de Windows sin expulsarlo |
| `switch_disk` | A disk that is failing | Un disco que está fallando |
| `switch_disk_desc` | When your computer's disk says that something is wrong | Cuando el disco de tu equipo avisa de que algo va mal |
| `windows` | {name} cannot be opened | No se puede abrir {name} |
| `windows_body` | It was unplugged without ejecting it. Click here to repair it. | Se desconectó sin expulsarla. Pulsa aquí para repararla. |
| `disk` | Your disk may be failing | Puede que tu disco esté fallando |
| `disk_body` | Copy your important files to another drive now. Disk: {name} | Copia ya tus archivos importantes a otra unidad. Disco: {name} |

| Key in `repair` (new) | English | Spanish |
|---|---|---|
| `title` | Repair a drive | Reparar una unidad |
| `what` | {name} was unplugged from Windows without ejecting it, and Ubuntu does not open it so as not to damage your files. | {name} se desconectó de Windows sin expulsarla y Ubuntu no la abre para no dañar tus archivos. |
| `note` | The repair is quick and keeps your files. The complete check is the one Windows does. | La reparación es rápida y conserva tus archivos. La comprobación completa es la que hace Windows. |
| `repair` / `close` / `open` | Repair / Close / Open folder | Reparar / Cerrar / Abrir carpeta |
| `busy` | Repairing… Do not unplug it. | Reparando… No la desconectes. |
| `done` | It opens again | Ya se puede abrir |
| `failed` | It could not be repaired here. Plug it into a Windows computer, open its Properties > Tools and choose Check. | No se ha podido reparar aquí. Conéctala a un ordenador con Windows, abre sus Propiedades > Herramientas y elige Comprobar. |
| `gone` | The drive is no longer plugged in | La unidad ya no está conectada |

## Versions and docs (read on 2026-12-12)
- GNOME Shell 50.1, its own JavaScript: `MessageTray.Notification` has `sound` and `activated`; `automountManager.js` mounts on
  `volume-added` and only logs the failure. GNOME 50 shows no buttons in the banner: hence the click and the window.
- UDisks 2.10.91: `SmartCriticalWarning` and its values ([interface](https://github.com/storaged-project/udisks/blob/master/data/org.freedesktop.UDisks2.xml)).
- GUdev 238 (`gir1.2-gudev-1.0`): `bDeviceClass`, `speed` and `removable` read with it on a real computer.

## Risks
- `Filesystem.Repair` on NTFS is not Windows' full check: the window says so.
