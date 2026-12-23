# Echo, Kinobu's agent notices: kinobu-notify runs it in the background for every notice, and Willow for its own. It
# sends the notification itself over D-Bus, so the header shows the agent's name with a small terminal icon (notify-send
# cannot set that icon), and waits for a click to bring back the terminal the agent runs in (or Willow).
# It ends when the notice is clicked or closed, or after a day; told to end (SIGTERM: another notice comes in its
# place, or it was seen), it takes its notice away, which GNOME lets nobody else do.
# Not tied to an app on purpose: GNOME removes an app's notices as soon as their sender leaves
# the bus, and only notices without an app survive notify-send-style senders.
import argparse
import os
import signal

from gi.repository import Gio, GLib

from kinobu.tools.notify import given

ICON = "utilities-terminal"
# Terminals that are GApplications: activated over D-Bus with the click's activation token
GAPPS = {"org.gnome.Ptyxis": "/org/gnome/Ptyxis", "org.gnome.Terminal": "/org/gnome/Terminal"}

def main(argv=None):
    """Send the notice; wait for a click that brings the terminal back."""
    p, texts = argparse.ArgumentParser(), given()
    p.add_argument("--app-name", default="Kinobu")
    p.add_argument("--summary", default=texts.get("summary", ""))
    p.add_argument("--body", default=texts.get("body", ""))
    p.add_argument("--urgency", type=int, default=1)
    p.add_argument("--replace-id", type=int, default=0)
    p.add_argument("--id-file", default="")
    p.add_argument("--terminal", default="")       # the app that a click brings
    p.add_argument("--icon", default=ICON)
    args = p.parse_args(argv)

    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    loop = GLib.MainLoop()
    ended = []                                 # told to end, perhaps before the notice has its number
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, lambda: ended.append(True) or loop.quit())
    hints = {"urgency": GLib.Variant("y", args.urgency), "image-path": GLib.Variant("s", args.icon)}
    actions = ["default", ""] if args.terminal else []

    def give(instead_of):
        """Put it up, in the place of another or not. GNOME takes `<b>` and `&lt;` in its text for signs of its own: it is read as it is."""
        return bus.call_sync("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                             "org.freedesktop.Notifications", "Notify",
                             GLib.Variant("(susssasa{sv}i)", (args.app_name, instead_of, args.icon,
                                                              args.summary, GLib.markup_escape_text(args.body), actions, hints, -1)),
                             GLib.VariantType("(u)"), Gio.DBusCallFlags.NONE, -1, None)
    try:
        reply = give(args.replace_id)
    except GLib.Error:                         # that one is of a program that is still there: besides it, never lost
        if not args.replace_id:
            raise
        reply = give(0)
    nid = reply.unpack()[0]
    if args.id_file:
        with open(args.id_file, "w") as f:
            f.write(f"{nid} {os.getpid()}\n")
    if not args.terminal:
        return 0

    token = {"value": ""}


    def activate():
        """Bring the terminal back, passing GNOME's activation token so it may take the focus"""
        data = {"activation-token": GLib.Variant("s", token["value"]),
                "desktop-startup-id": GLib.Variant("s", token["value"])}
        path = GAPPS.get(args.terminal)
        try:
            if path:
                bus.call_sync(args.terminal, path, "org.freedesktop.Application", "Activate",
                              GLib.Variant("(a{sv})", (data,)), None, Gio.DBusCallFlags.NONE, 5000, None)
            else:
                info = Gio.DesktopAppInfo.new(f"{args.terminal}.desktop")
                ctx = Gio.AppLaunchContext()
                ctx.setenv("XDG_ACTIVATION_TOKEN", token["value"])
                ctx.setenv("DESKTOP_STARTUP_ID", token["value"])
                if info:
                    info.launch([], ctx)
        except GLib.Error:
            pass


    def on_signal(_conn, _sender, _path, _iface, signal, params):
        values = params.unpack()
        if values[0] != nid:
            return
        if signal == "ActivationToken":
            token["value"] = values[1]
        elif signal == "ActionInvoked" and values[1] == "default":
            activate()
            loop.quit()
        elif signal == "NotificationClosed":
            loop.quit()


    bus.signal_subscribe("org.freedesktop.Notifications", "org.freedesktop.Notifications", None,
                         "/org/freedesktop/Notifications", None, Gio.DBusSignalFlags.NONE, on_signal)
    GLib.timeout_add_seconds(24 * 3600, loop.quit)      # an agent that is left working at night is looked at in the morning
    loop.run()
    if ended:
        try:
            bus.call_sync("org.freedesktop.Notifications", "/org/freedesktop/Notifications", "org.freedesktop.Notifications",
                          "CloseNotification", GLib.Variant("(u)", (nid,)), None, Gio.DBusCallFlags.NONE, 5000, None)
        except GLib.Error:                     # it was closed meanwhile
            pass
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main(sys.argv[1:]))
