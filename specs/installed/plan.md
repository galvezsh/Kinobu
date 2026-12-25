# The list of what Kinobu installed — how
Part of [spec.md](spec.md). Names, signatures and data here are decided.

## Pieces
| Piece | What |
|---|---|
| `src/kinobu/system/ledger.py` (new) | `Item`, `Ledger`: the two lists, recording, saving |
| `src/kinobu/adopt.py` (new) | `adopt(ctx)`: the list rebuilt from the computer (AC8) |
| `src/kinobu/listing.py` (new) | `show(ctx, everything)`: `kinobu list` |
| `src/kinobu/system/{__init__,files,apt,dconf}.py` | They record what they do; new methods for what the blocks did with bare commands |
| `src/kinobu/engine/{step,runner}.py` | `Step.program`; the runner saves the list after each step |
| `src/kinobu/catalogue.py` | `PROGRAMS`: the packages installed always, grouped and named |
| `src/kinobu/blocks/*.py` | Use the new methods; `program=` in the steps of a program |
| `src/kinobu/paths.py` | `system_list`, `user_list`, `own(path)` |
| `src/kinobu/cli.py` | `list [all]`; opens the list in `apply()` |

## The data
`$PREFIX/share/kinobu/data/installed.json` (root's, 0644) and `~/.local/state/kinobu/installed.json` (0600):
```json
{"format": 1, "items": [
  {"kind": "apt", "name": "code", "version": "0.5.0", "date": "2026-12-12", "sure": true, "program": "vscode"},
  {"kind": "setting", "name": "/org/gnome/mutter/dynamic-workspaces", "version": "0.5.0", "date": "2026-12-12", "sure": true,
   "program": "", "was": null, "now": "false"}
]}
```
`version`: the Kinobu that **first** added it (or the older one kept beside it: [../rollback/spec.md](../rollback/spec.md), D5). `date`: that day, `""` when rebuilt. An item is found by `(kind, name)`.

| kind | name | Besides | List | Recorded by | Gone from the computer when |
|---|---|---|---|---|---|
| `file` | path | `sha256` of the last write, `there`, `made` | by path | `Files.put`, `put_user` | the path is missing |
| `tree` | path | `there`, `made` | by path | `Files.install_tree`, and `record` for the font and Oh My Bash | the path is missing |
| `link` | path | `target`, `there`, `made` | by path | `Files.link`, `link_user` | it is not a link to `target` |
| `block` | path | `begin`, `end`, `created`, `made` | user | `Files.block` | `begin` is not in the file |
| `json` | path | `created`, `made`, `keys`: `{"a.b": {was, now}}` or `{"a.b": {added, taken}}` | user | `Files.edit_json` | the file is missing |
| `setting` | dconf key | `was`, `now` (dconf's text, `null` = not set), or `added`, `taken`; `look` | user | `Dconf.write`, `load`; the look's step | never |
| `apt` | package | | system | `Apt.install` | it is not installed |
| `snap` | snap | | system | `System.snap_install` | it is not in `all_snaps()` |
| `tool` | `claude`, `ollama`, `uv` | | `ollama` system, the rest user | `ai.claude_step`, `ai.ollama_step`, `ai.uv` | `ai.has()` does not find it |
| `extension` | uuid | | user | `desktop.extension_step` | its folder is missing |
| `unit` | `system:`, `user:` or `global:` + unit | `was`, `now` (`enabled`, `disabled`, `masked`) | `user:` user, the rest system | `System.unit` | the state is not `now` |
| `group` | `<user>:<group>` | | system | `System.join_group` | the user is not in it |
| `arch` | `i386`: Ubuntu may install the packages of another architecture (since 0.8.1) | | system | `Apt.allow`, only when it was not allowed | dpkg does not say it |
| `choice` | `browser`, `npm-prefix` | `was`, `now` | user | `System.choose` | the value is not `now` |
| `gone` | package taken out | | system | `Apt.remove` | it is installed again |
| `out` | `kind:name` of what somebody else took out | what that had | both | `Ledger.prune` (not after a run that was cut) | it is there again, or Kinobu puts it |
| `driver` | package | | system | `drivers.install` | it is not installed |

- `there: true`: the path existed before and was not in the list (D5). `made`: the topmost folder that did not exist and was created for it, `""` when none.
- `created: true`: the file did not exist before Kinobu wrote its block or key.
- **Not recorded**: anything inside Kinobu's own folders, which go whole: `Paths.own(path) -> bool` is true under `system_dir`, `$PREFIX/lib/kinobu`, `config`, `user_data`, `state` and
  `~/.cache/kinobu`; and the `*.kinobu.bak` copies. The list's own file is inside one of them, so writing it never records itself.

### Values and shared lists
- Single value: the first time, `was` = the value before, `now` = the value after, **read back** (`dconf read` may print it in another form than it was written). Later only `now` changes.
- Shared list: `added` and `taken` are lists of items. On each write, with `new_items = after − before` and `lost = before − after` (order kept):
  `added = (added − lost) + (new_items not in taken)`; `taken = (taken − new_items) + (lost not in the added from before)`; no item twice. One function, `merge(entry, before, after) -> None`, in `ledger.py`.
- Shared keys, `dconf.SHARED`: `/org/gnome/shell/enabled-extensions`, `/org/gnome/shell/disabled-extensions`, `…/media-keys/custom-keybindings`, `/org/gnome/desktop/app-folders/folder-children`. In JSON: every list under `hooks.`
  (its items are compared as JSON text). Any other list is a single value.

## Interfaces
```python
# system/ledger.py
FORMAT = 1
@dataclass
class Item:
    kind: str; name: str; version: str; date: str
    sure: bool = True; program: str = ""
    data: dict = field(default_factory=dict)          # the "Besides" column; in the JSON it is flat

class Ledger:
    program: str = ""                                  # the running step's; the Runner sets it
    def __init__(self, files: Files) -> None           # closed: nothing is recorded until open()
    def open(self, paths: Paths, version: str, writing: bool) -> set[str]   # reads both; the missing ones: "system", "user"
    def record(self, kind: str, name: str, *, user: bool, **data) -> Item | None   # None while closed; an item already there keeps version, date, was, program
    def find(self, kind: str, name: str) -> Item | None
    def items(self, *kinds: str) -> list[Item]         # both lists, in the order they were added
    def drop(self, item: Item) -> None
    def prune(self, gone: Callable[[Item], bool]) -> None               # AC7
    def forget(self, part: str) -> None                # "system" or "user": deletes that list's file and writes it no more (../remove/)
    def save(self) -> None                             # writes only what changed, and only when writing; the system's only with system writes
```
- `System.__init__` makes `self.ledger = Ledger(self.files)` and gives it to `Files`, `Apt` and `Dconf` as `self.ledger`.
- Both lists are written with `Files.put_lasting` (the user's with mode `0o600`): next to its place, `fsync`, and only then its name.
- An item of a `kind` this version does not know (a newer Kinobu wrote it) is read and written back as it is.
- A list with a `format` this version does not know, or that is not such a JSON: renamed to `installed.json.broken` at the first `save()`, and `open` gives it as missing. It is rebuilt also where no version was set up yet: there was a list, so the computer is not fresh.

```python
# system/apt.py
def states(self, package: str) -> set[str]             # what dpkg says of one; all of them asked in one dpkg-query, until it writes again
def all_there(self) -> set[str]                        # every one that is there, the ones left halfway too
def install(self, names: list[str], deb: Path | None = None) -> None
def remove(self, names: list[str], purge: bool = False) -> dict[str, str]   # {} here; its guard comes with ../remove/ T1
# system/__init__.py (System)
def snap_install(self, name: str, *flags: str) -> None
def all_snaps(self) -> set[str]                        # the first column of one `snap list`, without its header
def unit(self, action: str, name: str, scope: str = "system", now: bool = False) -> None   # enable, disable, mask, unmask
def join_group(self, user: str, group: str) -> None
def choose(self, what: str, value: str) -> None        # "browser" (xdg-settings), "npm-prefix"
def choice(self, what: str) -> str                     # "browser": xdg-settings get; "npm-prefix": the prefix= line of ~/.npmrc, "" without one
```
- `Apt.install`: the names that are not installed are recorded (`program = catalogue.program_of(name) or ledger.program`) and saved **before** `apt-get install`; after it, also when it fails, those
  still missing are dropped. With `deb`, the file is what APT gets and `names` is the package inside it. `snap_install` and the tools do the same (AC6).
- `Apt.remove`: `gone` = `all_there()` before − after, recorded.
- `Files`: in each writing method, before writing: `was_there = exists(path)`, `made = self._first_missing(parent)`; after: `record`. `edit_json(path, change, record=True)`: compares the old and the new data, going down
  through objects (`"hooks.Stop"`), and records each key that differs. Handy's settings use `record=False`: they are Handy's.
- `ini_values` moves from `blocks/desktop.py` to `system/dconf.py`. `reset(path)` takes the items under it off the list.

```python
# engine/step.py
program: str = ""            # Step: the program this belongs to: it stays or goes with it
# engine/runner.py, in step(), around apply()
ledger.program = step.program
try: step.apply(ctx)
finally: ledger.program = ""; ledger.save()
```
- The look: `look.apply` records first, for every key of `theme.SETTINGS_KEYS` (new constant in `look/base.py`: the dconf keys the engine writes) that is not in the list, a `setting` with `look: true`, `was` = its value
  now and no `now`. The keys: `/org/gnome/desktop/interface/` + `color-scheme accent-color gtk-theme icon-theme cursor-theme font-name document-font-name monospace-font-name`;
  `/org/gnome/desktop/wm/preferences/button-layout`; `/org/gnome/desktop/background/` + `picture-uri picture-uri-dark picture-options`; `/org/gnome/desktop/screensaver/` + `picture-uri picture-options`; `/org/gnome/Ptyxis/interface-style`;
  `/org/gnome/shell/extensions/workspace-wallpapers/workspace-wallpapers`; `/org/gnome/shell/extensions/blur-my-shell/popup/preserve-shell-theme`; `/org/gnome/shell/extensions/blur-my-shell/appfolder/style-dialogs`. The palette of each terminal profile is not recorded (../remove/plan.md); the profile itself is, as a
  normal setting, by `shell.ptyxis-profile`.

### Programs (`catalogue.py`)
```python
@dataclass(frozen=True)
class Program:
    """Software Kinobu installs without asking, as a person would name it."""
    id: str; name: str; desc: str
    packages: tuple[str, ...] = ()
    only_kinobu: bool = False            # nobody uses it once Kinobu is gone
```
| id | name | packages | only_kinobu |
|---|---|---|---|
| `cli` | Command line tools | curl wget git jq unzip fastfetch ripgrep fd-find gh | |
| `devbase` | Development base | build-essential nodejs npm python3-pip python3-venv python-is-python3 | |
| `gnomeapps` | GNOME apps | gnome-contacts gnome-calendar gnome-weather gnome-clocks gnome-calculator gnome-characters | |
| `geary` | Geary (mail) | geary | |
| `helpers` | System helpers | wireguard libfuse2t64 vulkan-tools mesa-utils | |
| `handy` | Handy (dictation) | handy ydotool | |
| `java` | Java (GraalVM) | (a folder in `/opt/java`) | |
| `uv` | uv (Python tools) | (a tool) | |
| `extensions` | GNOME extensions | gnome-shell-extensions gnome-shell-ubuntu-extensions gnome-browser-connector, and the `extension` items | yes |
| `looks` | Icons, cursors and fonts of the themes | papirus-icon-theme numix-icon-theme-circle elementary-icon-theme bibata-cursor-theme breeze-cursor-theme fonts-inter fonts-jetbrains-mono | yes |
| `screentext` | Text from the screen | tesseract-ocr tesseract-ocr-script-latn python3-zbar | yes |
| `support` | What Kinobu's own apps use | playerctl brightnessctl libgio-2.0-dev-bin python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-gudev-1.0 ca-certificates gnupg ubuntu-drivers-common | yes |

- `APT_PACKAGES` of `blocks/apps.py` is built from this table (`catalogue.base_packages()`: every package but `handy` and the ones other blocks install: `gir1.2-gudev-1.0`, `ca-certificates`, `gnupg`, `ubuntu-drivers-common`),
  so a package is written once.
- `program_of(package) -> str`: the id in `PROGRAMS`, or of the software of the menus whose `source` names it (and `lm-studio` → `lmstudio`, which the block `ai` installs), `""` otherwise. `program_name(id)`, `program_desc(id)`: from either; an unknown id gives the id.
- Steps with `program`: `apps.repo.*`, `apps.snap.*` (`snap_step(software_id, spec)`), `apps.deb.*`, `apps.browser.*` and the tools: the software's id; `apps.handy*`, `services.uinput`, `services.ydotool`, `services.ydotool-retry`: `handy`;
  `apps.graalvm`: `java`; `ai.uv`: `uv`; `ai.npm-prefix`: `devbase`; `desktop.geary`: `geary`; `desktop.ext.*`: `extensions`.

## In a run
`cli.apply()`, after the lock and sudo and before the first block: `missing = ledger.open(paths, VERSION, writing=True)`; `adopt(ctx, part)` for each missing part that Kinobu had already set up (`system`: there is a
`system_version` file; `user`: a `user_version` one); `ledger.prune(gone)` with the last column of the table (packages with `all_there()`); `ledger.save()`. A fresh computer has no version files: its lists start empty, and what
is there is the person's. `plan` and `list` do the same with `writing=False`.

## Rebuilding it (`adopt.py`)
`adopt(ctx: Ctx, part: str) -> None` records the kinds of that list (the column "List" above) with `version` = the text of its version file and `date=""`:
| What | Sure | `was` |
|---|---|---|
| Files, trees, links and units with Kinobu's names: the wrappers (`TOOLS`), the two autostart entries, `V3_FILE` and `UINPUT_RULE` with Kinobu's text, `os.kinobu.*` launchers and icons, the Show Apps icon twice, the units, the extension, the packs whose mark is there (their folders and the mark), `~/.config/autostart/kinobu-welcome.desktop`, `Kinobu-Settings.directory`, `kinobu-retry.conf`, skills' links to `SYSTEM_DIR/skills` | yes | |
| Files with Kinobu's content: a vendor source equal to what `repo_step` writes, with its key; fastfetch's config and the subagent with "Managed by Kinobu"; `geary-autostart.desktop` equal to Geary's; the JetBrains font files equal to the template | yes | |
| The blocks with Kinobu's marks in `~/.bashrc` and `~/.claude/CLAUDE.md`; `created: false` | yes | |
| JSON: Claude Code's `hooks.*` that are Kinobu's (`is_ours`), `verbose` false, `outputStyle` "Concise"; VS Code's font when it is Kinobu's | yes | not set |
| `~/.oh-my-bash`, the Nerd Font's folder, `/opt/java/graalvm-jdk-*` | yes | |
| Packages of `PROGRAMS` and of the menus that are installed **and marked manual** (`apt-mark showmanual`: what came with Ubuntu is automatic), snaps of the menus, `claude`, `uv`, `ollama`, the extensions of `EGO_EXTENSIONS` | **no** | |
| `openvpn` disabled | yes | `enabled` |
| `browser` when it is one of `BROWSERS`; `npm-prefix` when it is `~/.local` | yes | `firefox_firefox.desktop`; `""` |
| Settings: every key of `keys(ctx)` of the blocks `desktop`, `shell`, `own`, `shortcuts` and of `theme.SETTINGS_KEYS` (`look`), whose value now is not the one in the oldest `dconf-*.ini` | yes | from that file; not there → `null` |
- `keys(ctx) -> list[str]` is new in those four blocks: the dconf keys their steps write (the steps use the same functions). For the shared lists: `added` = Kinobu's items that are there now and not in the file; `taken` = the file's items of
  Kinobu's own lists that are gone.
- `arch` is found again, not sure, when `steam-launcher` is there and somebody asked for it.
- Not rebuilt, because it cannot be known: `group`, `gone`, `driver`, `there`, `made`.

## The screen (`kinobu list`)
`ui.section` and `ui.fact(label, detail)`; a group without items is not shown; no banner; the words are these:
| Section | Lines |
|---|---|
| `What Kinobu <version> has put on this computer` | Only the title |
| `Programs` | The program's name · its packages when there is more than one, `snap` for snaps · the date (`12 Dec 2026`) |
| `Programs that may be older than Kinobu` | The same, the not sure ones |
| `GNOME extensions` | One line: the uuids without what follows the `@` |
| `Changed in the system` | `openvpn · turned off`, `ydotool · turned on`, `Default browser · Google Chrome`, `npm · global tools in ~/.local`, `32-bit programs · Ubuntu may install them`, `Groups · adm (reads the system logs)` |
| `Taken out of Ubuntu` | The packages · `sudo apt install <them>` brings them back |
| `Drivers` | The packages |
| `Kinobu's own` | `<n> files for every user, <n> files and <n> settings of yours` · `kinobu list all shows them` |
`list all` ends with `Files for every user`, `Your files` (paths with `~`) and `Your settings` (`key · was → now`; `(not set)` for `null`; shared lists `+ item`, `− item`).
Without any item: `Kinobu has not installed anything on this computer.` With the list rebuilt on the spot (AC12), a first note: `This list was made from what is on the computer now: the next kinobu update writes it down.`

## Risks
| Risk | Answer |
|---|---|
| A block goes round `system/` with a bare command | AC5's test compares the whole simulated computer before and after |
| A save per step makes the run slower | `save()` only writes when something changed; one `sudo install` takes milliseconds |
| The tests' fakes skip the recording | `FakeDconf` becomes a subclass of `Dconf` that replaces `read`, `_set`, `_unset` and `dump`; `FakeApt` replaces `get`, `states`, `all_there` and `simulate` |

## Versions and docs
Python 3.12 and later, standard library. `dpkg-query`, `apt-mark`, `dconf`, `snap` as in Ubuntu 26.04: facts.md, "Taking Kinobu out" (2026-12-12).

## Since 0.7.0 (2026-12-23, the whole review)
- **Each list holds only what is its own** (`KINDS`, `SCOPES`, `belongs` in `system/ledger.py`): the person's never says anything of the whole computer, and a line
  whose data is not of its type is not read. A kind that this version does not know is a newer one's and is kept. A path where Kinobu writes nothing is left alone, and said.
- **Written before it is done** (`announced`, `noted`), and taken out if it is not there after all.
- **`"running": "<run>"`** in the file while a run works (`Ledger.begin`, `end`). A run that dies leaves it, and the next one looks for what is not in the list
  (`adopt.complete`), its settings against the copy that the cut run made (`dconf-<run>.ini`).
- **A list made again from the computer has no dates**: what it says was "there" before is Kinobu's (`undo.older`).
- **What cannot be known stays in the list**: snapd, systemd or dpkg that do not answer do not mean that everything is gone.
- Tried: an install of the pretend computer cut after each of its 1,337 changes, by a power cut and by Ctrl+C, done again and removed. What is left of a cut: an
  empty folder now and then, and the state a service had before said as unknown.
