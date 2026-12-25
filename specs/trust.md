# What Kinobu trusts, and why

For each thing that runs as root, comes from the internet, listens or takes text from others: whom it believes, what stops the rest, and what is left open on purpose. Each line was read in the code, and somebody
tried to break it (2026-12-23 and 24, [whole-review/](whole-review/)). A new thing of one of these four kinds gets its line here.

The measure of all of it: **a program that the person runs outside a sandbox can already do what they can** (type, click, read their files, wait for their `sudo`). Kinobu does not pretend to stop it. What it stops is
what comes from outside, what another user of the computer does, and what an agent is about to do without a yes.

## What runs as root
| What | Believes | What stops the rest |
|---|---|---|
| A run (`install`, `update`, `remove`, `rollback`) | The person's password, asked once | `sudo` with a list of arguments, never a text for a shell. What goes to a system folder is root's; root never reads in a folder of the person's (it is handed the file by its input) |
| The computer's list (`installed.json` in `/usr/local/share/kinobu/data`) | Root's own file | Each path passes `undo.checked`: inside Kinobu's places, no `..`, nothing shallower |
| The person's list | Any program of theirs could change it | What it names is undone without root |
| `kinobu-login-screen`, `kinobu-boot-splash`, `kinobu-face` | The version in root's folder, by `python3 -I` | They take nothing of the person's; `kinobu-face` takes the person from `pkexec` and never from its arguments |
| `/run/lock/kinobu.lock` | Anybody of the computer may hold it | It only says "already running"; a link there is not followed |
| Face unlock | The camera, in the lock screen alone (`gdm-password`) | A gate asks first; whatever fails or is missing is a "no", and then the password. No `sudo` comes from a face |

## What comes from the internet
By `system/net.py`: HTTPS only, wherever a site sends it, and without the person's `~/.curlrc`.

| What | Checked by | What somebody with its maker's account would have |
|---|---|---|
| Ubuntu's packages and drivers | Ubuntu's key | root, as in any Ubuntu |
| Helium, Spotify, Microsoft, Cursor, Docker, Valve (Steam) | APT, with a key pinned by its fingerprint | root |
| Snaps | snapd's assertions | the person's session (`--classic`), or less |
| Handy, Ollama | GitHub's digest; without one, not installed | root: the digest comes from the same account |
| Chrome, LM Studio (the `.deb`) | HTTPS and the package's name (accepted, AC11 of [rebuild/spec.md](rebuild/spec.md)) | root |
| GraalVM, the font, the packs of icons and cursors, the voices, Howdy with its models | A SHA-256 written in the code | nothing |
| Claude Code, uv | HTTPS, as the person (accepted) | the person's session |
| Oh My Bash | One commit named in the code (`OMB_COMMIT`): git checks all that is in it against that checksum | nothing, but that somebody reads it before raising it |
| GNOME's extensions | HTTPS (accepted); GNOME reviews them | the person's session |
| Kinobu's releases (from 1.0) | `SHA256SUMS`, GitHub's digest, the version inside, and the release's signature when the version that runs has the key | everything, until the key ships: it has to be in the first release |
| Wallhaven's pictures | HTTPS, and only ids and sizes that fit a pattern | a picture |

What is unpacked goes through `filter="data"` (GraalVM, pinned: `"tar"`). What is sent has no name, address or key: Wallhaven gets the words of the search, the weather the city of the time zone.

## What listens
| Door | Who may | What stops the rest |
|---|---|---|
| `/os/kinobu/Shell` (`door.js`: windows, the clipboard, typing) | The process that owns `os.kinobu.Voice`, looked at in each call | A fence and not a wall: with Willow closed, a program of the person's could take the name. With the screen locked there is no door. It gives no password that a password manager copied |
| `/os/kinobu/Text` (`marker.js`) | Anybody of the session | It only opens the marking: neither the picture nor the text is answered |
| `os.kinobu.Voice` | Anybody of the session | It is the same as pressing the key, and nothing else |
| Willow's MCP server | Claude Code, by a word of 32 random bytes | A folder 0700 and a file 0600; compared in constant time; it is a way to the desk, not past it |
| The agents' hooks (`notify.py`) | The JSON that Claude Code gives | What is broken ends well and does nothing; a name is filtered before it is a file's |
| Gate | The person's click | It shows the whole order, letter by letter (`unseen.py`); closed, late or with no window is "nobody" |

## What others wrote
| Text | Where it goes | What stops it |
|---|---|---|
| Web pages, files and their names, windows' titles, the calendar, the screen | Willow's model, between marks that say it comes from outside | The desk: each call has a level, and what takes away or changes something of the person's waits for a yes that shows it whole. After something private is read, the web asks too. The model has no tool but Willow's |
| What the person asks to remember | The instructions of every talk | Kept with no question only in their own words, with no "no" left out; what nobody would see is taken out |
| A theme of others (`theme.toml`) | CSS and the terminal's palette | Read as data; a colour is `#RRGGBB` or it is refused; a name gives no path |
| The name of a USB drive, a disk, a device | Notices and one window | Escaped; the repair takes only letters and figures, and looks at the drive again |
| The person's own files (`look.toml`, `ripple.json`…) | The apps and the extension | Broken, empty or of another kind: the values of the beginning |
| The entries of `~/.config/autostart` | Grove, which shows them; GNOME opens them at the login | Read as data: Grove runs none, and shows whole the command of what is not an app of the list. A link is put in its own place and not followed when it is written |
| The list of the wallpapers (`wallpapers.json`) | GNOME Shell, which opens each picture at every login | Only files of this computer that are there: an address of the net counts as none. Broken, or a file that is not a picture: GNOME's own, or the first that there is |

## Left open, and known
- `ydotool`, with which Handy types, lets any program of the person's write and click in any window, Gate's too.
- A yes by voice may be of whoever is near the microphone; what needs the administrator takes no yes by voice.
- Clipboard Indicator keeps what is copied on the disk, in clear.
- Who has the accessibility bus can press the buttons of any window: closing it would close it to who needs it.
