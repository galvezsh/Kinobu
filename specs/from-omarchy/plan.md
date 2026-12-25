# What Omarchy does well — how
Read with [spec.md](spec.md).

## Text from the screen (tried in the VM on 2026-12-22: `drafts/screen-text/`, `mark.js` and `read.py`)
The way of it: key → `kinobu-launch text` → the extension marks → the PNG by the input of `kinobu-launch text read` → JSON → the extension copies and tells. The extension is the only one that has the picture and the text.

**`files/extension/shell@kinobu.os/marker.js`**, `export class Marker`, one more of the parts of `extension.js`.
- D-Bus: object `/os/kinobu/Text`, interface `os.kinobu.Text`, method `Mark() → b` (false: it is open already, or still reading), exported on `Gio.DBus.session`: it is reached by the name `org.gnome.Shell`. Anyone may call it (AC19): it gives back nothing else. The door of Willow (`door.js`) is not touched.
- Opening: `await new Shell.Screenshot().screenshot_stage_to_content()` → `[content, scale]` (the import of `resource:///org/gnome/shell/ui/screenshot.js` makes it give a promise); `Main.layoutManager.emit('system-modal-opened')`, which closes the menus; on `Main.uiGroup`, an `St.Widget` of the size of `global.stage`, reactive, with the still picture, four dark pieces around the area (`rgba(0,0,0,0.45)`), its border (`2px solid -st-accent-color`, radius 6 px) and the hint (a dark pill, 56 px from the top of `global.display.get_current_monitor()`); cursor `Clutter.CursorType.CROSSHAIR`; `Main.pushModal(widget, {actionMode: Shell.ActionMode.POPUP})` (in GNOME 50 it always gets the keyboard: there is no `get_seat_state` any more).
- Marking: `Clutter.PanGesture` with `set_begin_threshold(0)`, as GNOME's `SelectArea` (mouse and finger tried): `recognize`, `pan-update`, `end`. Esc or the right button closes. In `rules.js`, with their tests: `areaOf(from, to, stage)` (whole numbers, inside the stage) and `tooSmall(area)` (less than 8 on a side: the hint comes back).
- Taking: `Shell.Screenshot.composite_to_stream(content.get_texture(), x, y, w, h (each × scale, rounded), scale, null, 0, 0, 1, stream)` over a `Gio.MemoryOutputStream`. The marking closes at once; after 400 ms without an answer the pill is back with "Reading…", not reactive.
- Reading: `Gio.Subprocess` `[launcher, 'text', 'read']` with the PNG by its input; after 20 s it is stopped and it counts as nothing found.
- Copying: `St.Clipboard.get_default().set_text(St.ClipboardType.CLIPBOARD, text)`: it needs no window and stays.
- Telling: a `MessageTray.Source` "Kinobu" (`edit-copy-symbolic`), one at a time and gone with a lock, transient, without a sound; of the text, its first 80 characters in one line. With Do Not Disturb, GNOME shows none and the text is copied the same.
- `destroy()` (also with the screen locked) closes the marking, stops the reader and unexports the object. So does a change of the screens with the marking. Without an answer of the reader (it does not start, or fails) it is `missing`. Nothing of the text or the picture goes to the log.

**`apps/screen_text.py`** (no window, no GTK; `run.py text`): reads a PNG by its input and prints `{"kind": "text" | "qr" | "none" | "missing", "text": "…"}`.
1. `GdkPixbuf.PixbufLoader`; the grey is its green channel.
2. QR: `zbar.ImageScanner`, only `qrcode` on, over a `Y800` image. Several: one on each line. Without the module `zbar`, it goes on.
3. Text: `tesseract - - -l Latin --psm N tsv`, a PGM by its input, `OMP_THREAD_LIMIT=1`, 15 s at most for all the readings: what was read before then counts. The lines come from the words of level 5 by block, paragraph and line; how sure it is, from the mean `conf` weighed by the letters of **every** word (without the doubtful ones it chose worse).
   - 600,000 pixels or less: twice the size (bilinear), `--psm 6`. More: as it is, `--psm 3`.
   - Less than 85 sure: also, at the same time, as it is with `--psm 3` (if it was not the first), and only its almost white points (215 or more) as black on white with `--psm 6`, which is what reads a film's subtitles. The surest one stays.
   - Less than 50 sure: nothing found.
4. Without the command `tesseract` or its model `Latin`: `missing`.

**`tools/launch.py`**: `text` → `gdbus call --session --timeout 5 --dest org.gnome.Shell --object-path /os/kinobu/Text --method os.kinobu.Text.Mark`; if it fails, `notice("To copy the text of the screen, log out and in again: Kinobu's extension for GNOME is not running")`. `text read` → `run_app("text")`, which keeps the input.

**The rest**: `SHORTCUTS`, at its end: `("System", "<Super><Shift>t", "Copy the text of the screen", "launch:text")` (free in GNOME 50's defaults and in the extensions', 2026-12-22); the row of `RULES` in `apps/keys.py`: "with S, R and T". `catalogue.py`: `Program("screentext", "Text from the screen", "reads the text of a picture", ("tesseract-ocr", "tesseract-ocr-script-latn", "python3-zbar"), True)`, the three in `ELSEWHERE`; in the block `own`, `packages_step("own.text", …, lean=True)`, optional, so that an update brings them (the model alone, 35 MB to download). Sprout's page of what is hard to find: one row more.

| Text (`text` in `files/i18n/*.json`) | English | Spanish |
|---|---|---|
| `hint` | Mark the text you want to copy · Esc to leave | Marca el texto que quieres copiar · Esc para salir |
| `reading` | Reading… | Leyendo… |
| `copied` | Text copied | Texto copiado |
| `qr`, `qr_body` | QR code copied · Paste it with Ctrl+V | Código QR copiado · Pégalo con Ctrl+V |
| `none`, `none_body` | No text found there · Try a slightly larger area | No he encontrado texto ahí · Prueba con una zona un poco más grande |
| `missing`, `missing_body` | A piece is missing · Run kinobu update in a terminal | Falta una pieza · Ejecuta kinobu update en una terminal |
| Trail | Copy the text of the screen | Copiar el texto de la pantalla |
| Sprout: `more.text`, `more.text.sub` | Copy the text of any picture · **Super+Shift+T**: mark it and it is copied. It reads QR codes too. | Copia el texto de cualquier imagen · **Super+Mayús+T**: márcalo y queda copiado. También lee códigos QR. |

What it gave (49 pictures, the six languages, letters wrong): pages at 12 to 19 px 0.3 %, light on dark 0.5 %, subtitles 2.5 %, a crooked photo of a paper with a shadow 13 %, a picture without text: nothing. With the reader as it was built, from its order to its answer: a quarter of a screen full of text 1.9 s, half 2.3, a whole one of 1920 × 1200 4.6. From letting go to the notice, on a screen of 1280 × 800 with letters of 10 px (twice what a page has): a quarter 1.8 s, half 3.3. Open 0.12 to 0.15 s after the key. Two columns side by side are read line by line across both.

## The terminal
- Packages: `fzf`, `zoxide`, `eza`, `bat`, `tealdeer` (`btop` was one until 0.8.0: out at the author's word, 2026-12-25; where it is, it stays); in `ELSEWHERE` and with `packages_step` in the block `shell`.
- `files/shell/bashrc.sh`, after Oh My Bash, only in interactive shells, each one behind its `command -v`: `eval "$(fzf --bash)"`, `eval "$(zoxide init bash)"`, and the names that Ubuntu changes: `bat` → `batcat`, `fd` → `fdfind`; `lt` → `eza --tree --level=2`.
- Colours: `FZF_DEFAULT_OPTS=--color=16`, `BAT_THEME=ansi`; a value of the person's own is kept.
- **`ble.sh` is out** (D3): ready to type in 0.14 s without it and 0.47 with it (ten terminals each, twice, in a pseudo-terminal: `drafts/screen-text/prompt.py`).
- `tldr` fetches its pages from the internet the first time (`tldr --update`): the person does it, never Kinobu.

## The phone (parked: D10 of the spec)
- **Packet comes only as a Flatpak** (Flathub, `io.github.nozwock.Packet` 0.7.3, checked by Flathub as its author's). Each command tried in the VM on 2026-12-22 (`drafts/screen-text/packet.txt`): 39 s to install, 1.8 GB on the disk, of which the app is 10 MB.
- `CATALOGUE`: `S("apps", "Your phone")` and `W("apps", "packet", "Packet", "files to and from an Android phone, 1.8 GB on the disk", source="flatpak:io.github.nozwock.Packet")`, at the end of the menu "Applications". `packages_of("packet")` → `("flatpak", ["io.github.nozwock.Packet"])`.
- `system/__init__.py`, beside the snaps and like them:
  - `flatpak_installed(app)`: `flatpak info APP` ends well (also one of the person's own, `--user`; False without the command).
  - `all_flatpaks()`: `flatpak list --app --columns=application`.
  - `flatpak_install(app, remote_file)`: written down before it starts as kind `flatpak`, with `remote: "flathub"` and `made_remote` (it was not in `flatpak remotes --system --columns=name`; one of `FIRST_TIME`, as `made`); `flatpak remote-add --system --if-not-exists flathub FILE`, `flatpak install --system --noninteractive flathub APP`; off the list if it did not get installed.
  - `flatpak_update()`: `flatpak update --system --noninteractive`.
- Flathub's file, `https://dl.flathub.org/repo/flathub.flatpakrepo`: downloaded each time that it is added (its key ends on 2027-06-14 and will be renewed), and checked as the vendors' keys: `Url` is `https://dl.flathub.org/repo/`, and `GPGKey` (base64) has the fingerprint `6E5C05D979C76DAF93C081354184DD4D907A7CAE`.
- `blocks/apps.py`, after the snaps, only if it is chosen: "Apps from Flathub": `packages_step("apps.flatpak.packages", …, lean=True)` with `flatpak` and `python3-nautilus` (its button in Files; `python3-dbus` is Ubuntu's already), `program="packet"`; `flatpak_step`, optional; the report asks to log out (its launcher is seen from the next login: `60-flatpak`); a `Note`: "Packet: turn Bluetooth on, and have the phone on the same Wi-Fi". In an update, `flatpak_update()`, only if the list has a `flatpak`.
- Taking it out (`blocks/remove.py`, `ASKED` and a step as the snaps', before the packages'): `flatpak uninstall --system --noninteractive APP`, `… --unused`, and with `made_remote` and no app left, `flatpak remote-delete --system flathub`. After the packages' purge 132 KB of empty folders stay in `/var/lib/flatpak`, as other programs' data does, and so does `~/.var/app/io.github.nozwock.Packet`.
- The kind `flatpak` goes also in `adopt.py` (`gone`, `system_programs`), `listing.py`, `blocks/finish.py` (the programs that stay), and `/var/lib/flatpak/exports/share/applications` in `APP_DIRS` (`blocks/desktop.py`) and in the folders of `tools/notify.py`. 0.6.0 keeps a kind that it does not know: `ROLLBACK_FROM` does not change.
- What there was to choose from (seen on 2026-12-18):

| Program | Comes as | What it needs | State |
|---|---|---|---|
| [Packet](https://github.com/nozwock/packet) | Flathub only | Bluetooth on and the same Wi-Fi | 0.7.3 (October 2026), a GNOME app, the most used |
| [open-quickshare](https://github.com/ignotusbucius/open-quickshare) | `.deb` | It says that also without a shared network | 0.21.0 (December 2026), begun in August 2026 |
| [NearShare](https://github.com/Dhiva-Labs/NearShare) | snap | The same Wi-Fi | 1.1.0 (December 2026), begun in August 2026, almost nobody uses it yet |

- [rquickshare](https://github.com/Martichou/rquickshare) has no release since February 2025. The snap `quick-share` is not Google's: it needs its own app on the phone.
- LocalSend, if it is chosen for the iPhone: `snap:localsend`, published by its author.

## What the review of 0.6.0 left
- **A step that fails** (AC20): `Step.failed: str = ""`, a whole phrase without its full stop, that the `Runner` writes in place of `title` in its two warnings: `f"{step.failed}: {e.message}"`. Every step that can be `optional` has it (`packages_step`, `system_file` and `user_file` take it too): "NAME could not be installed" (programs, fonts, icon packs, extensions), "… updated", "… downloaded" (voices), "… taken out" and "… put back" (`remove`), "… turned on" (services, sounds, the virtual network). The others:

| Step | Phrase |
|---|---|
| `ai.npm-prefix` | npm could not be told to install in ~/.local |
| `apps.repo.*` | The source of NAME could not be added |
| `apps.handy-settings` | Handy could not be set up |
| `apps.browser.*` | NAME could not be made the default browser |
| `branding.login`, `branding.splash` | The login screen / The start-up screen could not be changed |
| `face.camera`, `face.darkness` | Face unlock's camera could not be set / Face unlock could not be set for a dark room |
| `look.apply` | The theme could not be applied |
| `own.scroll` | Ripple's scroll speed could not be prepared |
| `shell.picture` | Your account picture could not be set |
| `shortcuts.welcome-open` | The welcome tour could not be opened |
| `voice.prepare` | Willow's voice engine could not be prepared |

- **The terminal just after the last one closed** (AC21): `terminal()` in `tools/launch.py` hands over with `exec`, so nobody sees Ptyxis lose the order (facts.md, "Ptyxis"). It starts it as a child and waits: well or 5 s going on (`AT_ONCE` of `tools/do.py`) → done; an error before that → 0.2 s later (`LET_GO`: the second order was seen to come 26 ms after the first, with the one that closes still there) it hands over to a second one with `exec`, as today. Willow's (`do.background`) waits the same.
- **Names** (AC22): "Quick settings menu", Menú de ajustes rápidos, Schnelleinstellungsmenü, Menu des réglages rapides, Menu delle impostazioni rapide, Menu de definições rápidas (the action in `SHORTCUTS` and its key in `trail`; Ripple's stays). In `es.json`, "Shift" → "Mayús" in Sprout (`p5.body`, `p5.assistant`) and in Willow's texts, and "Intro" → "Enter" in `p5.body`, which is what Trail shows.

## Everything from Super
- A search provider of GNOME Shell (`org.gnome.Shell.SearchProvider2`, [documented](https://developer.gnome.org/documentation/tutorials/search-provider.html)): its `.ini`, its `.desktop` and its D-Bus service, started by GNOME when it is needed and gone by itself after a minute.
- What it does is `kinobu-do`'s and `kinobu-launch`'s: no action of its own. The words of each one, in `files/i18n/*.json`.
- After 0.6, because `kinobu-do` is another there.

## Versions and docs (2026-12-18, Ubuntu 26.04's packages unpacked in a temporary folder)
- fzf 0.67.0 (`fzf --bash` gives Ctrl+R, Ctrl+T and Alt+C), zoxide 0.9.8 (`zoxide init bash` gives `z` and `zi`): both together, 10 ms. eza 0.23.4, bat 0.25.0, btop 1.4.6, tealdeer 1.8.1 (its command is `tldr`), fish 4.2.1. Less than 20 MB in all without fish.
- tesseract 5.5.0 with `script-latn` 4.1.0, zbar 0.23.93 (`python3-zbar`), flatpak 1.16.6, python3-nautilus 4.1.0 (Ubuntu 26.04, 2026-12-22).
- GNOME 50's own selector, and what the extension uses of GNOME: [../facts.md](../facts.md), "Text from the screen". LocalSend 1.19.0 in its snap, stable.
