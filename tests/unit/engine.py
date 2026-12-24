"""The look's engine for the tests: whole, though its names are in many modules, and in the home that a test wants."""

import importlib
import sys
from types import ModuleType

PACKAGE = "kinobu.look"
PARTS = ("base", "colours", "packs", "themes", "sheets", "terminal", "wallpapers", "choice", "own", "sounds", "dress", "command")


class Engine:
    """Every name of it, asked for as if it were one module. What is put in its place is put wherever it is used: `mock.patch.object`
    works on it, and leaves it as it was."""

    def __init__(self, modules: list[ModuleType]) -> None:
        """Its modules."""
        self.__dict__.update(modules=modules, before={})

    def __getattr__(self, name: str):
        """In the first that has it, and first those that made it up."""
        for one in self.modules:
            if name in vars(one):
                return vars(one)[name]
        raise AttributeError(name)

    def __setattr__(self, name: str, value) -> None:
        """In all that have it."""
        there = [one for one in self.modules if name in vars(one)]
        if not there:
            raise AttributeError(name)
        self.before.setdefault(name, []).append(vars(there[0])[name])
        for one in there:
            setattr(one, name, value)

    def __delattr__(self, name: str) -> None:
        """What it was before the last one."""
        was = self.before[name].pop()
        for one in self.modules:
            if name in vars(one):
                setattr(one, name, was)


def modules() -> dict[str, ModuleType]:
    """Those that are loaded."""
    return {name: one for name, one in sys.modules.items() if name == PACKAGE or name.startswith(f"{PACKAGE}.")}


def loaded() -> Engine:
    """The one that the apps use."""
    return Engine([importlib.import_module(f"{PACKAGE}.{part}") for part in PARTS] + [importlib.import_module(PACKAGE)])


def fresh() -> Engine:
    """Another one, that looks at the environment again: where the home is, is asked when it is loaded."""
    loaded()
    kept = modules()
    for name in kept:
        del sys.modules[name]
    try:
        return loaded()
    finally:
        for name in modules():
            del sys.modules[name]
        sys.modules.update(kept)
        sys.modules["kinobu"].look = kept[PACKAGE]
