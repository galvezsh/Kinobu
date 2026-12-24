# The figures of the whole review
Part of [spec.md](spec.md) (AC5, L1 to L4). Taken in the same way before (2026-12-23, 0.6.4) and after (2026-12-24, 0.7.0) on one laptop with nothing else at work: medians.

## What was slow or heavy
| What | Before | After | Why |
|---|---|---|---|
| Seasons, from nothing to its first frame | 810 ms, 85 MB | 417 ms, 55 MB | the pictures are read when they are seen, at the size at which they are seen |
| Iris, the same | 349 ms, 145 MB | 218 ms, 42 MB | what reads the camera is started when a face is added |
| Ripple, Sprout, Trail, Willow, Gate | 217 to 273 ms, 38 to 46 MB | 213 to 277 ms, 41 to 50 MB | the same |
| `kinobu plan update` | 1.62 s, 234 commands | 0.83 s, 31 commands | the packages and the settings are asked whole and once |
| `kinobu check`, `list`, `help` | 277, 232, 57 ms | 279, 231, 60 ms | the same |
| Willow, from its key to its window: cold, warm | 236, 31 ms | 258, 31 ms | the same (5 starts, 15 ms from one to another) |
| Willow, listening; closed | 8.7 % of a core; 0 % | 8.6 %; 0 % | the same |

**What is always there.** The extension: 1 to 3 MB of GNOME Shell's, and nothing of it is left after turning it off and on. A notice that waits to be read: a process of 15 MB for each conversation of an agent's,
asleep, a day at most. Willow closed: asleep, and gone in five minutes. Nothing else of Kinobu's runs when nobody has asked for it, but `ydotool`.

**In the test VM**, a whole session (0.6.4 against 0.7.0, medians): an update with nothing to do 8.8 s and 8.4, though one in which Claude Code had a new version took 56; the login to its desktop 7.2 s and 6.9; Seasons from its key to its window 1330 ms and 877; the other seven keys the same
(150 to 790 ms), and so are the lock and the unlock (0.6 s; now and then the VM stands still 2 or 3 s in both).

**GNOME Shell's memory** in the test VM (Pss, MB): after a login, after opening and closing 40 windows, and after 20 locks more. What it grows is GNOME's own: it does so without Kinobu's extension too.

| | 0.7.0 | 0.7.0, without the extension | 0.6.4 | 0.6.4, without it |
|---|---|---|---|---|
| after a login | 330, 331 | 331 | 331, 332 | 322 |
| 40 windows | 355, 361 | 363 | 356, 352 | 339 |
| 20 locks | 402, 411 | 403 | 406, 396 | 387 |

## What another language would give (L4)
The smallest window of libadwaita, which only says "Hello", in a GNOME with no screen; what is above it in an app of Kinobu's is its own window and what it reads.

| | To its first frame | Memory |
|---|---|---|
| C, and with it Rust, Vala or Go at their best | 148 ms | 21 MB |
| GJS | 171 ms | 31 MB |
| Python | 184 ms | 36 MB |
| Kinobu's apps | 213 to 277 ms (Seasons 417) | 41 to 55 MB |

| Part | Lines | What would be gained | What it would cost |
|---|---|---|---|
| The installer, `kinobu` | 9,200 | Nothing that is felt: 50 ms at the start; the rest of its time is APT's, Snap's and the network's | A binary to be built, signed and trusted, in place of a text that anybody can read |
| The apps | 8,000 | 36 ms and 15 MB in each one, once, when it is opened | Every window written again, and GTK's own bindings for each language |
| Willow | 8,200 | The same at its start; what is waited for is the model's answer and the silence after a sentence | As above; and the voices (Kokoro, Piper) are Python |
| `kinobu-launch`, `-do`, `-notify` and the others | 1,600 | 25 ms for each key or notice: 37 against 12 | A shell script would do for `kinobu-launch`, and would have to know again what the rest knows |
| The extension, the scroll library | 2,300 | Nothing: GNOME Shell only takes JavaScript, and the library is already C | |

Nobody would notice the difference. What did gain was not to do things: Seasons and Iris.
