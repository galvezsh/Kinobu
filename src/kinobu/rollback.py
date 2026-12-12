"""`kinobu rollback`: back to the Kinobu from before the last update (specs/rollback/). The newer version only
hands over; the older one sets the computer up again its own way (`update --restore`)."""

from kinobu import VERSION
from kinobu.paths import Paths, installed_prefix
from kinobu.selfupdate import as_tuple
from kinobu.system import System


def linked(system: System, paths: Paths) -> str:
    """The version the commands run: the one `current` points at, "" without one."""
    return system.files.read_link(paths.current).rpartition("/")[2]


def active(system: System, paths: Paths) -> str:
    """The version this computer is at. An update or a way back that was cut leaves the link and the version's
    file different: it is the newer of both."""
    return max(linked(system, paths), system.files.read_text(paths.system_version).strip(), key=as_tuple)


def runs_active(system: System, paths: Paths) -> bool:
    """True when this code is the active installed version."""
    return installed_prefix() == paths.prefix and linked(system, paths) == VERSION
