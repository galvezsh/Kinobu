"""An app of the person's brought to the front on whatever workspace it is, as the terminal of an agent, after a click on Gate or on a notice.
The token is of that click: with it GNOME lets the app take the keyboard."""

from gi.repository import Gio, GLib

# Terminals that are GApplications: activated over D-Bus
GAPPS = {"org.gnome.Ptyxis": "/org/gnome/Ptyxis", "org.gnome.Terminal": "/org/gnome/Terminal"}


def bring(app: str, token: str) -> None:
    """Nothing happens if it is not there any more."""
    try:
        if app in GAPPS:
            data = {"activation-token": GLib.Variant("s", token), "desktop-startup-id": GLib.Variant("s", token)}
            Gio.bus_get_sync(Gio.BusType.SESSION).call_sync(app, GAPPS[app], "org.freedesktop.Application", "Activate",
                                                            GLib.Variant("(a{sv})", (data,)), None, Gio.DBusCallFlags.NONE, 5000, None)
            return
        context = Gio.AppLaunchContext()
        context.setenv("XDG_ACTIVATION_TOKEN", token)
        context.setenv("DESKTOP_STARTUP_ID", token)
        Gio.DesktopAppInfo.new(f"{app}.desktop").launch([], context)
    except (GLib.Error, TypeError):            # TypeError: there is no such app
        pass
