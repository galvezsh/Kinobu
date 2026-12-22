# Willow looks after the computer — how
What and why: [spec.md](spec.md). It is added to [../willow/plan.md](../willow/plan.md), and follows its rules: a tool is one function, its row and its test; `willow/` has no windows; one subject per module. Every fact it rests on was tried on 2026-12-19: [facts.md](../facts.md), "Looking after the computer".

## Technology
No new package: all of it is on an Ubuntu 26.04 desktop, or comes already with Kinobu.

| Part | With |
|---|---|
| Finding programs | `appstreamcli` (Ubuntu's catalogue of programs with a window, in the person's language), snapd's own socket (`/run/snapd.socket`, `GET /v2/find`), `catalogue.py` |
| What comes and what goes | `apt-get -s`, which needs no password |
| Doing it | `kinobu-care`, as root, through `pkexec` with a polkit action of its own; inside, the installer's `system/` and the steps of `blocks/apps.py` |
| Archives | GNOME's own library (`GnomeAutoar`, the one that Files uses): zip, 7z, rar, tar and its kinds |
| The trash | `Gio`, `trash:///` |
| When a photograph was taken | GNOME's index (`nie:contentCreated`) |
| The mail | `mailto:` (RFC 6068), opened as any link |

## The modules
| Module | What it has |
|---|---|
| `src/kinobu/care.py` (new) | What Willow and `kinobu-care` must both know, with no GTK nor `gi`: `Order`, `Effect`, `effect()`, `refusal()`, `NEEDED`, `store()`. It only looks |
| `src/kinobu/tools/care.py` (new) | `kinobu-care`: reads one order, looks at it again, does it, says how it ended in one word |
| `src/kinobu/system/devices.py` (new) | `again(kind)`: the devices of the sound, the Bluetooth or the network, out of their driver and back. The only code that writes in `/sys` |
| `files/care/os.kinobu.care.policy` (new) | The password window's text in the six languages, `auth_admin` |
| `willow/job.py` (new) | `Job`: the one thing being done as administrator: the password, the wait, the end |
| `willow/programs.py` (new) | `app_find`, `app_change` |
| `willow/repairs.py` (new) | `repair` |
| `willow/trash.py` (new) | `trash_look`, `trash_change` |
| `willow/archives.py` (new) | `archive` |
| `willow/sorting.py` (new) | `places(folder, by) -> dict[Path, Path]`, for `files_change` |
| `willow/mail.py` (new) | `mail_new` |
| `willow/tools.py`, `desk.py`, `states.py`, `apps/willow_talk.py`, `willow_cards.py`, `gate.py` | The critical question (below) |
| `willow/file_changes.py`, `computer.py`, `prompt.py` | Two more things in `files_change`; the topic `printing` and what was left halfway; what the prompt says of installing |
| `blocks/kinobu.py`, `blocks/own.py`, `run.py` | `kinobu-care` in `TOOLS`, the policy as a `system_file`, its entry |

## The critical question
**In the code the level is in the tool, as today**: `ADMIN = 4` becomes `CRITICAL = 4`. `Plan` gets `tells: tuple[str, ...] = ()` (the plain sentences), `verb: str = ""` (the name of the button's text) and `password: bool = False`, which a plan of level 3 may have too: its card says `--then`'s line under the question. `Desk.prepare`: from `CRITICAL` on, `voice_yes` is false, and a plan without `say`, `tells` or `verb` is a `ValueError`.

**Where** (`Conversation.put_up`): `plan.level >= CRITICAL or not self.open_now` → Gate. Opening the capsule brings to it only a question of level 3. It never goes the other way.

A new moment, `gate`: there is a question, it is in Gate, and the capsule is open. Its row in `states.TABLE`:

| Moment | The key | Esc | What is said | Closing |
|---|---|---|---|---|
| Its question is in Gate | Gate comes to the front (`door.act(window, "front")`, its app is `os.kinobu.Approve`); without the door, nothing | Is of Gate, which has the keyboard: No | Not heard | The capsule goes, Gate stays (D29) |

- The rules of the queue (states.md, "Cards") hold: one question at a time, after the sentence that sounds. The question is said by the code, `plan.say` and then `t("answer_gate")`; with the capsule closed, the sound of `permission`, as today.
- Locked, asleep, 120 s, or the turn cancelled: no, as today.
- After a yes with `password`, the capsule says `t("password")` while GNOME's window is there (moment `doing`).

**Gate** (`gate.py`, only with `--critical`; for Claude Code's permissions and level 3 it does not change): `tool` is the title; `--tell` one or more; the list, from `--detail-file`, inside an expander that starts closed, "See the list ({count})", not there if the list is empty; `--allow` is the verb; `--then` the line about the password.
"Delete for good" and "Take out" with `destructive-action`, "Install" and "Finish it" with `suggested-action`. Esc and closing it print `deny`; out of time, nothing, so that Willow knows which it was. The private words go as today (the environment and a file, 0600), never in the command line.

### Its words
English and Spanish; the other four languages with the task. `{by}` and `{name}` come from others: one line, 60 characters at most, with no signs of control.

| When | English | Spanish |
|---|---|---|
| Title, spoken | Install {name}? · Take out {name}? · Finish what was left halfway? · Delete {count} things for good? | ¿Instalo {name}? · ¿Quito {name}? · ¿Termino lo que se quedó a medias? · ¿Borro {count} cosas para siempre? |
| `answer_gate`, spoken after it | Answer in the window. | Respóndeme en la ventana. |
| The buttons | Install · Take out · Finish it · Delete for good · No | Instalar · Quitar · Terminar · Borrar para siempre · No |
| From Ubuntu, those of the catalogue too | It is from Ubuntu, and is kept up to date with the rest. | Es de Ubuntu, y se actualiza con lo demás. |
| From the store | It is from the Snap Store, made by {by}, whom the store has checked. | Es de la tienda Snap, hecho por {by}, que la tienda tiene comprobado. |
| A snap of the catalogue whose publisher the store has not checked | It is from the Snap Store, made by {by}. It is one of those that Kinobu offers when it is installed. | Es de la tienda Snap, hecho por {by}. Es uno de los que Kinobu ofrece al instalarse. |
| From the catalogue, with a source of its own (`{by}`: `Repo.name`; Chrome, Google) | It is from {by}, which keeps it up to date. Kinobu has checked where it comes from. | Es de {by}, que lo mantiene al día. Kinobu ha comprobado de dónde viene. |
| Sizes, if known | It downloads {download} and takes up {disk}. | Se descargan {download} y ocupa {disk}. |
| A snap's | It downloads at least {download}. | Se descargan al menos {download}. |
| Way back | If you do not like it, ask me to take it out. | Si no te gusta, pídeme que lo quite. |
| Taking out, APT | Your documents and what you made with it stay. It can be installed again. | Tus documentos y lo que hiciste con él se quedan. Se puede volver a instalar. |
| Taking out, a snap | The folder where it keeps its own things goes too. Ubuntu normally keeps a copy for a month: installed again, it comes back with them. | También se va la carpeta donde guarda sus cosas. Ubuntu suele guardar una copia un mes: si lo vuelvo a instalar, vuelve con ellas. |
| What goes with it | {count} pieces that only it used go too. | Con él se van {count} piezas que solo usaba él. |
| Halfway | An installation was cut, and until it is finished Ubuntu installs nothing. | Una instalación se cortó, y hasta que se termine Ubuntu no instala nada. |
| Deleting | They take up {size}. This has no way back: nobody will be able to bring them back. | Ocupan {size}. No hay vuelta atrás: nadie podrá recuperarlas. |
| `--then` | Then Ubuntu asks for your password. | Después, Ubuntu te pedirá la contraseña. |
| The password window | Your password is needed for what you have just accepted | Hace falta tu contraseña para lo que acabas de aceptar |
| `password`, the capsule | Type your password in Ubuntu's window | Escribe tu contraseña en la ventana de Ubuntu |
| `in_gate`, the capsule | I am asking you in the window | Te lo pregunto en la ventana |

## The table of tools
Seven more, 36 in all. "Where": the card (C), by voice too, or Gate (G).

| Tool | Inputs | Level | Where | Undo | On |
|---|---|---|---|---|---|
| `app_find` | `words` (60 characters) | 1, `outside` | | | `programs.py`. What is installed and fits (`Gio.AppInfo`, as `open`), the catalogue, Ubuntu, the store; 12 at most, each with a short id (`desk.named("a", …)`), who it is from and whether it is there. The unchecked ones of the store are only counted, with the name of the first |
| `app_change` | `do`: install, remove; `app`: an id of `app_find`, or for remove its name in the menu | 4 | G | None: to undo one, the other | `programs.py`, `Job` |
| `repair` | `name`: sound, bluetooth, network, printing, packages; `completely`: true or false | 3; packages, 4 | C, also `completely`, which asks for the password after the yes; packages, G | None | `repairs.py`, "The repairs" |
| `trash_look` | `words`, `since`, `until` | 1, private, `outside` | | | `trash.py`. The last thrown first, 100 at most, ids `t…`; those that Willow does not read (`files.secret`) are only counted |
| `trash_change` | `do`: restore, delete; `which`: ids, or `all` (only for delete) | 3; delete, 4 | C; delete, G | restore: to the trash again, if nobody changed it. delete: none | `trash.py` |
| `archive` | `do`: compress, extract; `paths` (ids or whole paths, 500 at most; for extract, one); `to`: the zip's name, if it was said | 2 | | What was made, to the trash, if nobody changed it | `archives.py` |
| `mail_new` | `to`, `subject`, `text` (8,000 characters) | 2; if the mail is a web page, as `open` | C | None | `mail.py` |
| `files_change` | `do`, two more: `sort_by_kind`, `sort_by_month`; `paths`: one folder | 3 | C | As today; the folders made go if they are empty | `sorting.py` gives the places; the rest is the one of today |
| `computer` | `topic`, one more: `printing` (`lpstat -p -l`, `lpstat -o`), `outside`; `updates` also says what is halfway (`dpkg --audit`) | 1 | | | |

## Programs
**What is found** (`programs.py`), in this order, the first one wins when the name is the same (`tools.plain`):
1. Kinobu's catalogue: those of the menus `apps` and `dev`, and the two office suites. Not `docker`, `virtmanager`, `ollama`, `lmstudio`, `claude` nor `face`: "that one is put in with `kinobu install`".
2. Ubuntu: `appstreamcli search WORDS` with `LC_ALL=C.UTF-8` and `LANGUAGE` the person's: the labels come in English and the rest in their language. Only `[desktop-application]` with a `Package:`. Out, those whose `Pre-Depends` has `snapd` (Firefox, Thunderbird, Chromium: they only bring the snap).
3. The store: type `app`, `confinement` `strict`, publisher `verified` or `starred`. No answer in 5 s: without it, and it is said.

The tool's text asks the model for the name of a program that it knows ("gimp"), and only if not, for what it does: a search by what it does brings poor ones first (tried).

**What comes and goes** (`care.effect(system, do, source, id) -> Effect(comes, goes, download, disk)`):
- install, APT: the `Inst` and `Remv` lines of `apt-get -s install ID`; the sizes, of `apt-get -y --print-uris install ID` ("Need to get", "After this operation"), written with `GLib.format_size` by Willow. A source that is not there yet (Spotify, VS Code…) or a vendor's `.deb`: nothing is known, and Gate leaves out the sizes and the list.
- install, snap: `download-size`.
- remove, APT: the package is that of its launcher (`dpkg-query -S FILE`). `goes` = what `apt-get -s --auto-remove purge ID` takes out, less what `apt-get -s autoremove` would take out already.
- remove, snap: `X-SnapInstanceName` of its launcher.

**What is refused** (`care.refusal(system, order, effect) -> str`, a word, "" if it can be done; Willow asks it before Gate, and `kinobu-care` again):

| Word | When |
|---|---|
| `unknown` | The id is not `[a-z0-9][a-z0-9+.-]*`, or is in none of the three places |
| `foreign` | Where some `Inst` line is from is neither `Ubuntu:` nor Ubuntu Pro's (`UbuntuESM…:`), and it is not of the catalogue |
| `publisher` | The store's is neither `verified` nor `starred`, or is not `strict`, and it is not of the catalogue |
| `takes` | Installing takes something out; or taking out takes a package that the person asked for (`Apt.beyond`) |
| `needed` | One of `PROTECTED` or of `NEEDED` would go. `NEEDED`: the packages of `PROGRAMS` `extensions`, `looks`, `support`, `handy`, `cli`, `devbase`; the snaps `snap-store`, `desktop-security-center`, `firmware-updater`; any snap whose type is not `app` |
| `space` | What it downloads and takes up, and 1 GB more, is not free in `/` |
| `there` / `gone` | It is already installed / it is not installed |

Only Willow knows these, and looks at them before: it is open (the door's windows; without the door, nothing is looked at), the only app for `https` (`browser`), a launcher outside `/usr/share/applications` and `/var/lib/snapd/desktop/applications` (`by_hand`), Kinobu's own (`kinobu`).

## `kinobu-care`
`pkexec $PREFIX/bin/kinobu-care`, with **one line of JSON by its input** (nothing in the command line, which everybody reads), 64 kB at most:
`{"do": "install" | "remove" | "mend" | "restart", "source": "kinobu" | "ubuntu" | "snap" | "", "id": "vlc", "comes": ["vlc", …], "goes": […]}`

It answers with words, one per line. A pipe that nobody reads any more does not stop it (it goes on when Willow is gone: tried).

| Word | When |
|---|---|
| `begun` | At once: the password was good. Willow goes on with the talk |
| `waiting` | Ubuntu, or another program, is installing something: it waits (`Apt.wait_idle`) |
| Its last word | `done` · `changed` (what comes or goes is not what was accepted) · `refused` · `busy` (Kinobu itself is running: `Lock(paths.lock)`) · `offline` · `space` · `failed` |

1. `PKEXEC_UID` must be there, `euid` 0 and the person not root, as `kinobu-face`; every key of the order looked at (types, values, names).
2. `HOME` and `GNUPGHOME` are a folder of its own (0700), which goes at the end: `gpg` left a `.gnupg` in root's home (seen). `PATH` is written by it.
3. `ui` is a `Quiet(Ui)`: nothing on the output; what it runs and how it ended, to the journal (`syslog`, `kinobu-care`). What APT says is already in `/var/log/apt`, and snapd's in `snap changes`.
4. The order:
   - **install, `ubuntu`**: `apt.get("update")`, `effect`, `refusal`, the same `comes` and `goes` as accepted or `changed`; `apt.install([id])` **with the list closed** (the ledger not opened: AC14).
   - **install, `kinobu`**: the list open; with the `Runner`, the steps of `blocks/apps.py` for that one: `repo_step` and `apt.get("update")`, then `packages_step`, `snap_step` or `deb_step`. They already check each key and each download.
   - **install, `snap`**: the store is asked again (publisher, confinement); `snap install ID`; if `snap saved ID` has an automatic copy, `snap restore` of the newest. A copy that does not go back does not make it `failed`.
   - **remove, APT**: `apt.settle()`, `effect`, `refusal`, the same or `changed`; `apt.take_out("purge", *goes)`. If it was of Kinobu's list, the list is open, the item leaves it, and the source and the key that Kinobu had put for it go with `undo.undo` (as `kinobu remove`, its AC9).
   - **remove, snap**: `snap remove ID`, never `--purge`.
   - **mend**: `apt.repair()`; first `dpkg --configure -a`, then `apt-get -s --fix-broken install`: if one of `PROTECTED` or one that the person asked for would go, `refused`.
   - **restart**: `id` is `sound`, `bluetooth`, `network` or `printing`, and nothing else is read from the order ("Completely").
5. A failure with no internet is `offline`; with less than 500 MB free, `space`; any other, `failed`, with its cause in the journal.

**The policy**: `os.kinobu.care`, `allow_any` and `allow_inactive` `no`, `allow_active` `auth_admin` (each time; an administrator's password, if who asks is not one), `exec.path` the command; in `/usr/share/polkit-1/actions`.
Face unlock does not answer it: Iris is only for the lock screen.

## `Job` (`willow/job.py`)
`Job(order, name, tell)`; `start() -> str` writes the order to `pkexec` and waits for the first line:

| What comes | The tool answers (to the model) |
|---|---|
| `begun` | `It has begun, and it takes some minutes. The person will be told when it ends: say only that you are on it, never that it is done.` |
| It ends with 126 | `The person closed the password window. Nothing was done: that was their choice.` |
| 127 | `The password was not accepted, or this person may not do it here. Nothing was done.` |
| 120 s with no password | The window is taken away (SIGTERM to `pkexec`: tried) and it is as 126 |

- One at a time, in `Conversation.job`, not in the talk: it outlives "goodbye". Another `app_change`, or `repair` of `packages`, of `network` or `completely`, meanwhile: `Refused`, with what is being done. The process does not end while there is one.
- A thread reads the rest. `waiting` and the work are a small line under the state, "Installing VLC", as long as it lasts (drawn in T1). Everything else of Willow goes on.
- **Its end** (`Conversation.news(event, text)`): in sight, at rest and with nobody speaking, it is written and said; in sight and busy, when it is at rest; out of sight or locked, `tell("finished" | "failed", text)`, as today. The text is the code's, one for each word and each `do`. The model is told with the next order, as what was undone with the button (`by_hand`), with the id and never the name that others gave.
- `repair` `completely` takes seconds: the tool waits for its last word, 60 s at most, and tells nothing apart.
- If Willow dies, the work ends all the same, and nobody tells it.

## The repairs
Each one looks before and after. `Refused` if there is nothing to mend that way, saying what it saw. None of these needs a password but the last.

| Name | What the card says | What it does | It is well if |
|---|---|---|---|
| `sound` | Start the sound again? What is sounding stops for a moment. | `systemctl --user restart pipewire pipewire-pulse wireplumber` | The three are active and there is an output that is not `Dummy Output`, within 5 s |
| `bluetooth` | Start the Bluetooth again? What is connected goes for a moment. | `bluetoothctl power off`, `power on` (three tries), and `connect` to each one of `devices Connected` from before | It is on; which ones came back |
| `network`, with the Wi-Fi off and no cable | Turn the Wi-Fi on? | `nmcli radio wifi on`. Off by a key or a switch (`WIFI-HW`): `Refused`, it says so | `nmcli networking connectivity check` is `full`, within 20 s |
| `network` | Start the connection again? What is using the internet is cut for a moment. | `nmcli networking off`, then `on`, always the two | The same |
| `printing` | Let the printer {name} print again? {count} documents wait. | `cupsenable NAME` and `cupsaccept NAME`, each printer that is stopped. Without permission (not in `lpadmin`): it says who can | `lpstat -p` says that it is not stopped; if it is again, its reason |
| `packages` | In Gate ("Its words") | `kinobu-care`, `mend`. Nothing halfway (`dpkg --audit` and `/var/lib/dpkg/updates` empty): `Refused` | `done` |

When it goes on the same, the tool says so to the model, and that it may offer `completely`. After that one, what is left: restarting the computer, and how (the top right corner, the power button).

### Completely (AC34)
`repair` with `completely`: `Refused` if the simple way of the same name has not been done in this talk (`desk.tried`), unless that one could not be (the printing service is not there, no Bluetooth to turn on). Then a card, "Restart the sound completely? Then Ubuntu asks for your password." ("¿Reinicio el sonido a fondo? Después, Ubuntu te pedirá la contraseña."), with a yes by voice, and `kinobu-care` `restart`. It is well if the same as in the table, within 30 s.

| Name | What `kinobu-care` does |
|---|---|
| `sound` | The driver of the sound cards. The person's own services see it go and come by themselves (tried, with something playing: 0.9 s, the volume kept) |
| `bluetooth` | `systemctl stop bluetooth`, its driver, `systemctl start bluetooth`. The tool then connects again what was connected |
| `network` | The driver of the network cards, then `systemctl restart NetworkManager` (tried with a cable: 2 s until there is internet) |
| `printing` | `systemctl restart cups`. No driver: a printer is unplugged and plugged by hand, and it says so |

**Which devices** (`devices.again`): the PCI functions whose `class` is network (`0x02`), sound (`0x0401`, `0x0403`) or Bluetooth (`0x0d11`) and have a driver, so that a card that has gone from GNOME is found too; and the USB interfaces behind `/sys/class/net/*`, `sound/card*` and `bluetooth/hci*` with a driver. Never by a name from the order.
Not the sound of a graphics card (another function of its slot is of class `0x03`): nothing of the screen is touched.
**How**: its name to the driver's `unbind`, and 0.5 s later to the same driver's `bind`, always, even if the first one failed. Each write is of a child process that is waited for 10 s: a driver that hangs cannot be killed, and it must not hang `kinobu-care` too (`failed`: what is left is restarting the computer). Nothing is written to a disk, so it is not in Kinobu's list, and turning the computer off and on undoes it.

**With no internet** (AC18): at `fail_network`, once it has been said, if Willow is in sight and the person's sentence did not get to Claude, the code itself calls `desk.answer("repair", {"name": "network"}, …)`, so it is the same card, with the same yes by voice (Handy, its words and its voice are on the computer). `Conversation.comes` turns away today a card that is of no turn: this one is let through. `full` again → the sentence goes again by itself, once. If not, the card of `completely`, the same way; and if not, `t("still_offline")`. Not offered twice for the same sentence.

## Files
- **Sorting** (`sorting.places`): the loose files of one folder, 2,000 at most (more: `Refused`, with the count). Left out: hidden, `files.secret`, links, `.part` and `.crdownload`, and what changed in the last minute. `Refused`: the home folder, a project (`.git` in it or above), with nothing to sort.
  - By kind: `files.KINDS` in six folders: Pictures, Videos, Music, Documents (with PDF, sheets and presentations), Installers, Compressed; the rest, Others. Their names are the language's.
  - By month: `2026-10`. A picture, when it was taken (the index: `nie:contentCreated`, one question for the whole folder); if it does not say, and all the others, the date of the file.
  - A folder of that name is used. A name that is taken, " (2)". The card has a line per file, under the folder where it goes; from 100 lines on it is drawn with `Gtk.ListView`, which makes only the ones in sight.
- **Archives** (`GnomeAutoar`, in the tool's thread). Compress: 5 GB at most; a folder's `.env` and the like go in, and the answer says how many. Extract: only `check_mime_type_supported`; a `.deb`, a `.jar` and Word's are not archives here. `request-passphrase` → cancelled, `Refused`. At `scanned`, and then at each `progress`: if less than 1 GB would be left free → cancelled, and what was made goes.
  What was cancelled or failed leaves nothing. The names inside are not told to the model.
- **A file that is looked for and is in the trash** (AC24): when `files_find` finds none, or none with all the words, it also looks there, with the same words (in the name), kind, days and folder (the one it came from). It adds 10 at most, apart, with their `t…` ids and "These are in the trash: offer to bring one back with trash_change". `files.thrown()` gives what is in the trash, and `trash.py` uses it too.
- **The trash**: `trash:///` has that of every disk, with `trash::orig-path` and `trash::deletion-date`; what a folder takes up is counted through `standard::target-uri`. Restoring is `file_changes.moved`, and its note in `info` goes; the folder it came from is made if it is missing and is not `forbidden`.
  Deleting goes one by one over those that Gate listed, looked at again (name and date): what came later stays. One that cannot be (a folder of somebody else's, or read-only) is said. Those that Willow does not read are in Gate as "and {count} that I do not read".

## The mail
`Gio.AppInfo.get_default_for_type("x-scheme-handler/mailto")`:
- None → `Refused`. Geary with no `~/.config/geary/*/geary.ini` (`account_*`, and `goa_*` for those of GNOME's Settings) → `Refused`: it asks for the account and the text is lost (seen). Geary closed → it is started first (`StartServiceByName`), and waited for: asked for a mail while it starts, it loses it (seen; facts.md).
- An app that also handles `https` (a browser) → the text goes to that page when it opens: after something private was read, it asks with a click, as `computer.address`.
- `mailto:{to}?subject=…&body=…`, `quote(…, safe="")` (the address, `safe="@"`), the lines with `%0D%0A`; `launch_uris`. `to` is one address or nothing; more than one, a `?` or a `&` → `Refused`; one with a word that was neither said in their last three sentences nor is in the memory → left empty, and said (AC28). `cc`, `bcc` and `attach` are never written. Geary is opened through D-Bus, so nothing is seen in the list of processes; an app that is not, as with any link.
- The answer: `It is open in their mail app. Nothing has been sent: the person reads it and presses Send.` Without an address, that too.

## The prompt
`prompt.talk`: "For real work (projects, code, installing, changing the system or files)" loses "installing" and gets "programs with a window you install yourself". A row in "What you can ask me" for programs, repairs, the trash and the mail. Nothing else: each tool says what it is for.

## What changes in the pages of 0.6
With the author's yes, in T2: `willow/spec.md` ("Safety", levels 3 to 5; K1; AC8, AC10 and AC13), `states.md` (the row of Gate; "Cards", 5), `plan.md` (the table, `Plan`, "Which card"). In each later task, its row.

## Versions and docs
Ubuntu 26.04: apt 3.2.2, snapd 2.78, polkit 127, appstream 1.1.2, gnome-autoar 0.4.5, Geary 46.0, CUPS 2.4.16. [pkexec](https://polkit.pages.freedesktop.org/polkit/pkexec.1.html), [snapd's REST API](https://snapcraft.io/docs/reference/development/snapd-rest-api/), [its copies](https://snapcraft.io/docs/snapshots/) (31 days; whether the person changed it only root can read, so Gate says "normally"), [binding by hand](https://www.kernel.org/doc/Documentation/ABI/testing/sysfs-bus-pci) ([also USB](https://lwn.net/Articles/143397/)), [RFC 6068](https://www.rfc-editor.org/rfc/rfc6068), [the trash](https://specifications.freedesktop.org/trash/latest/).

## How it is tested
- **Unit**: `kinobu-care` whole on `FakeSystem`, with each order made wrong in each way; the two refusals (Willow's and root's) with the same table of cases; `pkexec`, the store and `appstreamcli` pretended.
- **The VM**: `tests/vm/care.sh`: the password typed, refused and left; a program of each place in and out; a power cut while it installs, then `packages`; a stopped printer; the sound; the connection; both completely, and a USB network card. Not there: Bluetooth and a Wi-Fi (the author's computer).
- **The evals**: their rows (T11) and what the tools cost, measured again.
- **The look**: `tests/desktop/shots.sh`, Gate's four and the capsule's three, light and dark.

## Risks
- **Pressing yes without reading**: the fewer times Gate comes, the better it is read. That is why what can be undone or breaks nothing stays on the card.
- A program of Ubuntu's that is old or bad is installed all the same: Gate says where it comes from, not whether it is good.
- `kinobu-care` is one more thing that runs as root: four orders, no free text, and it takes no path.
- **Letting a driver go and giving it back rests on each driver doing it well**, and only those of the test VM were tried. If one does not, that device is out until the computer is restarted: that is why it comes second, and says so.
- 36 tools: the model may choose worse. The evals say it before it is finished; if it does, `trash_look` and `trash_change` are one, or `archive` goes into `files_change`.
- What a search in the store says (names, descriptions) is written by anybody: it is `outside`, and what is installed is an id, never a text.
