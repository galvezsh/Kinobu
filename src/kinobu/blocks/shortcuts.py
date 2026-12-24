"""Block "shortcuts": the keyboard shortcuts (Kinobu's keys win), the Super+K cheat sheet's data and the
welcome tour (Sprout) in the app grid; welcome_once() opens the tour after the first setup."""

import os
from collections.abc import Iterator

from kinobu import APP_ID
from kinobu.blocks.common import render, system_file, user_file
from kinobu.engine.step import Block, Change, Ctx, Heading, Step
from kinobu.system.dconf import from_gvariant, gv_string, gv_text, to_gvariant

MEDIA = "/org/gnome/settings-daemon/plugins/media-keys"
# (group, accelerators, action, target). The first accelerator is the main one. target: "launch:<what>"
# (kinobu-launch), a dconf key, or "" (GNOME's own, only listed). A new "launch:" goes at the end: its place among
# them is its name in GNOME's settings, where the person may have given another key to one of before.
# The rule that Trail teaches (apps/keys.py, RULES; specs/shortcuts): Super+Shift + letter opens an app, and with S, R and T
# takes something from the screen; Super+Ctrl + letter, a page of Settings; Super+Alt + letter, mute.
SHORTCUTS = (
    ("Apps", "<Super>Return", "Terminal (maximised)", "launch:terminal"),
    ("Apps", "<Super>e <Super><Shift>f", "File manager", "launch:files"),
    ("Apps", "<Super>b <Super><Shift>b", "Web browser", "launch:browser"),
    ("Apps", "<Super><Shift>Return <Super><Shift>a", "AI agent in a terminal", "launch:agent"),
    ("Apps", "<Primary><Shift>Escape", "System monitor", "launch:monitor"),
    ("Apps", "<Super>space", "Voice dictation (Handy)", "launch:dictation"),
    ("Apps", "<Super><Shift>space", "Talk to Willow (voice assistant)", "launch:voice"),
    ("Apps", "<Super>period", "Emoji and special characters", "launch:emoji"),
    ("System", "<Super>r <Alt>F2", "Run a command", "/org/gnome/desktop/wm/keybindings/panel-run-dialog"),
    ("System", "<Super>i", "Settings", f"{MEDIA}/control-center"),
    ("System", "<Super>m", "Quick settings menu", "/org/gnome/shell/keybindings/toggle-quick-settings"),
    ("System", "<Super><Alt>k <Super><Alt>m", "Mute the microphone (on/off)", f"{MEDIA}/mic-mute"),
    ("System", "<Super><Alt>a", "Mute the sound (on/off)", f"{MEDIA}/volume-mute"),
    ("System", "<Super>n", "Notifications", "/org/gnome/shell/keybindings/toggle-message-tray"),
    ("System", "<Super>v", "Clipboard history", "/org/gnome/shell/extensions/clipboard-indicator/toggle-menu"),
    ("System", "<Super><Shift>s Print", "Screenshot", "/org/gnome/shell/keybindings/show-screenshot-ui"),
    ("System", "<Super><Shift>r <Primary><Shift><Alt>r", "Record the screen", "/org/gnome/shell/keybindings/show-screen-recording-ui"),
    ("System", "<Super><Primary>space", "Change the keyboard's language", ""),             # in RELEASES
    ("System", "<Super>l", "Lock screen", f"{MEDIA}/screensaver"),
    ("System", "<Super>k", "Show this shortcut list", "launch:keys"),
    ("System", "<Super>F1", "Help: the welcome tour (Sprout)", "launch:welcome"),
    ("System", "<Super>", "Activities overview", ""),
    ("System", "<Super>a", "All apps", ""),
    ("Windows", "<Super>q <Super>w <Alt>F4", "Close window", "/org/gnome/desktop/wm/keybindings/close"),
    ("Windows", "<Super>f", "Full screen", "/org/gnome/desktop/wm/keybindings/toggle-fullscreen"),
    ("Windows", "<Super>h", "Minimise window", "/org/gnome/desktop/wm/keybindings/minimize"),
    ("Windows", "<Super>d", "Show desktop", "/org/gnome/desktop/wm/keybindings/show-desktop"),
    ("Windows", "<Super>Up", "Maximise window", ""),
    ("Windows", "<Super>Down", "Restore window size", ""),
    ("Windows", "<Super>Left", "Snap to left half", ""),
    ("Windows", "<Super>Right", "Snap to right half", ""),
    ("Windows", "<Alt>Tab", "Switch windows", ""),
    ("Windows", "<Super>1", "Open the 1st dock app (1–9)", ""),
    ("Workspaces", "<Super>Page_Up <Super><Primary>Left <Primary><Alt>Left", "Previous workspace",
     "/org/gnome/desktop/wm/keybindings/switch-to-workspace-left"),
    ("Workspaces", "<Super>Page_Down <Super><Primary>Right <Primary><Alt>Right", "Next workspace",
     "/org/gnome/desktop/wm/keybindings/switch-to-workspace-right"),
    ("Workspaces", "<Super><Shift>Page_Up", "Move window to previous workspace",
     "/org/gnome/desktop/wm/keybindings/move-to-workspace-left"),
    ("Workspaces", "<Super><Shift>Page_Down", "Move window to next workspace",
     "/org/gnome/desktop/wm/keybindings/move-to-workspace-right"),
    # Ptyxis' defaults (the rule: the browser's shortcut + Shift), only listed
    ("Terminal", "<Primary><Shift>t", "New tab", ""),
    ("Terminal", "<Primary><Shift>n", "New window", ""),
    ("Terminal", "<Primary><Shift>w", "Close tab", ""),
    ("Terminal", "<Primary><Shift>q", "Close window", ""),
    ("Terminal", "<Primary><Shift>c", "Copy", ""),
    ("Terminal", "<Primary><Shift>v", "Paste", ""),
    ("Terminal", "<Primary><Shift>f", "Search", ""),
    ("Terminal", "<Primary><Shift>a", "Select all", ""),
    ("Terminal", "<Primary>r", "Find what you typed before", ""),                          # fzf, files/shell/bashrc.sh
    ("Terminal", "<Primary>t", "Put a file in the line", ""),
    ("Terminal", "<Primary>Page_Up <Primary>Page_Down", "Previous / next tab", ""),
    ("Terminal", "<Alt>1", "Go to tab 1–9", ""),
    ("Terminal", "<Primary>question", "All terminal shortcuts", ""),
    ("Apps", "<Super><Shift>e", "Mail", "launch:mail"),
    ("Apps", "<Super><Shift>c", "Calendar", "launch:calendar"),
    ("Apps", "<Super><Shift>m", "Music", "launch:music"),
    ("Apps", "<Super><Shift>n", "Text editor", "launch:editor"),
    ("Settings", "<Super><Primary>a", "Sound", "launch:settings sound"),
    ("Settings", "<Super><Primary>b", "Bluetooth", "launch:settings bluetooth"),
    ("Settings", "<Super><Primary>n", "Network", "launch:settings network"),
    ("Settings", "<Super><Primary>d", "Displays", "launch:settings display"),
    ("Settings", "<Super><Primary>p", "Power", "launch:settings power"),
    ("Settings", "<Super><Primary>t", "Themes (Seasons)", "launch:themes"),
    ("System", "<Super><Shift>t", "Copy the text of the screen", "launch:text"),
)
GROUPS = ("Apps", "System", "Settings", "Windows", "Workspaces", "Terminal")        # as they are listed
# GNOME defaults that clash with the shortcuts above: (dconf key, new value)
RELEASES = (
    ("/org/gnome/shell/keybindings/focus-active-notification", "@as []"),          # was Super+N
    (f"{MEDIA}/help", "@as []"),                                                   # GNOME Help, was Super+F1
    ("/org/gnome/desktop/wm/keybindings/switch-input-source", "['<Super><Primary>space', 'XF86Keyboard']"),  # was Super+Space
    ("/org/gnome/desktop/wm/keybindings/switch-input-source-backward", "['<Shift>XF86Keyboard']"),
    ("/desktop/ibus/panel/emoji/hotkey", "['<Super>semicolon']"),                  # IBus emoji, was Super+. too
    ("/org/gnome/shell/extensions/dash-to-dock/shortcut", "@as []"),               # dock numbers, was Super+Q
    ("/org/gnome/shell/extensions/dash-to-dock/shortcut-text", "''"),
)
KEY_FOLDERS = ("/org/gnome/desktop/wm/keybindings/", "/org/gnome/shell/keybindings/", "/org/gnome/mutter/keybindings/",
               "/org/gnome/mutter/wayland/keybindings/", f"{MEDIA}/")
KEY_NAMES = {"Return": "Enter", "Escape": "Esc", "space": "Space", "Page_Up": "PgUp", "Page_Down": "PgDn",
             "Print": "PrtSc", "question": "?", "period": ".", "Left": "←", "Right": "→", "Up": "↑", "Down": "↓"}
MODIFIERS = {"super": "Super", "shift": "Shift", "primary": "Ctrl", "control": "Ctrl", "alt": "Alt"}


# --- accelerators ---
def split_accel(accel: str) -> tuple[list[str], str]:
    """("<Super><Shift>Page_Up") → (["super", "shift"], "Page_Up")."""
    mods = []
    while accel.startswith("<") and ">" in accel:
        mod, accel = accel[1:].split(">", 1)
        mods.append(mod.lower())
    return mods, accel


def pretty(accel: str) -> str:
    """"<Super><Shift>Page_Up" → "Super + Shift + PgUp"."""
    mods, key = split_accel(accel)
    parts = [MODIFIERS.get(m, m.title()) for m in mods]
    if key:
        parts.append(KEY_NAMES.get(key, key.upper() if len(key) == 1 else key))
    return " + ".join(parts)


def pretty_all(accels: str) -> str:
    """Every accelerator of a shortcut: "Super + Q  or  Alt + F4"."""
    return "  or  ".join(pretty(a) for a in accels.split())


def accel_id(accel: str) -> str:
    """A form that compares: modifiers lower case and sorted, <Primary> = <Control>."""
    mods, key = split_accel(accel)
    mods = sorted("control" if m == "primary" else m for m in mods)
    return "+".join([*mods, key.lower()])


# --- dconf values ---
def custom_path(n: int, key: int = 0) -> str:
    """Kinobu's own custom shortcut folder (its namespace keeps the user's own). GNOME gives each one a single key: the
    others of the same shortcut have their own folder."""
    return f"{MEDIA}/custom-keybindings/{APP_ID}-{n}{f'-{key + 1}' if key else ''}/"


def theirs(ctx: Ctx, key: str) -> bool:
    """True when the person changed this key after Kinobu set it. One that they deleted in Settings, or put back to GNOME's own,
    an update leaves so; an install brings it again, which is how to have all of Kinobu's back."""
    return ctx.sys.dconf.theirs(key, emptied=ctx.updating)


def wanted(ctx: Ctx) -> dict[str, str]:
    """Every dconf value of the shortcut table (the releases first)."""
    values = dict(RELEASES)
    launcher = ctx.paths.command("kinobu-launch")
    ours: list[str] = []
    launched = 0
    for _, accels, action, target in SHORTCUTS:
        keys = accels.split()
        if target.startswith("launch:"):
            for which, key in enumerate(keys):
                path = custom_path(launched, which)
                values[path + "name"] = gv_string(action)
                values[path + "command"] = gv_string(f"{launcher} {target[7:]}")
                values[path + "binding"] = gv_string(key)
                if ctx.sys.dconf.read(path + "binding") or not theirs(ctx, path + "binding"):        # deleted: not listed either
                    ours.append(path)
            launched += 1
        elif target:
            values[target] = to_gvariant(keys)
    now = from_gvariant(ctx.sys.dconf.read(f"{MEDIA}/custom-keybindings"))
    listed = [p for p in now if f"/{APP_ID}-" not in p] + ours
    values[f"{MEDIA}/custom-keybindings"] = to_gvariant(now if sorted(now) == sorted(listed) else listed)      # its order says nothing
    return values


def keys(ctx: Ctx) -> list[str]:
    """The GNOME settings this block writes."""
    return list(wanted(ctx))


def missing(ctx: Ctx) -> dict[str, str]:
    """What is not as the table says. A key that the person changed after Kinobu set it is theirs; the list of the custom
    ones is not: it has theirs too, and Kinobu's are put next to them."""
    shared = f"{MEDIA}/custom-keybindings"
    return {key: value for key, value in wanted(ctx).items()
            if ctx.sys.dconf.read(key) != value and (key == shared or not theirs(ctx, key))}


def owned_keys(ctx: Ctx) -> tuple[set, set[str]]:
    """The keys that are Kinobu's now, but for the ones that the person gave something else, and the settings that hold them."""
    owned, targets, launched = set(), set(), 0
    for _, accels, _action, target in SHORTCUTS:
        if target.startswith("launch:"):
            owned.update({accel_id(a) for which, a in enumerate(accels.split())
                          if not theirs(ctx, custom_path(launched, which) + "binding")})
            launched += 1
        elif target:
            targets.add(target)
            if not theirs(ctx, target):
                owned.update({accel_id(a) for a in accels.split()})
    return owned, targets


def bindings(ctx: Ctx, folder: str) -> Iterator[tuple[str, list[str]]]:
    """Each setting of a folder that has keys, with them."""
    section = ""
    for line in ctx.sys.dconf.dump(folder).split("\n"):
        if line.startswith("[") and line.endswith("]"):
            section = "" if line == "[/]" else line[1:-1] + "/"
        elif "=" in line and not line.startswith(("name=", "command=", "custom-keybindings=")):
            key, _, value = line.partition("=")
            yield folder + section + key, [gv_text(value)] if key == "binding" else from_gvariant(value)


def taken(ctx: Ctx) -> list[tuple[str, list[str], list[str]]]:
    """Other bindings that use one of Kinobu's keys: (dconf key, keys kept, keys lost)."""
    owned, targets = owned_keys(ctx)
    found = []
    for path, keys in (one for folder in KEY_FOLDERS for one in bindings(ctx, folder)):
        lost = [key for key in keys if key and accel_id(key) in owned]
        if lost and path not in targets and f"/custom-keybindings/{APP_ID}-" not in path:
            found.append((path, [key for key in keys if key not in lost], lost))
    return found


def owner(accel: str) -> str:
    """The action of Kinobu's that owns a key."""
    return next(a for _, accels, a, t in SHORTCUTS if t and accel_id(accel) in {accel_id(x) for x in accels.split()})


def free_keys(c: Ctx) -> None:
    """Kinobu's keys win: other bindings lose them (the user's own custom shortcuts with a warning)."""
    for path, kept, lost in taken(c):
        if path.endswith("/binding"):
            name = gv_text(c.sys.dconf.read(path[: -len("binding")] + "name")) or path
            c.sys.dconf.write(path, "''")
            c.ui.warn(f'Your shortcut "{name}" used {pretty(lost[0])}, now Kinobu\'s "{owner(lost[0])}": give it '
                      "other keys in Settings > Keyboard")
        else:
            c.sys.dconf.write(path, to_gvariant(kept) if kept else "@as []")
            c.ui.info(f"{pretty(lost[0])} taken from {path.rsplit('/', 1)[-1]} for Kinobu")


def apply_shortcuts(c: Ctx) -> None:
    """Write the table, drop Kinobu's old custom shortcuts beyond it, free the keys."""
    with c.sys.dconf.together():
        c.sys.dconf.write_all(missing(c))
        n = sum(1 for s in SHORTCUTS if s[3].startswith("launch:"))
        while c.sys.dconf.read(custom_path(n) + "binding"):
            c.sys.dconf.reset(custom_path(n))
            n += 1
        free_keys(c)


def cheat_sheet() -> str:
    """The Super+K window's data: group, keys and action, one shortcut per line."""
    rows = sorted(SHORTCUTS, key=lambda row: GROUPS.index(row[0]))
    return "".join(f"{group}\t{pretty_all(accels)}\t{action}\n" for group, accels, action, _ in rows)


def shortcuts_step() -> Step:
    """The shortcut table applied."""

    def check(c: Ctx) -> Change | None:
        """Any value different, or a key used elsewhere → a change."""
        if missing(c) or taken(c):
            return Change(f"{len(SHORTCUTS)} shortcuts ready (Super+K shows them all)")
        return None

    return Step("shortcuts.table", f"{len(SHORTCUTS)} shortcuts ready (Super+K shows them all)", check,
                apply_shortcuts)


# --- the welcome tour ---
WELCOME = f".config/autostart/{APP_ID}-welcome.desktop"      # in the home folder


def welcome_once(ctx: Ctx):
    """After the first setup the tour opens once: now when nothing needs a restart, at the next login
    otherwise (an autostart entry the window deletes when it is closed)."""
    yield Heading("Welcome tour")
    yield user_file("shortcuts.welcome-once", str(ctx.paths.home / WELCOME),
                    lambda c: render("apps/welcome-autostart.desktop", LAUNCHER=c.paths.command("kinobu-launch")),
                    "The welcome tour opens once", done="The welcome tour opens once")

    def open_now(c: Ctx) -> None:
        """Open it now when the desktop is there and nothing waits for a restart."""
        if not c.ui.report.reboots and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
            c.sys.proc.spawn([str(c.paths.command("kinobu-launch")), "welcome"])
            c.ui.info("The welcome tour is open")
        else:
            c.ui.info("The welcome tour opens at your next login")

    yield Step("shortcuts.welcome-open", "The welcome tour", lambda c: Change("The welcome tour"), open_now,
               always=True, optional=True, failed="The welcome tour could not be opened")


def steps(ctx: Ctx):
    """The block's steps."""
    if ctx.sys.system_writes:
        yield Heading("Shortcut list and welcome tour")
        yield system_file("shortcuts.sheet", str(ctx.paths.data / "shortcuts.tsv"), lambda c: cheat_sheet(),
                          "The Super+K list is ready")
        yield system_file("shortcuts.welcome", str(ctx.paths.applications / "os.kinobu.Welcome.desktop"),
                          lambda c: render("apps/welcome.desktop", LAUNCHER=c.paths.command("kinobu-launch")),
                          "The welcome tour opens with Super+F1")
    yield Heading("Keyboard shortcuts")
    if not ctx.sys.dconf.available():
        ctx.ui.warn("No desktop session: the shortcuts were not applied (kinobu update puts them, from the GNOME desktop)")
        return
    yield shortcuts_step()


BLOCK = Block("shortcuts", "Keyboard shortcuts", "Shortcuts for apps, windows and workspaces (Super+K lists them)",
              steps, update_desc="The keyboard shortcuts, the list and the welcome tour", extra=True)
