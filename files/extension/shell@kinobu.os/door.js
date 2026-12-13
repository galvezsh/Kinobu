// What Willow asks of GNOME (src/kinobu/willow/shell.py), on the session's bus. It answers only to Willow: the process
// that owns its name there. A fence and not a wall, for with Willow closed another program of the person could take that
// name; but such a program can already type as them. With the screen locked GNOME turns the extension off, and this with it.
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {Capsule} from './capsule.js';

const NAME = 'os.kinobu.Shell', PATH = '/os/kinobu/Shell', WILLOW = 'os.kinobu.Voice';
const INTERFACE = `<node><interface name="${NAME}">
    <method name="Focus"><arg type="b" name="capsule" direction="in"/></method>
    <method name="Esc"><arg type="b" name="take" direction="in"/></method>
    <signal name="Escaped"/>
</interface></node>`;
const HELD = 10000;     // ms: if nobody says that the finger left Esc, it is given back all the same

export class Door {
    constructor() {
        this._willow = null;        // who owns its name now
        this._esc = 0;              // Esc, while it is Willow's
        this._down = false;         // it is being pressed
        this._giving = 0;           // it is given back when it is let go
        this._capsule = new Capsule();
        this._object = Gio.DBusExportedObject.wrapJSObject(INTERFACE, this);
        this._object.export(Gio.DBus.session, PATH);
        global.display.connectObject('accelerator-activated', (_display, action) => this._pressed(action),
            'accelerator-deactivated', (_display, action) => this._released(action), this);
        this._watch = Gio.bus_watch_name_on_connection(Gio.DBus.session, WILLOW, Gio.BusNameWatcherFlags.NONE,
            (_bus, _name, owner) => this._willowIs(owner), () => this._willowIs(null));
    }

    destroy() {
        Gio.bus_unwatch_name(this._watch);
        if (this._name)
            Gio.bus_unown_name(this._name);
        this._freeEsc();
        global.display.disconnectObject(this);
        this._object.unexport();
        this._capsule.destroy();
    }

    // The door opens when it is known who may come in: Willow may be waiting for it, after an unlock
    _willowIs(owner) {
        if (owner !== this._willow)
            this._giveEsc();        // it went, or it is another one
        this._willow = owner;
        this._name ||= Gio.bus_own_name_on_connection(Gio.DBus.session, NAME, Gio.BusNameOwnerFlags.NONE, null, null);
    }

    _answer(call, act) {
        if (call.get_sender() !== this._willow) {
            call.return_dbus_error('org.freedesktop.DBus.Error.AccessDenied', 'Only Willow');
            return;
        }
        try {
            act();
            call.return_value(null);
        } catch (e) {
            console.error(`Kinobu: ${call.get_method_name()}: ${e}`);
            call.return_dbus_error('org.freedesktop.DBus.Error.Failed', `${e}`);
        }
    }

    FocusAsync([capsule], call) {
        this._answer(call, () => this._capsule.focus(capsule));
    }

    // --- Esc, which Willow asks for only at the moments when it is for it ---
    EscAsync([take], call) {
        this._answer(call, () => {
            if (take)
                this._takeEsc();
            else
                this._giveEsc();
        });
    }

    _takeEsc() {
        this._stopGiving();
        if (this._esc)
            return;
        this._esc = global.display.grab_accelerator('Escape', Meta.KeyBindingFlags.IGNORE_AUTOREPEAT | Meta.KeyBindingFlags.TRIGGER_RELEASE);
        if (!this._esc)
            throw new Error('Esc is of another program');
        // Not in GNOME's own menus, nor in the overview: there it closes them
        Main.wm.allowKeybinding(Meta.external_binding_name_for_action(this._esc), Shell.ActionMode.NORMAL);
    }

    // With the finger still on it, its repetitions would go to the window in front: not until it is let go
    _giveEsc() {
        if (!this._down)
            this._freeEsc();
        else if (!this._giving)
            this._giving = GLib.timeout_add(GLib.PRIORITY_DEFAULT, HELD, () => {
                this._giving = 0;
                this._freeEsc();
                return GLib.SOURCE_REMOVE;
            });
    }

    _stopGiving() {
        if (this._giving)
            GLib.source_remove(this._giving);
        this._giving = 0;
    }

    _freeEsc() {
        this._stopGiving();
        this._down = false;
        if (!this._esc)
            return;
        Main.wm.allowKeybinding(Meta.external_binding_name_for_action(this._esc), Shell.ActionMode.NONE);
        global.display.ungrab_accelerator(this._esc);
        this._esc = 0;
    }

    _pressed(action) {
        if (!this._esc || action !== this._esc)
            return;
        this._down = true;
        if (!this._giving && this._willow)
            Gio.DBus.session.emit_signal(this._willow, PATH, NAME, 'Escaped', null);
    }

    _released(action) {
        if (!this._esc || action !== this._esc)
            return;
        this._down = false;
        if (this._giving)
            this._freeEsc();
    }
}
