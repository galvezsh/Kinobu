// The windows and the text that Willow reads, moves and writes for the person (door.js, which only lets Willow in).
// Nothing is done to a window that is not the one that was said: each one goes by its number.
import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {getInputSourceManager} from 'resource:///org/gnome/shell/ui/status/keyboard.js';

import {clipboardKind, halfOf, hasLatin, isSecret, upTo, stillThere} from './rules.js';

const KEPT = 5;             // clipboards of before, the last ones
const WAIT = 1000, STEP = 20;       // ms for the window in front to say that it takes text
const LENT = 1000;          // ms that an app has to take what is pasted, from when it draws again, before the clipboard is given back
const BUSY = 10000;         // ms for a busy app to draw again: until then it would paste what it finds there when it wakes up
const ASKED = 1500;         // ms that the app that has the clipboard has to give it: a hung one never does
const NEXT = 2500;          // ms that who comes next waits for it to be given back. All of them together, less than Willow's own wait (shell.py)
const TELLS = 300;            // ms for an app to tell what is before its cursor
// In a keyboard with no Latin letters there is no V to press, and by its place it would be another letter for some: Ctrl+W closes. There,
// the other keys of pasting; undoing has no others
const KEYS = {
    'undo': [Clutter.KEY_Control_L, Clutter.KEY_z],
    'paste': [Clutter.KEY_Control_L, Clutter.KEY_v],
    'paste, with no letters': [Clutter.KEY_Shift_L, Clutter.KEY_Insert],
};
const {CLIPBOARD, PRIMARY} = St.ClipboardType;

// What the person copied is a password
export class Secret extends Error {}

export class Hands {
    constructor(capsule) {
        this._capsule = capsule;
        this._kept = new Map();
        this._last = 0;
        this._waits = new Set();
        this._lent = null;          // the clipboard has what is being pasted: [the text, what there was]
        this._back = null;          // until it is given back
        this._busy = null;          // the window that has not drawn since then
    }

    destroy() {
        if (this._lent) {
            const [text, before] = this._lent;      // unless the person has copied something else
            St.Clipboard.get_default().get_text(CLIPBOARD, (_clipboard, now) => now === text && this._set(before));
        }
        this._lent = null;
        this._drew();
        this._waits.forEach(id => GLib.source_remove(id));
        this._waits.clear();
        this._kept.clear();
        this._keyboard = null;
    }

    // --- windows ---
    _find(id) {
        return global.get_window_actors().map(actor => actor.meta_window).find(window => window.get_id() === id && window !== this._capsule.window);
    }

    _about(window, front) {
        const {x, y, width, height} = window.get_frame_rect(), app = Shell.WindowTracker.get_default().get_window_app(window);
        return {
            id: window.get_id(), title: window.get_title() ?? '', app: app?.get_id() ?? '', name: app?.get_name() ?? '',
            terminal: app?.get_app_info()?.get_categories()?.split(';').includes('TerminalEmulator') ?? false,
            place: [x, y, width, height], screen: window.get_monitor(), workspace: window.get_workspace()?.index() ?? -1,
            everywhere: window.is_on_all_workspaces(), front: window === front,
            minimized: window.minimized, maximized: window.is_maximized(), full: window.is_fullscreen(),
        };
    }

    // The one that was in front last, first
    windows() {
        const front = this._capsule.front, all = global.display.get_tab_list(Meta.TabList.NORMAL_ALL, null);
        if (front && !all.includes(front))      // a window of an app that GNOME does not list
            all.unshift(front);
        return JSON.stringify({
            windows: all.filter(window => window !== this._capsule.window).map(window => this._about(window, front)),
            workspace: global.workspace_manager.get_active_workspace_index(), workspaces: global.workspace_manager.n_workspaces,
            screens: global.display.get_n_monitors(), turn: this._capsule.turn,
        });
    }

    act(id, what) {
        const window = this._find(id);
        switch (window && what) {
        case 'front':
            Main.activateWindow(window);
            return true;
        case 'left': case 'right':
            return this._half(window, what);
        case 'maximize':
            if (!window.can_maximize())
                return false;
            this._show(window);
            window.maximize();
            return true;
        case 'minimize':
            if (!window.can_minimize())
                return false;
            window.minimize();
            return true;
        case 'next_workspace':
            return this._toWorkspace(window, 1);
        case 'previous_workspace':
            return this._toWorkspace(window, -1);
        case 'other_screen':
            if (global.display.get_n_monitors() < 2)
                return false;
            window.move_to_monitor((window.get_monitor() + 1) % global.display.get_n_monitors());
            return true;
        case 'close':
            if (!window.can_close())
                return false;
            window.delete(global.display.get_current_time_roundtrip());
            return true;
        }
        return false;
    }

    // Where it is seen, without giving it the keyboard
    _show(window) {
        if (window.is_fullscreen())
            window.unmake_fullscreen();
        if (window.minimized)
            window.unminimize();
        if (!window.is_on_all_workspaces())
            window.change_workspace(global.workspace_manager.get_active_workspace());
        window.raise();
    }

    _half(window, side) {
        if (!window.allows_resize() && !window.is_maximized())
            return false;
        this._show(window);
        this._free(window);
        window.move_resize_frame(true, ...halfOf(window.get_work_area_current_monitor(), side));
        return true;
    }

    _free(window) {
        if (window.is_maximized() || window.maximized_vertically || window.maximized_horizontally)
            window.unmaximize();
    }

    _toWorkspace(window, step) {
        const to = window.get_workspace().index() + step;
        if (window.is_on_all_workspaces() || to < 0 || to >= global.workspace_manager.n_workspaces)
            return false;
        window.change_workspace_by_index(to, false);
        return true;
    }

    // As it was, as `windows` told it
    put(id, text) {
        const window = this._find(id), was = JSON.parse(text);
        if (!window)
            return false;
        if (!was.everywhere && was.workspace >= 0 && was.workspace < global.workspace_manager.n_workspaces)
            window.change_workspace_by_index(was.workspace, false);
        if (was.screen !== window.get_monitor() && was.screen < global.display.get_n_monitors())
            window.move_to_monitor(was.screen);
        if (window.minimized && !was.minimized)
            window.unminimize();
        if (was.full) {
            window.make_fullscreen();
        } else if (was.maximized) {
            window.maximize();
        } else {
            this._free(window);
            window.move_resize_frame(true, ...was.place);
        }
        if (was.minimized)
            window.minimize();
        return true;
    }

    // --- text ---
    // What an app gives, or an error: whoever waits for it is told in time, and nothing is done by itself when the app is back
    _within(given, ms = ASKED) {
        return Promise.race([given, this._pause(ms).then(() => {
            throw new Error('The app that has the clipboard does not answer');
        })]);
    }

    _read(type) {
        return this._within(new Promise(resolve => St.Clipboard.get_default().get_text(type, (_clipboard, text) => resolve(text ?? ''))));
    }

    // Once what was lent is back; of an app that is still busy, whoever waits is told in time
    async _mine() {
        if (this._back)
            await this._within(this._back, NEXT);
    }

    // Of both, only a part if it is enormous: a message over the bus's limit ends the whole session
    async selected() {
        return upTo(await this._read(PRIMARY));
    }

    // Not what a password manager put there
    async clipboard() {
        await this._mine();
        if (this._secret())
            throw new Secret();
        return upTo(await this._read(CLIPBOARD));
    }

    _secret() {
        return isSecret(St.Clipboard.get_default().get_mimetypes(CLIPBOARD));
    }

    async copy(text) {
        await this._mine();
        St.Clipboard.get_default().set_text(CLIPBOARD, text);
    }

    // What is in the clipboard now, whatever it is; but a password: given back without its mark, whoever keeps what is copied would keep it
    async _content() {
        if (this._secret())
            return null;
        const clipboard = St.Clipboard.get_default(), kind = clipboardKind(clipboard.get_mimetypes(CLIPBOARD));
        // A copy, made at once: what comes is only there during the call, and GNOME Shell goes down if it is used after it
        const bytes = kind && await this._within(new Promise(resolve => clipboard.get_content(CLIPBOARD, kind,
            (_clipboard, got) => resolve(got?.get_size() ? new GLib.Bytes(got.get_data()) : null))));
        return bytes ? [kind, bytes] : null;
    }

    _set(content) {
        if (content)
            St.Clipboard.get_default().set_content(CLIPBOARD, ...content);
        else
            St.Clipboard.get_default().set_text(CLIPBOARD, '');
    }

    // Kept, with a number to give it back
    async keep() {
        await this._mine();
        const number = ++this._last;        // of this one: another may come while it is read
        this._kept.set(number, await this._content());
        for (const id of [...this._kept.keys()].slice(0, -KEPT))
            this._kept.delete(id);
        return number;
    }

    async give(id) {
        await this._mine();
        if (!this._kept.has(id))
            return false;
        this._set(this._kept.get(id));
        this._kept.delete(id);
        return true;
    }

    _pause(ms) {
        return new Promise(resolve => {
            const id = GLib.timeout_add(GLib.PRIORITY_DEFAULT, ms, () => {
                this._waits.delete(id);
                resolve();
                return GLib.SOURCE_REMOVE;
            });
            this._waits.add(id);
        });
    }

    // Whether that window is the one in front, and gets what is written: not with a menu or a question of GNOME over it,
    // which would (the password of the keyring, say). The capsule gives it the keyboard back, if it has it
    async _ready(id, text) {
        const window = this._find(id);
        if (!window || this._capsule.front !== window)
            return false;
        this._capsule.giveBack();
        for (let ms = 0; ms < WAIT; ms += STEP) {
            if (this._alone() && window.has_focus() && (!text || Main.inputMethod.currentFocus))
                return true;
            await this._pause(STEP);
        }
        return false;
    }

    _alone() {
        return Main.actionMode === Shell.ActionMode.NORMAL;
    }

    // Into what has the cursor there, in the place of what is selected. Pasted: it is the only way that one Ctrl+Z takes it
    // back in every app, however long it is (facts.md). The clipboard of before comes back
    async type(id, text) {
        await this._mine();
        if (!await this._ready(id, true))
            return false;
        const before = await this._content(), told = await this._beforeCursor();
        if (!await this._ready(id, true))      // the last thing that waits: the keys go where it has just looked
            return false;
        this._lent = [text, before];
        St.Clipboard.get_default().set_text(CLIPBOARD, text);
        this._keys(this._letters() ? 'paste' : 'paste, with no letters');
        this._wrote = [text, told];
        this._back = this._giveBack(this._find(id).get_compositor_private());
        return true;
    }

    // `actor`: of the window that was written in. When it draws, its app is awake and has seen the keys
    async _giveBack(actor) {
        this._busy = actor;
        await Promise.race([this._pause(BUSY), new Promise(drew => actor.connectObject('damaged', () => drew(), 'destroy', () => {
            this._busy = null;
            drew();
        }, this))]);
        this._drew();
        await this._pause(LENT);
        const [text, before] = this._lent;
        this._lent = null;
        try {
            if (await this._read(CLIPBOARD) === text)       // if not, the person has copied something else
                this._set(before);
        } catch {}      // of an app that does not answer: something else too
        this._back = null;
    }

    _drew() {
        this._busy?.disconnectObject(this);
        this._busy = null;
    }

    async press(id, what) {
        // After a lock nobody knows any more what was written
        if (what !== 'undo' || !this._wrote || !this._letters() || !await this._ready(id, false))
            return false;
        // Looking takes a moment: after it, again whether it is the one in front
        if (!stillThere(...this._wrote, await this._beforeCursor()) || !await this._ready(id, false))
            return false;
        this._keys(what);
        return true;
    }

    // The text before the cursor in the window in front, or null if its app does not tell GNOME. With the keyboard just
    // given back, it takes a moment
    async _beforeCursor() {
        for (let ms = 0; ms < TELLS; ms += STEP) {
            const [text, cursor] = Main.inputMethod.currentFocus ? Main.inputMethod.getSurroundingText() : [];
            if (typeof text === 'string')
                return [...text].slice(0, cursor).join('');
            await this._pause(STEP);
        }
        return null;
    }

    _letters() {
        return hasLatin(getInputSourceManager().currentSource?.xkbId ?? '');
    }

    _keys(what) {
        this._keyboard ??= global.stage.context.get_backend().get_default_seat().create_virtual_device(Clutter.InputDeviceType.KEYBOARD_DEVICE);
        const now = () => GLib.get_monotonic_time();
        KEYS[what].forEach(key => this._keyboard.notify_keyval(now(), key, Clutter.KeyState.PRESSED));
        KEYS[what].toReversed().forEach(key => this._keyboard.notify_keyval(now(), key, Clutter.KeyState.RELEASED));
    }
}
