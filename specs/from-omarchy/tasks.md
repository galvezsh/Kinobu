# What Omarchy does well — tasks
One commit each, with its tests, its texts in the six languages, the documents, and `bash tests/run` green. Before part 1 and before part 2: "Ready to build?" of the skill `kinobu-dev`.

## Part 1: 0.6.0 what is done, 0.6.1 the rest
With the new shortcuts: [shortcuts/](../shortcuts/spec.md).
- [ ] T1 `[author]`: the two ways of marking the area, tried in the test VM (AC1, AC3, AC5)
  - Does: scripts to throw away. GNOME's selector: what it opens on, the clicks, the picture it leaves, whether the clipboard stays. Tesseract with a web page, a photo of a paper and a subtitle, at scales 1 and 1.25, in Spanish with accents. The second way, drawn
  - Check: the author sees both and chooses; what was found goes in facts.md
- [ ] T2: the text from the screen (AC1 to AC5)
  - Files: `apps/screen_text.py`, `run.py`, `tools/launch.py`, `blocks/shortcuts.py`, `blocks/own.py`, `catalogue.py`, `files/i18n/*.json`
  - Check: unit, with a pretend portal: text, QR, both, nothing, Esc, tesseract missing or failing → in all of them no picture is left; the VM: a text in each language; `kinobu update` brings the packages; `test_remove.py`
- [ ] T3: the terminal (AC6 to AC11). **Built on 2026-12-19**, without `ble.sh`; tried with Ubuntu's packages unpacked in a folder. In the VM, 2026-12-19: a terminal in 110 ms before and 134 after, an update, and `remove`, which leaves none of it. Left, so its box is open: `ble.sh`
  - Files: `files/shell/bashrc.sh`, `blocks/shell.py`, `catalogue.py`, `blocks/shortcuts.py` (listed only)
  - Check: unit: the block written, each tool missing; the VM: Ctrl+R, `z`, the prompt's time before and after (ten terminals), an agent's shell with the `ls` of always; `test_remove.py`. Apart, `ble.sh` with Oh My Bash: in only if AC9 is met and nothing breaks in an hour of use; if not, it is written in facts.md and left
- [ ] T4: Packet (AC12, AC13)
  - Files: `system/` (a `flatpak` beside `snap`), `catalogue.py`, `blocks/apps.py`, `adopt.py`, `undo.py`, `listing.py`, README.md
  - Check: unit; `test_remove.py`; the VM: chosen, updated, listed, taken out with its runtime; not chosen → no Flatpak on the computer. `[author]`: with their Android phone, a photo and a 1 GB file, both ways, three times; Bluetooth off; after a suspend
- [x] T5: Sprout's page (AC14), 2026-12-19: `tests/desktop/scenes/sprout.sh`
  - Files: `apps/welcome.py`, `files/i18n/*.json`
  - Check: `shots.sh`, light and dark; a computer without a battery, and with one that cannot be limited (`ChargeThresholdSupported` of UPower)

## Part 2: later
- [ ] T6: everything from Super (AC15 to AC17)
  - Check: the VM: "nord", "silenciar", "oscuro", "noche"; one letter; turned off in Settings; the provider killed halfway; GNOME's search with it and without it, the same time
- [ ] T7: Déjà Dup (AC18)
  - Files: `catalogue.py`, `apps/welcome.py`, README.md
  - Check: installed in the VM and taken out, with a copy made by hand in between that stays
