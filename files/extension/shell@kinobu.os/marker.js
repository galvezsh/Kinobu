// The text of the screen (Super+Shift+T): the screen stays still, the person marks an area with one gesture, and what it
// says is copied. The picture goes by a pipe to apps/screen_text.py and the text comes back by another: neither is ever in
// a file nor in the log. It is asked for on the session's bus (kinobu-launch text) by anyone, and gives nothing back.
// screenshot_stage_to_content and composite_to_stream are what GNOME's own selector uses, not a documented door: to be
// looked at with each GNOME (specs/from-omarchy/spec.md, D7).
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Shell from 'gi://Shell';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as MessageTray from 'resource:///org/gnome/shell/ui/messageTray.js';
import 'resource:///org/gnome/shell/ui/screenshot.js';      // makes Shell.Screenshot give promises

import {areaOf, firstWords, tooSmall} from './rules.js';
import {launcher, texts} from './texts.js';

const PATH = '/os/kinobu/Text';
const INTERFACE = '<node><interface name="os.kinobu.Text"><method name="Mark"><arg type="b" name="open" direction="out"/></method></interface></node>';
const DARK = 'background-color: rgba(0, 0, 0, 0.45);';
const BORDER = 2;           // px around the area
const FRAME = `border: ${BORDER}px solid -st-accent-color; border-radius: 6px;`;
const PILL = 'background-color: rgba(30, 30, 30, 0.92); color: white; border-radius: 99px; padding: 10px 20px; font-weight: bold;';
const FROM_TOP = 56;        // px from the top of the screen to the pill
const SLOW = 400;           // ms: a reading that takes longer says so
const LONGEST = 20;         // seconds for a reading

export class Marker {
    constructor(extension) {
        this._texts = texts(extension, 'text');
        this._launcher = launcher(extension);
        this._busy = false;         // from the key until the text is copied
        this._gone = false;
        this._object = Gio.DBusExportedObject.wrapJSObject(INTERFACE, this);
        this._object.export(Gio.DBus.session, PATH);
    }

    // With the screen locked GNOME turns the extension off, and this with it
    destroy() {
        this._gone = true;
        this._object.unexport();
        this._close();
        this._stopReading();
        this._source?.destroy();        // its notice has some of the text: not on the lock screen
    }

    async MarkAsync(_nothing, call) {
        let open = false;
        try {
            open = await this._open();
        } catch (e) {
            this._close();
            console.error(`Kinobu: the text of the screen: ${e}`);
        }
        call.return_value(new GLib.Variant('(b)', [open]));
    }

    // --- marking ---
    async _open() {
        if (this._busy)
            return false;
        this._busy = true;
        try {
            const [content, scale] = await new Shell.Screenshot().screenshot_stage_to_content();
            if (this._gone)
                return false;
            Main.layoutManager.emit('system-modal-opened');     // closes GNOME's menus: they are in the picture already
            this._build(content, scale);
            this._grab = Main.pushModal(this._all, {actionMode: Shell.ActionMode.POPUP});
            return true;
        } finally {
            this._busy = Boolean(this._all);
        }
    }

    // The still screen, dark but for the area, and the line that says what to do
    _build(content, scale) {
        const {width, height} = global.stage;
        this._all = new St.Widget({reactive: true, width, height});
        Main.uiGroup.add_child(this._all);
        this._all.add_child(new Clutter.Actor({content, width, height}));
        this._around = [0, 1, 2, 3].map(() => new St.Widget({style: DARK}));
        this._frame = new St.Widget({style: FRAME});
        [...this._around, this._frame].forEach(actor => this._all.add_child(actor));
        this._hint = this._pill(this._texts.hint, this._all);
        this._show(null);
        this._all.set_cursor_type(Clutter.CursorType.CROSSHAIR);
        this._all.connect('key-press-event', (_actor, event) => {
            if (event.get_key_symbol() === Clutter.KEY_Escape)
                this._leave();
            return Clutter.EVENT_STOP;
        });
        this._all.connect('button-press-event', (_actor, event) => {
            if (event.get_button() !== Clutter.BUTTON_SECONDARY)
                return Clutter.EVENT_PROPAGATE;
            this._leave();
            return Clutter.EVENT_STOP;
        });
        Main.layoutManager.connectObject('monitors-changed', () => this._leave(), this);   // the picture is of the screens before
        this._listen(content, scale);
    }

    // As GNOME's own selector: the mouse, the pen and the finger alike
    _listen(content, scale) {
        const pan = new Clutter.PanGesture();
        let from = null, area = null;
        const here = () => {
            const {x, y} = pan.get_centroid_abs();
            return [x, y];
        };
        pan.set_begin_threshold(0);
        pan.connect('recognize', () => {
            from = here();
            this._hint.hide();
        });
        pan.connect('pan-update', () => {
            area = areaOf(from, here(), [this._all.width, this._all.height]);
            this._show(area);
        });
        pan.connect('end', () => {
            if (area && !tooSmall(area)) {
                this._close();
                this._read(content, scale, area);
                return;
            }
            area = null;
            this._show(null);
            this._hint.show();
        });
        this._all.add_action(pan);
    }

    // The area in the light, and the rest in the dark
    _show(area) {
        const {width, height} = this._all, [x, y, w, h] = area ?? [0, 0, 0, 0];
        const pieces = [[0, 0, width, y], [0, y, x, h], [x + w, y, width - x - w, h], [0, y + h, width, height - y - h]];
        pieces.forEach(([left, top, wide, high], i) => {
            this._around[i].set_position(left, top);
            this._around[i].set_size(wide, high);
        });
        this._frame.visible = Boolean(area);
        this._frame.set_position(x - BORDER, y - BORDER);
        this._frame.set_size(w + 2 * BORDER, h + 2 * BORDER);
    }

    // A line of text at the top of the screen in use
    _pill(text, parent) {
        const pill = new St.Label({text, style: PILL});
        parent.add_child(pill);
        const screen = global.display.get_monitor_geometry(global.display.get_current_monitor());
        const place = () => pill.set_position(screen.x + Math.floor((screen.width - pill.width) / 2), screen.y + FROM_TOP);
        pill.connect('notify::width', place);
        place();
        return pill;
    }

    _leave() {
        this._close();
        this._busy = false;
    }

    _close() {
        Main.layoutManager.disconnectObject(this);
        if (this._grab)
            Main.popModal(this._grab);
        this._grab = null;
        this._all?.destroy();
        this._all = null;
    }

    // --- reading ---
    async _read(content, scale, area) {
        this._timers = [
            GLib.timeout_add(GLib.PRIORITY_DEFAULT, SLOW, () => this._once(0, () => (this._waiting = this._pill(this._texts.reading, Main.uiGroup)))),
            GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, LONGEST, () => this._once(1, () => this._reader?.force_exit())),
        ];
        let got = {kind: 'none', text: ''};
        try {
            const png = Gio.MemoryOutputStream.new_resizable();
            await Shell.Screenshot.composite_to_stream(content.get_texture(), ...area.map(side => Math.round(side * scale)),
                scale, null, 0, 0, 1, png);
            png.close(null);
            got = await this._ask(png.steal_as_bytes()) ?? got;
        } catch (e) {               // only its name: the message of a bad answer could carry a piece of it
            got = {kind: 'missing', text: ''};
            console.error(`Kinobu: the reader of the screen's text: ${e.name}`);
        }
        if (this._gone)
            return;
        this._stopReading();
        this._busy = false;
        if (['text', 'qr'].includes(got.kind))
            St.Clipboard.get_default().set_text(St.ClipboardType.CLIPBOARD, got.text);
        this._tell(got);
    }

    // What the reader says of the picture, null when it was stopped
    _ask(png) {
        if (this._gone)
            return null;
        this._reader = Gio.Subprocess.new([this._launcher, 'text', 'read'], Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_PIPE);
        return new Promise((resolve, reject) => this._reader.communicate_async(png, null, (reader, result) => {
            try {
                const [, out] = reader.communicate_finish(result);
                resolve(reader.get_if_signaled() ? null : JSON.parse(new TextDecoder().decode(out.toArray())));
            } catch (e) {
                reject(e);
            }
        }));
    }

    _once(timer, act) {
        this._timers[timer] = 0;
        act();
        return GLib.SOURCE_REMOVE;
    }

    _stopReading() {
        this._timers?.filter(id => id).forEach(id => GLib.source_remove(id));
        this._timers = null;
        this._waiting?.destroy();
        this._waiting = null;
        this._reader?.force_exit();
        this._reader = null;
    }

    // What came of it, in the place of what came of the one before. Of a text, its first words; of a QR code nothing,
    // for it may be a key
    _tell({kind, text}) {
        const title = kind === 'text' ? 'copied' : kind;
        this._source?.destroy();
        this._source = new MessageTray.Source({title: 'Kinobu', iconName: 'edit-copy-symbolic'});
        this._source.connect('destroy', () => (this._source = null));
        Main.messageTray.add(this._source);
        this._source.addNotification(new MessageTray.Notification({
            source: this._source, title: this._texts[title], body: kind === 'text' ? firstWords(text) : this._texts[`${title}_body`], isTransient: true,
        }));
    }
}
