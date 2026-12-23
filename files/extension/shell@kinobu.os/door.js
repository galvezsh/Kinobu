// What Willow asks of GNOME (src/kinobu/willow/shell.py), on the session's bus. It answers only to Willow: the process
// that owns its name there. A fence and not a wall, for with Willow closed another program of the person could take that
// name; but such a program can already type as them. With the screen locked GNOME turns the extension off, and this with it.
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {Capsule} from './capsule.js';
import {Hands, Secret} from './hands.js';

const NAME = 'os.kinobu.Shell', PATH = '/os/kinobu/Shell', WILLOW = 'os.kinobu.Voice';
const INTERFACE = `<node><interface name="${NAME}">
    <method name="Windows"><arg type="s" name="windows" direction="out"/></method>
    <method name="Act"><arg type="u" name="window" direction="in"/><arg type="s" name="what" direction="in"/><arg type="b" name="done" direction="out"/></method>
    <method name="Put"><arg type="u" name="window" direction="in"/><arg type="s" name="was" direction="in"/><arg type="b" name="done" direction="out"/></method>
    <method name="Selected"><arg type="s" name="text" direction="out"/></method>
    <method name="Clipboard"><arg type="s" name="text" direction="out"/></method>
    <method name="Keep"><arg type="u" name="kept" direction="out"/></method>
    <method name="Give"><arg type="u" name="kept" direction="in"/><arg type="b" name="done" direction="out"/></method>
    <method name="Copy"><arg type="s" name="text" direction="in"/></method>
    <method name="Type"><arg type="u" name="window" direction="in"/><arg type="s" name="text" direction="in"/><arg type="b" name="done" direction="out"/></method>
    <method name="Press"><arg type="u" name="window" direction="in"/><arg type="s" name="key" direction="in"/><arg type="b" name="done" direction="out"/></method>
    <method name="Esc"><arg type="b" name="take" direction="in"/></method>
    <method name="Erase"><arg type="b" name="take" direction="in"/></method>
    <signal name="Escaped"/>
    <signal name="Erased"/>
</interface></node>`;
const HELD = 10000;     // ms: if nobody says that the finger left a key, it is given back all the same

// A key that is Willow's for a while, whatever window has the keyboard. `pressed`: what is done each time that it is
class Key {
    constructor(name, pressed) {
        this._name = name;
        this._pressed = pressed;
        this._action = 0;           // while it is Willow's
        this._down = false;         // it is being pressed
        this._giving = 0;           // it is given back when it is let go
        global.display.connectObject('accelerator-activated', (_display, action) => this._goesDown(action),
            'accelerator-deactivated', (_display, action) => this._comesUp(action), this);
    }

    destroy() {
        this._free();
        global.display.disconnectObject(this);
    }

    take() {
        this._stopGiving();
        if (this._action)
            return;
        this._action = global.display.grab_accelerator(this._name, Meta.KeyBindingFlags.IGNORE_AUTOREPEAT | Meta.KeyBindingFlags.TRIGGER_RELEASE);
        if (!this._action)
            throw new Error(`${this._name} is of another program`);
        // Not in GNOME's own menus, nor in the overview: there it is theirs
        Main.wm.allowKeybinding(Meta.external_binding_name_for_action(this._action), Shell.ActionMode.NORMAL);
    }

    // With the finger still on it, its repetitions would go to the window in front: not until it is let go
    give() {
        if (!this._down)
            this._free();
        else if (!this._giving)
            this._giving = GLib.timeout_add(GLib.PRIORITY_DEFAULT, HELD, () => {
                this._giving = 0;
                this._free();
                return GLib.SOURCE_REMOVE;
            });
    }

    _stopGiving() {
        if (this._giving)
            GLib.source_remove(this._giving);
        this._giving = 0;
    }

    _free() {
        this._stopGiving();
        this._down = false;
        if (!this._action)
            return;
        Main.wm.allowKeybinding(Meta.external_binding_name_for_action(this._action), Shell.ActionMode.NONE);
        global.display.ungrab_accelerator(this._action);
        this._action = 0;
    }

    _goesDown(action) {
        if (!this._action || action !== this._action)
            return;
        this._down = true;
        if (!this._giving)
            this._pressed();
    }

    _comesUp(action) {
        if (!this._action || action !== this._action)
            return;
        this._down = false;
        if (this._giving)
            this._free();
    }
}

export class Door {
    constructor() {
        this._willow = null;        // who owns its name now
        this._esc = new Key('Escape', () => this._tell('Escaped'));
        this._erase = new Key('Delete', () => this._tell('Erased'));
        this._capsule = new Capsule();
        this._hands = new Hands(this._capsule);
        this._object = Gio.DBusExportedObject.wrapJSObject(INTERFACE, this);
        this._object.export(Gio.DBus.session, PATH);
        this._watch = Gio.bus_watch_name_on_connection(Gio.DBus.session, WILLOW, Gio.BusNameWatcherFlags.NONE,
            (_bus, _name, owner) => this._willowIs(owner), () => this._willowIs(null));
    }

    destroy() {
        Gio.bus_unwatch_name(this._watch);
        if (this._name)
            Gio.bus_unown_name(this._name);
        this._esc.destroy();
        this._erase.destroy();
        this._object.unexport();
        this._hands.destroy();
        this._capsule.destroy();
    }

    // The door opens when it is known who may come in: Willow may be waiting for it, after an unlock
    _willowIs(owner) {
        if (owner !== this._willow) {       // it went, or it is another one
            this._esc.give();
            this._erase.give();
        }
        this._willow = owner;
        this._name ||= Gio.bus_own_name_on_connection(Gio.DBus.session, NAME, Gio.BusNameOwnerFlags.NONE, null, null);
    }

    // `kind`: what it gives back, as D-Bus calls it
    async _answer(call, act, kind = '') {
        if (call.get_sender() !== this._willow) {
            call.return_dbus_error('org.freedesktop.DBus.Error.AccessDenied', 'Only Willow');
            return;
        }
        try {
            const got = await act();
            call.return_value(kind ? new GLib.Variant(`(${kind})`, [got]) : null);
        } catch (e) {
            if (!(e instanceof Secret))
                console.error(`Kinobu: ${call.get_method_name()}: ${e}`);
            call.return_dbus_error(e instanceof Secret ? `${NAME}.Secret` : 'org.freedesktop.DBus.Error.Failed', `${e}`);
        }
    }

    // --- the windows and the text of the person (hands.js) ---
    WindowsAsync(_nothing, call) {
        this._answer(call, () => this._hands.windows(), 's');
    }

    ActAsync([window, what], call) {
        this._answer(call, () => this._hands.act(window, what), 'b');
    }

    PutAsync([window, was], call) {
        this._answer(call, () => this._hands.put(window, was), 'b');
    }

    SelectedAsync(_nothing, call) {
        this._answer(call, () => this._hands.selected(), 's');
    }

    ClipboardAsync(_nothing, call) {
        this._answer(call, () => this._hands.clipboard(), 's');
    }

    KeepAsync(_nothing, call) {
        this._answer(call, () => this._hands.keep(), 'u');
    }

    GiveAsync([kept], call) {
        this._answer(call, () => this._hands.give(kept), 'b');
    }

    CopyAsync([text], call) {
        this._answer(call, () => this._hands.copy(text));
    }

    TypeAsync([window, text], call) {
        this._answer(call, () => this._hands.type(window, text), 'b');
    }

    PressAsync([window, key], call) {
        this._answer(call, () => this._hands.press(window, key), 'b');
    }

    // --- Esc and Delete, which Willow asks for only at the moments when they are for it ---
    EscAsync([take], call) {
        this._answer(call, () => take ? this._esc.take() : this._esc.give());
    }

    EraseAsync([take], call) {
        this._answer(call, () => take ? this._erase.take() : this._erase.give());
    }

    _tell(what) {
        if (this._willow)
            Gio.DBus.session.emit_signal(this._willow, PATH, NAME, what, null);
    }
}
