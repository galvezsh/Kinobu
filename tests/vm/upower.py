#!/usr/bin/env python3
"""A UPower that says what it is told, for the test VM (as root there, with upower.service masked): the notices
of the charger without a battery. Each line on stdin sets values: plugged=1 state=1 watts=6 percentage=40."""

import sys

from gi.repository import Gio, GLib

NAME = "org.freedesktop.UPower"
MANAGER = f"""<node><interface name="{NAME}"><property name="OnBattery" type="b" access="read"/>
<method name="EnumerateDevices"><arg type="ao" direction="out"/></method>
<method name="GetDisplayDevice"><arg type="o" direction="out"/></method></interface></node>"""
DEVICE = f"""<node><interface name="{NAME}.Device">{"".join(
    f'<property name="{n}" type="{t}" access="read"/>' for n, t in (
        ("IsPresent", "b"), ("State", "u"), ("Percentage", "d"), ("EnergyRate", "d"), ("Energy", "d"),
        ("EnergyFull", "d"), ("Type", "u"), ("TimeToEmpty", "x"), ("TimeToFull", "x"), ("IconName", "s")))}
</interface></node>"""
PATHS = {"/org/freedesktop/UPower": (MANAGER, NAME),
         "/org/freedesktop/UPower/devices/DisplayDevice": (DEVICE, f"{NAME}.Device")}
now = {"plugged": 0.0, "state": 2.0, "watts": 8.0, "percentage": 40.0, "full": 50.0}


def values(interface: str) -> dict[str, GLib.Variant]:
    """The properties of one object."""
    if interface == NAME:
        return {"OnBattery": GLib.Variant("b", not now["plugged"])}
    return {"IsPresent": GLib.Variant("b", True), "State": GLib.Variant("u", int(now["state"])),
            "Percentage": GLib.Variant("d", now["percentage"]), "EnergyRate": GLib.Variant("d", now["watts"]),
            "Energy": GLib.Variant("d", now["full"] * now["percentage"] / 100), "EnergyFull": GLib.Variant("d", now["full"]),
            "Type": GLib.Variant("u", 2), "TimeToEmpty": GLib.Variant("x", 0), "TimeToFull": GLib.Variant("x", 0),
            "IconName": GLib.Variant("s", "battery-good-symbolic")}


def method(_bus, _sender, _path, _interface, name, _args, call) -> None:
    """The two methods GNOME may call."""
    display = "/org/freedesktop/UPower/devices/DisplayDevice"
    call.return_value(GLib.Variant("(ao)", ([],)) if name == "EnumerateDevices" else GLib.Variant("(o)", (display,)))


def told(source, _condition, bus) -> bool:
    """One line from stdin: change the values and tell everyone."""
    line = source.readline()
    if not line:
        loop.quit()
        return False
    now.update({key: float(value) for key, value in (word.split("=") for word in line.split())})
    for path, (_xml, interface) in PATHS.items():
        bus.emit_signal(None, path, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                        GLib.Variant("(sa{sv}as)", (interface, values(interface), [])))
    return True


loop = GLib.MainLoop()
system = Gio.bus_get_sync(Gio.BusType.SYSTEM)
for where, (xml, _name) in PATHS.items():
    system.register_object(where, Gio.DBusNodeInfo.new_for_xml(xml).interfaces[0], method,
                           lambda _b, _s, _p, i, name: values(i)[name], None)
Gio.bus_own_name_on_connection(system, NAME, Gio.BusNameOwnerFlags.REPLACE, None, lambda *_a: loop.quit())
GLib.io_add_watch(sys.stdin, GLib.IOCondition.IN | GLib.IOCondition.HUP, told, system)
loop.run()
