"""Willow's hands on the settings: sound, music, the look, gestures, the radios, a page of Settings, a reminder.
Each thing is done by the code that already did it (`kinobu-do`, Seasons' engine, Ripple) and undone only if
nobody has changed it since."""

import difflib
import re
import threading
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from gi.repository import Gio

from kinobu.apps import ripple_settings as ripple
from kinobu.apps import theme as engine
from kinobu.apps.i18n import texts
from kinobu.tools import do
from kinobu.willow.files import forbidden, reachable
from kinobu.willow.settings import LANG, t
from kinobu.willow.tools import ASK, DO, Done, Plan, Refused, Tool, from_outside, plain, takes

if TYPE_CHECKING:
    from kinobu.willow.desk import Desk

CHANGED = "It has changed since. Nothing was touched."
PICTURES = (".jpg", ".jpeg", ".png", ".webp", ".avif", ".jxl", ".heic", ".svg")
BACKGROUNDS = Path("/usr/share/backgrounds")
POWER_MODES = ("power-saver", "balanced", "performance")
LOOKING = threading.RLock()                    # one change of the look at a time: each takes seconds
# What a theme writes in GNOME, and the person may have chosen in GNOME's own Settings instead of in Seasons
WORN = (("org.gnome.desktop.interface", ("color-scheme", "accent-color", "gtk-theme", "icon-theme", "cursor-theme", "font-name",
                                         "document-font-name", "monospace-font-name")),
        ("org.gnome.desktop.wm.preferences", ("button-layout",)), ("org.gnome.Ptyxis", ("interface-style",)))
PICTURE = (("org.gnome.desktop.background", ("picture-uri", "picture-uri-dark")),
           ("org.gnome.desktop.screensaver", ("picture-uri",)))      # without a wallpaper for each workspace
PROFILE = ("org.gnome.Ptyxis.Profile", "/org/gnome/Ptyxis/Profiles/{}/")
FOLLOWS = ("gtk-theme", "icon-theme")          # GNOME itself may change these after the rest


def same(now: Callable[[], object], after: object) -> None:
    """Nothing is undone over what someone else did later."""
    if now() != after:
        raise Refused(CHANGED)


# --- By kinobu-do ----------------------------------------------------------------------------------
def did(action: str, *args: str) -> do.Did:
    """One action of kinobu-do; what it cannot do is refused, and so is one that says nothing."""
    try:
        done = do.ACTIONS[action](list(args))
    except do.Fail as error:
        raise Refused(f"{error}. Nothing was done.") from error
    if not done.text:
        raise Refused("It did not answer: it was not done.")
    return done


def by_do(what: str, action: str, *args: str) -> Done:
    """The same, with its undo: `what` is the value that changes, as `do.now` reads it."""
    done, after = did(action, *args), do.now(what)
    if not after or args[0] in ("on", "off", "mute", "unmute") and after[-1] != args[0]:
        raise Refused("It did not change: this computer does not let it, or has none.")

    def undo() -> str:
        """The value of before, if this one is still there."""
        same(lambda: do.now(what), after)
        return did(*done.before).text
    return Done(done.text, undo if done.before else None)


def worded(value: str) -> str:
    """A value in the person's words."""
    if value in ("up", "down"):
        return "+10 %" if value == "up" else "−10 %"
    return f"{value} %" if value.isdecimal() else t(f"is_{value}")


def switch(what: str, name: str) -> Callable[[str], Plan]:
    """The setting of a switch of kinobu-do."""
    def prepare(value: str) -> Plan:
        """On or off; turning a radio off leaves things disconnected, so it asks."""
        if value not in ("on", "off"):
            raise Refused(f"{name}: on or off.")
        if what == "bluetooth" and not do.has_bluetooth():      # before its card
            raise Refused("This computer has no Bluetooth adapter. Nothing was done.")
        asks = what in ("wifi", "bluetooth") and value == "off"
        named = f"{t(f'set_{name}')}: {worded(value)}"
        return Plan(lambda _choice: by_do(what, what, value), level=ASK if asks else None,
                    say=t(f"ask_{what}_off") if asks else named, what=named, can_undo=True)
    return prepare


def brightness(value: str) -> Plan:
    """The screen's."""
    if value not in ("up", "down") and not (re.fullmatch(r"[0-9]{1,3}", value) and 1 <= int(value) <= 100):
        raise Refused("brightness: up, down or 1 to 100.")
    return Plan(lambda _choice: by_do("brightness", "brightness", value), f"{t('set_brightness')}: {worded(value)}")


# --- The look (Seasons) ----------------------------------------------------------------------------
def worn() -> list[tuple[Any, str, Any]]:
    """What GNOME has of the look: where, its key, and the value that somebody gave it (None: GNOME's own)."""
    places = [(engine.settings(schema), keys) for schema, keys in WORN]
    if not engine.extension_settings(*engine.WALLPAPERS_EXTENSION):
        places += [(engine.settings(schema), keys) for schema, keys in PICTURE]
    if terminal := engine.settings(WORN[-1][0]):
        places += [(Gio.Settings.new_with_path(PROFILE[0], PROFILE[1].format(one)), ("palette",))
                   for one in terminal.get_strv("profile-uuids")]
    return [(place, key, place.get_user_value(key)) for place, keys in places if place
            for key in keys if place.props.settings_schema.has_key(key)]


def wear(values: list[tuple[Any, str, Any]]) -> None:
    """What `worn` gave, as it was."""
    for place, key, value in values:
        if value is None:
            place.reset(key)
        elif not (key == "icon-theme" and "-kinobu-" in value.get_string()):     # made by the theme, with its folders
            place.set_value(key, value)
            if key == "cursor-theme":
                engine.default_cursor(value.get_string())
    Gio.Settings.sync()


def look() -> tuple[dict, list[str], list[str]]:
    """What the person chose in Seasons, and what there is in GNOME, which its own Settings change too."""
    there = [f"{key} {value and value.print_(True)}" for _place, key, value in worn() if key not in FOLLOWS]
    return engine.read_look(), there, engine.current_wallpapers()[:1]


def dress(change: Callable[[], list[str]], text: str) -> Done:
    """Changes the look, and can put back the whole of it as it was, with what was chosen in GNOME's own Settings."""
    with LOOKING:
        before, wore = engine.read_look(), worn()
        try:
            wallpapers = seen_wallpapers(before) if before["theme"] else None
        except engine.ThemeError:              # that theme is gone
            wallpapers = None
        try:
            notes = change()
        except engine.ThemeError as error:
            engine.write_look(before)
            raise Refused(f"{error}. Nothing was changed.") from error
        after = look()

    def undo() -> str:
        """The look of before, whole."""
        with LOOKING:
            same(look, after)
            engine.write_look({**before, "wallpapers": wallpapers} if wallpapers else before)
            try:
                engine.apply(before["theme"], before["palette"] or None, quiet=True)
            except engine.ThemeError as error:     # that theme is gone
                engine.write_look(after[0])
                raise Refused(f"{error}. Nothing was touched.") from error
            engine.write_look(before)          # what is of GNOME's Settings stays out of it
            wear(wore)
        return "The look is as it was before."
    return Done(" ".join([text, "Open apps change when they open again.", *notes]), undo if before["theme"] else None)


def dressed() -> dict:
    """The look, for what goes on top of a theme."""
    mine = engine.read_look()
    if not mine["theme"]:
        raise Refused("No theme of Kinobu is in use: a theme has to be chosen first. Nothing was done.")
    return mine


def style(value: str) -> Plan:
    """Dark or light: the theme's palette for it, or GNOME's own."""
    if value not in ("dark", "light"):
        raise Refused("style: dark or light.")

    def run(_choice: str) -> Done:
        """With a theme in use, its palette."""
        theme = engine.read_look()["theme"]
        if not theme:
            return by_do("theme", "style", value)
        return dress(lambda: engine.apply(theme, mode=value, quiet=True), f"Now {value}.")
    return Plan(run, f"{t('set_style')}: {t(f'is_{value}')}")


def theme_names() -> dict[str, tuple[str, str | None, str | None]]:
    """How each theme can be called → its id, palette and mode: "nord", "nord snow storm", "nord light"."""
    names = {}
    for theme in engine.load_all():
        for called in (theme["id"], theme.get("name", theme["id"])):
            names.setdefault(plain(called), (theme["id"], None, None))
            for palette in theme["palettes"]:
                for piece in (palette, engine.palette_name(theme, palette)):
                    names.setdefault(plain(called + piece), (theme["id"], palette, None))
        for called in (theme["id"], theme.get("name", theme["id"])):
            for mode in engine.MODES:          # after the palettes, which may be called "dark" too
                if any(engine.mode_of(theme, palette) == mode for palette in theme["palettes"]):
                    names.setdefault(plain(called + mode), (theme["id"], None, mode))
    return names


def theme(value: str) -> Plan:
    """A theme of Seasons, with one of its palettes or its dark or light one."""
    found = theme_names().get(plain(value))
    if not found:
        listed = "; ".join(f"{one.get('name', one['id'])}: " + ", ".join(
            engine.palette_name(one, palette) for palette in one["palettes"]) for one in engine.load_all())
        raise Refused(f"There is no such theme. The themes and their palettes: {listed}.")
    theme_id, palette, mode = found

    def run(_choice: str) -> Done:
        """And which one is in use at the end."""
        done = dress(lambda: engine.apply(theme_id, palette, mode, quiet=True), "Done.")
        now = engine.load(theme_id)
        return Done(f"Now {now.get('name', theme_id)} {engine.palette_name(now, engine.current()[1])}. {done.text}", done.undo)
    return Plan(run, f"{t('set_theme')}: {engine.load(theme_id).get('name', theme_id)}")


def picture(value: str) -> str:
    """A picture that may be a wallpaper: one of the person's, or of those that come with the system."""
    try:
        path = Path(value).resolve() if value.startswith(f"{BACKGROUNDS}/") else reachable(value)
        good = path.is_file() and path.suffix.lower() in PICTURES and (BACKGROUNDS in path.parents or not forbidden(path))
    except (OSError, RuntimeError, ValueError):
        good = False
    if not good:
        raise Refused("There is no such picture. Nothing was done.")
    return str(path)


def seen_wallpapers(mine: dict) -> list[str] | None:
    """The wallpapers on the screen, if they are not those of the look (chosen in GNOME's own Settings)."""
    theme = engine.load(mine["theme"])
    used = engine.effective(mine, theme, engine.resolve(theme, mine["palette"] or None))["wallpapers"]
    now = engine.current_wallpapers()[:len(used)]
    now = [one or used[place] for place, one in enumerate(now)] + used[len(now):]
    return now if now != used else None


def wallpaper(value: str) -> Plan:
    """One picture on every workspace, or the theme's again."""
    dressed()
    path = "" if value == "theme" else picture(value)

    return Plan(lambda _choice: dress(lambda: engine.pick(wallpaper_everywhere=path), "The wallpaper is changed."),
                f"{t('set_wallpaper')}: {Path(path).name if path else t('is_theme')}")


def icons(value: str) -> Plan:
    """One of the icon packs installed, or the theme's again."""
    dressed()
    packs = engine.icon_families()
    found = "" if value == "theme" else next((pack for pack, name in packs if plain(value) in (plain(pack), plain(name))), None)
    if found is None:
        raise Refused(f"That icon pack is not installed. There are: {', '.join(name for _pack, name in packs)}.")
    return Plan(lambda _choice: dress(lambda: engine.pick(icons=found), "The icons are changed."),
                f"{t('set_icons')}: {found or t('is_theme')}")


def font(value: str) -> Plan:
    """The font of the desktop and the windows, with its size or the one there is, or the theme's again."""
    mine = dressed()
    family, size = engine.font_family(value.strip()), ""
    if family != value.strip():
        size = value.strip().rsplit(" ", 1)[1]
        if not re.fullmatch(r"[0-9]{1,2}(\.[0-9]+)?", size) or not 6 <= float(size) <= 32:
            raise Refused("font: a size from 6 to 32.")
    if value == "theme":
        chosen = ""
    else:
        there = {plain(one): one for one in sorted(engine.font_families())}
        if not (found := there.get(plain(family))):
            close = [there[one] for one in difflib.get_close_matches(plain(family), there, 5, 0.5)]
            raise Refused("That font is not installed." + (f" Like it: {', '.join(close)}." if close else ""))
        interface = engine.settings("org.gnome.desktop.interface")
        now = mine["interface_font"] or (interface.get_string("font-name") if interface else "")
        chosen = f"{found} {size or (now.rsplit(' ', 1)[1] if engine.font_family(now) != now else '11')}"
    return Plan(lambda _choice: dress(lambda: engine.pick(interface_font=chosen), "The font is changed."),
                f"{t('set_font')}: {chosen or t('is_theme')}")


# --- Power, and the touchpad (Ripple) ----------------------------------------------------------------
def power_now() -> str:
    """The power mode in use, "" if this computer has none."""
    return do.out("powerprofilesctl", "get")


def power_mode(value: str) -> Plan:
    """Saving, balanced or performance."""
    if value not in POWER_MODES:
        raise Refused(f"power_mode: {', '.join(POWER_MODES)}.")

    def run(_choice: str) -> Done:
        """Not every computer has the three."""
        before = power_now()
        if not do.ok("powerprofilesctl", "set", value) or power_now() != value:
            raise Refused("This computer does not have that power mode. Nothing was changed.")

        def undo() -> str:
            """The one of before."""
            same(power_now, value)
            if not do.ok("powerprofilesctl", "set", before):
                raise Refused("The power mode did not change back.")
            return f"The power mode is {before} again."
        return Done(f"The power mode is {value}.", undo if before else None)
    return Plan(run, f"{t('set_power_mode')}: {t(f'is_{value}')}")


def scroll_speed(value: str) -> Plan:
    """How much two fingers move the page, against GNOME's 100 %."""
    low, high = ripple.SLOWEST, ripple.FASTEST
    if not re.fullmatch(r"[0-9]{1,3}", value) or not low <= int(value) <= high:
        raise Refused(f"scroll_speed: {low} to {high}; {ripple.USUAL} is GNOME's.")
    if not ripple.has_touchpad() or not ripple.LIBRARY.is_file():
        raise Refused("This computer has no touchpad, or cannot change its scroll speed.")

    def run(_choice: str) -> Done:
        """It works at once only if GNOME started with it."""
        before, after = ripple.scroll_speed(), int(value)
        ripple.set_scroll_speed(after)

        def undo() -> str:
            """The speed of before."""
            same(ripple.scroll_speed, after)
            ripple.set_scroll_speed(before)
            return f"The scroll speed is {before} % again."
        later = "" if ripple.scroll_works() else " It starts to work the next time that the person logs in."
        return Done(f"The scroll speed is {value} %.{later}", undo)
    return Plan(run, f"{t('set_scroll_speed')}: {value} %")


def gesture(value: str) -> Plan:
    """What a swipe does: "3-up apps"."""
    slot, _space, action = value.partition(" ")
    fingers, _dash, way = slot.partition("-")
    if fingers not in map(str, ripple.FINGERS) or way not in ripple.WAYS:
        raise Refused("gesture: the fingers and the way (3-sides, 3-up, 3-down, 4-sides, 4-up or 4-down), a space and "
                      "what it does.")
    if action not in ripple.WAYS[way]:
        raise Refused(f"{slot} can do: {', '.join(ripple.WAYS[way])} (gnome is GNOME's own).")
    if not ripple.has_touchpad():
        raise Refused("This computer has no touchpad.")
    words = texts("ripple", LANG)

    def run(_choice: str) -> Done:
        """The extension follows the file: it works at once."""
        before = ripple.gestures()
        ripple.save({**before, slot: action})
        after = ripple.gestures()

        def undo() -> str:
            """Every gesture as it was."""
            same(ripple.gestures, after)
            ripple.save(before)
            return "The gestures are as they were before."
        return Done(f"Swiping {slot} does {action} now.", undo)
    does = words[f"{way}_gnome" if action == ripple.GNOME else f"do_{action}"]
    return Plan(run, f"{words[f'fingers_{fingers}']}, {words[way].lower()}: {does}")


SETTINGS: dict[str, Callable[[str], Plan]] = {
    "brightness": brightness, "night_light": switch("night-light", "night_light"), "do_not_disturb": switch("dnd", "do_not_disturb"),
    "style": style, "theme": theme, "wallpaper": wallpaper, "icons": icons, "font": font, "power_mode": power_mode,
    "scroll_speed": scroll_speed, "gesture": gesture, "wifi": switch("wifi", "wifi"),
    "bluetooth": switch("bluetooth", "bluetooth"),
}


# --- The tools -------------------------------------------------------------------------------------
SOUND = {"mute": ("mute", "volume", "mute"), "unmute": ("mute", "volume", "unmute"),
         "mute_microphone": ("mic", "mic", "mute"), "unmute_microphone": ("mic", "mic", "unmute")}


def sound(_desk: "Desk", what: str, value: str = "") -> Plan:
    """The speakers and the microphone."""
    if what != "volume":
        return Plan(lambda _choice: by_do(*SOUND[what]), t(f"did_{what}"))
    if value not in ("up", "down") and not (re.fullmatch(r"[0-9]{1,3}", value) and int(value) <= 150):
        raise Refused("The volume needs a value: up, down or 0 to 150.")
    return Plan(lambda _choice: by_do("volume", "volume", value), f"{t('did_volume')}: {worded(value)}")


def music(_desk: "Desk", do: str) -> Plan:
    """The player that is open. What it plays may be the title of any page: it is not the person's."""
    def run(_choice: str) -> Done:
        """And what plays now."""
        return Done(from_outside("player", did("media", "status" if do == "what" else do).text), outside=True)
    return Plan(run, t(f"did_{do}"), only_looks=do == "what")


def setting(_desk: "Desk", name: str, value: str) -> Plan:
    """One setting of the list."""
    return SETTINGS[name](value)


def settings_open(_desk: "Desk", page: str) -> Plan:
    """A page of Settings or of Seasons."""
    if page in do.SEASONS_PAGES:
        return Plan(lambda _choice: Done(did("seasons", page).text), f"{t('did_open')}: Seasons")
    return Plan(lambda _choice: Done(did("settings", page).text), f"{t('did_open')}: {t('settings')}")


def remind(_desk: "Desk", text: str, minutes: int) -> Plan:
    """A notice in some minutes. It does not outlive the session: the calendar's do (T8a)."""
    text = do.one_line(text)
    if not text or not 1 <= minutes <= 999:
        raise Refused("A reminder needs its text, and from 1 to 999 minutes. Nothing was done.")

    def run(_choice: str) -> Done:
        """Its undo takes only this one."""
        done = did("remind", str(minutes), text)
        unit = done.before[-1]

        def undo() -> str:
            """Not if it has already come, or someone took it."""
            if not do.ok("systemctl", "--user", "--quiet", "is-active", f"{unit}.timer"):
                raise Refused("That reminder is no longer waiting. Nothing was touched.")
            return did(*done.before).text
        return Done(done.text, undo)
    return Plan(run, f"{t('did_remind').format(minutes=minutes)}: {text}")


WORDS = {"type": "string"}
TOOLS = (
    Tool("sound", "The volume of the speakers (value: up, down or 0 to 150), or mute and unmute them or the microphone.",
         takes(("what",), what={"type": "string", "enum": ["volume", *SOUND]}, value=WORDS), DO, sound),
    Tool("music", "The music or video that is playing: play, pause, next, previous, or what is playing.",
         takes(("do",), do={"type": "string", "enum": ["play", "pause", "next", "previous", "what"]}), DO, music),
    Tool("setting", "Change a setting. Values: brightness up, down or 1 to 100; night_light, do_not_disturb, wifi and "
         "bluetooth on or off; style dark or light; theme its name and, if said, its palette (with a wrong one you get the "
         "list); wallpaper the whole path of a picture; icons the pack's name; font a name and, if said, its size; wallpaper, "
         "icons and font also theme, to go back to the theme's own; power_mode power-saver, balanced or performance; "
         "scroll_speed 25 to 200 (100 is the usual); gesture what a touchpad swipe does, as 3-up apps "
         "(3 or 4 fingers; sides, up or down; with a wrong one you get the list).",
         takes(("name", "value"), name={"type": "string", "enum": list(SETTINGS)}, value=WORDS), DO, setting),
    Tool("settings_open", "Open a page of GNOME's Settings, or of Seasons, where the look is chosen by eye "
         f"({', '.join(do.SEASONS_PAGES)}).",
         takes(("page",), page={"type": "string", "enum": [*do.PANELS, *do.SEASONS_PAGES]}), DO, settings_open),
    Tool("remind", "A reminder in some minutes (1 to 999), with the person's words for it.",
         takes(("text", "minutes"), text=WORDS, minutes={"type": "integer"}), DO, remind),
)
