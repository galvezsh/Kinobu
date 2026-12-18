# What Omarchy does well — how
Read with [spec.md](spec.md).

## Text from the screen
- `kinobu-launch text` (`tools/launch.py`) → `run.py text` → `apps/screen_text.py`, beside `apps/screenshot.py`, which already talks to the screenshot portal.
- Two ways to mark the area, to be seen in T1:
  1. **GNOME's own selector** (`org.freedesktop.portal.Screenshot`, `interactive: true`): known by the person, and no window of ours. The first choice, as it is the least to keep up. To see: whether it opens on "area", how many clicks it takes, and where it leaves the picture.
  2. **A window of ours** over each screen with the still picture (`interactive: false`, as Willow does), where the area is marked with the pointer, as Google's search does on Android. Drawn before the code.
- Reading: `zbarimg --quiet --raw` first; then `tesseract FILE - -l LANGS --psm 6`, at twice the size when the area is small (T1 says from which). `LANGS`: the desktop's language and English; only English with a language that is not among the six.
- The area's file: in `~/.cache/kinobu/`, mode 700, deleted in a `finally`; also the one that the portal leaves in Pictures.
- The clipboard, with GTK (`Gdk.Clipboard`); T1 checks that it stays after the program closes.
- Packages: `tesseract-ocr`, `tesseract-ocr-{eng,spa,deu,fra,ita,por}`, `zbar-tools`; in `ELSEWHERE` and with `packages_step` in the block `own`, so that an update brings them.
- The shortcut: `SHORTCUTS` in `blocks/shortcuts.py`. Super+Shift+T is free in Kinobu's list; against GNOME's defaults it is looked at in T2.

## The terminal
- Packages: `fzf`, `zoxide`, `eza`, `bat`, `btop`, `tealdeer`; in `ELSEWHERE` and with `packages_step` in the block `shell`.
- `files/shell/bashrc.sh`, after Oh My Bash, only in interactive shells, each one behind its `command -v`: `eval "$(fzf --bash)"`, `eval "$(zoxide init bash)"`, and the names that Ubuntu changes: `bat` → `batcat`, `fd` → `fdfind`; `lt` → `eza --tree --level=2`.
- Colours: `FZF_DEFAULT_OPTS=--color=16`, `BAT_THEME=ansi`; a value of the person's own is kept.
- `tldr` fetches its pages from the internet the first time (`tldr --update`): the person does it, never Kinobu.

## The phone
- **Packet comes only as a Flatpak** (Flathub, `io.github.nozwock.Packet`; 4 MB to download, and GNOME's runtime 50, which is much more), and Kinobu has no Flatpak yet: Ubuntu's package `flatpak` (1.16.6), Flathub's remote with its key, and a source `flatpak:` in `CATALOGUE`, with its kind in the list of what was installed (`stays`, `undo`, `adopt.py`). All of it only when the person chooses Packet.
- Its button "Send with Packet" in Files needs `python3-nautilus` and `python3-dbus`.
- What there was to choose from (seen on 2026-12-18):

| Program | Comes as | What it needs | State |
|---|---|---|---|
| [Packet](https://github.com/nozwock/packet) | Flathub only | Bluetooth on and the same Wi-Fi | 0.7.3 (October 2026), a GNOME app, the most used |
| [open-quickshare](https://github.com/ignotusbucius/open-quickshare) | `.deb` | It says that also without a shared network | 0.21.0 (December 2026), begun in August 2026 |
| [NearShare](https://github.com/Dhiva-Labs/NearShare) | snap | The same Wi-Fi | 1.1.0 (December 2026), begun in August 2026, almost nobody uses it yet |

- [rquickshare](https://github.com/Martichou/rquickshare) has no release since February 2025. The snap `quick-share` is not Google's: it needs its own app on the phone.
- LocalSend, if it is chosen for the iPhone: `snap:localsend`, published by its author.

## Everything from Super
- A search provider of GNOME Shell (`org.gnome.Shell.SearchProvider2`, [documented](https://developer.gnome.org/documentation/tutorials/search-provider.html)): its `.ini`, its `.desktop` and its D-Bus service, started by GNOME when it is needed and gone by itself after a minute.
- What it does is `kinobu-do`'s and `kinobu-launch`'s: no action of its own. The words of each one, in `files/i18n/*.json`.
- After 0.6, because `kinobu-do` is another there.

## Versions and docs (2026-12-18, Ubuntu 26.04's packages unpacked in a temporary folder)
- fzf 0.67.0 (`fzf --bash` gives Ctrl+R, Ctrl+T and Alt+C), zoxide 0.9.8 (`zoxide init bash` gives `z` and `zi`): both together, 10 ms. eza 0.23.4, bat 0.25.0, btop 1.4.6, tealdeer 1.8.1 (its command is `tldr`), ble.sh 0.4.0~git20250806, fish 4.2.1. Less than 20 MB in all without fish.
- tesseract 5.5.0 (its English and Spanish, 6 MB), zbar 0.23.93.
- The portal's screenshots on GNOME 50: [../facts.md](../facts.md). LocalSend 1.19.0 in its snap, stable.
