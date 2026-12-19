// Willow's capsule (src/kinobu/apps/willow_capsule.py) in its place: at the bottom, in the middle, above the dock and
// above the other windows, and without taking the keyboard from the one in front. An ordinary window for GNOME until
// its name is known; it is hidden when Willow closes, and each time that it comes back it is a new one here.
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {capsulePlace, dockRoom} from './rules.js';

const APP = 'os.kinobu.Voice', TITLE = 'Willow';    // its other windows have other titles
const DOCK = 'org.gnome.shell.extensions.dash-to-dock';

// What its settings say of Ubuntu's dock, which may not be installed
function dock() {
    const schema = Gio.SettingsSchemaSource.get_default().lookup(DOCK, true);
    const settings = schema && new Gio.Settings({settings_schema: schema});
    return settings ? {position: settings.get_string('dock-position'), fixed: settings.get_boolean('dock-fixed'),
        icons: settings.get_int('dash-max-icon-size')} : {};
}

const isCapsule = window => window.get_wm_class() === APP && window.get_title() === TITLE;

export class Capsule {
    constructor() {
        this.window = null;
        this._allowed = false;      // it was clicked, or Willow asked for the keyboard
        this._before = null;        // the window that had it
        this._idle = 0;
        this._over = false;
        this.turn = 0;              // how many times another window came in front
        this._last = global.display.focus_window;
        global.display.connectObject(
            'notify::focus-window', () => this._focusChanged(),
            'window-created', (_display, window) => this._born(window),
            'workareas-changed', () => this._home(),
            'grab-op-end', (_display, window) => this._moved(window), this);
        global.workspace_manager.connectObject('active-workspace-changed', () => this._later(), this);
        // After an unlock it may be there already
        const there = global.get_window_actors().map(actor => actor.meta_window).find(isCapsule);
        if (there)
            this._take(there);
    }

    destroy() {
        global.display.disconnectObject(this);
        global.workspace_manager.disconnectObject(this);
        if (this._idle)
            GLib.source_remove(this._idle);
        this.window?.disconnectObject(this);
        this.window = null;
        this._over = true;
    }

    // Its name comes after it, and before it is on the screen
    _born(window) {
        if (window.get_wm_class()) {
            this._named(window);
            return;
        }
        const id = window.connect('notify::wm-class', () => {
            window.disconnect(id);
            if (!this._over)
                this._named(window);
        });
    }

    _named(window) {
        if (!isCapsule(window))
            return;
        // The screen of the window in front, while it still is
        const front = global.display.focus_window;
        this._monitor = front?.get_monitor() ?? global.display.get_current_monitor();
        window.set_type(Meta.WindowType.UTILITY);       // what comes without the keyboard
        window.hide_from_window_list();
        this._take(window);
    }

    _take(window) {
        this.window?.disconnectObject(this);
        this.window = window;
        this._anchor = null;
        this._seen = false;
        window.connectObject(
            'shown', () => this._shown(),               // before it, mutter complains of make_above
            'size-changed', () => this._grow(),
            'unmanaged', () => (this.window = null), this);
        if (window.is_above()) {
            this._seen = true;
            this._moved(window);
        } else if (window.get_compositor_private()?.visible) {
            this._shown();
        }
    }

    _shown() {
        this._seen = true;
        this.window.make_above();
        this.window.stick();
        this._home();
        Main.overview.hide();       // it is not drawn there: it would listen unseen
    }

    // Where it belongs, unless the person has moved it. Not before it is shown: mutter would put it in a corner then
    _home() {
        if (!this._seen || !this.window || this._anchor)
            return;
        const monitor = Main.layoutManager.monitors[this._monitor ?? this.window.get_monitor()] ?? Main.layoutManager.primaryMonitor;
        const area = Main.layoutManager.getWorkAreaForMonitor(monitor.index);
        this._put(capsulePlace(area, monitor, this.window.get_frame_rect(), dockRoom(dock())));
    }

    _moved(window) {
        if (window !== this.window)
            return;
        const {x, y, width, height} = window.get_frame_rect();
        this._anchor = {middle: x + width / 2, bottom: y + height};
    }

    // A longer answer or a card: it grows upwards
    _grow() {
        if (!this._anchor) {
            this._home();
            return;
        }
        const {width, height} = this.window.get_frame_rect();
        this._put([Math.round(this._anchor.middle - width / 2), this._anchor.bottom - height]);
    }

    _put([x, y]) {
        const now = this.window.get_frame_rect();
        if (now.width && (now.x !== x || now.y !== y))
            this.window.move_frame(false, x, y);
    }

    // --- the keyboard ---
    // The capsule's, or back to the window of before
    focus(capsule) {
        if (!this.window || capsule === this.window.has_focus())
            return;
        if (capsule) {
            this._before = global.display.focus_window;
            this._allowed = true;
            Main.activateWindow(this.window);
        } else {
            this._giveBack(this._before);
        }
    }

    // When a window closes or the workspace changes, GNOME gives the keyboard to one that is left, and the capsule is
    // always there. It is not for it, unless there is nothing else
    _focusChanged() {
        const front = global.display.focus_window;
        if (front && front !== this.window && front !== this._last) {
            this._last = front;
            this.turn++;
        }
        if (!this.window?.has_focus()) {
            this._allowed = false;
            return;
        }
        if ([Clutter.EventType.BUTTON_PRESS, Clutter.EventType.TOUCH_BEGIN].includes(Clutter.get_current_event()?.type()))
            this._allowed = true;
        this._later();
    }

    _later() {
        this._idle ||= GLib.idle_add(GLib.PRIORITY_HIGH, () => {        // before the next key
            this._idle = 0;
            if (!this._allowed && this.window?.has_focus())
                this._giveBack();
            return GLib.SOURCE_REMOVE;
        });
    }

    // The other windows that are seen, the one that was in front last first
    _others() {
        return global.display.get_tab_list(Meta.TabList.NORMAL_ALL, global.workspace_manager.get_active_workspace())
            .filter(window => window !== this.window && !window.minimized);
    }

    // The window in front, for whoever does not count the capsule
    get front() {
        const front = global.display.focus_window;
        if (!front || front !== this.window)
            return front;
        const others = this._others();
        return others.find(window => window === this._before) ?? others[0] ?? null;
    }

    _giveBack(before = null) {
        const others = this._others();
        (others.find(window => window === before) ?? others[0])?.focus(global.get_current_time());
        this._before = null;
    }
}
