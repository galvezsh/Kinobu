"""The blocks of the setup, in run order, and which run in each mode."""

from importlib import import_module

from kinobu.engine.step import INSTALL, REMOVE, REMOVE_USER, RESTORE, UPDATE, USER, USER_UPDATE, Block

ORDER = ("kinobu", "apt", "apps", "ai", "voice", "drivers", "face", "services", "shell", "desktop", "own", "look",
         "branding", "shortcuts", "context", "finish")
MODES = {
    INSTALL: ORDER,
    UPDATE: ("kinobu", "apps", "ai", "voice", "face", "shell", "own", "look", "branding", "shortcuts", "context", "finish"),
    RESTORE: ("kinobu", "voice", "face", "shell", "own", "look", "branding", "shortcuts", "context", "finish"),
    USER: ("ai", "voice", "shell", "desktop", "own", "look", "shortcuts", "context", "finish"),
    USER_UPDATE: ("voice", "shell", "own", "look", "shortcuts", "context", "finish"),
}


def block(name: str) -> Block:
    """The block of that name (each module has BLOCK)."""
    return import_module(f"kinobu.blocks.{name}").BLOCK


def for_mode(mode: str) -> list[Block]:
    """The blocks a mode runs, in order (blocks not written yet are left out)."""
    if mode in (REMOVE, REMOVE_USER):
        from kinobu.blocks import remove
        return list(remove.BLOCKS if mode == REMOVE else remove.USER_BLOCKS)
    out = []
    for name in MODES[mode]:
        try:
            out.append(block(name))
        except ModuleNotFoundError:
            continue
    return out
