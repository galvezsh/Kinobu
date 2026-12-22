// Willow's capsule (src/kinobu/apps/willow_capsule.py) in its place: at the bottom, in the middle, over Ubuntu's dock while
// it is seen, above the other windows, and without taking the keyboard from the one in front. An ordinary window for GNOME until
// its name is known; it is hidden when Willow closes, and each time that it comes back it is a new one here.
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {capsulePlace, dockRoom, dockSeen, isOver} from './rules.js';

const APP = 'os.kinobu.Voice', TITLE = 'Willow';    // its other windows have other titles
const DOCK = 'org.gnome.shell.extensions.dash-to-dock', DOCK_ACTOR = 'dashtodockContainer';
const LOOK = 200;           // ms, while the pointer keeps it where it is

// What its settings say of Ubuntu's dock, which may not be installed
function dock() {
    const schema = Gio.SettingsSchemaSource.get_default().lookup(DOCK, true);
    const settings = schema && new Gio.Settings({settings_schema: schema});
    return settings ? {position: settings.get_string('dock-position'), fixed: settings.get_boolean('dock-fixed'),
        icons: settings.get_int('dash-max-icon-size'), pace: settings.get_double('animation-time') * 1000} : {};
}

const isCapsule = window => window.get_wm_class() === APP && window.get_title() === TITLE;

export class Capsule {
    constructor() {
        this.window = null;
        this._allowed = false;      // it was clicked
        this._idle = 0;
        this._over = false;
        this._dock = null;          // Ubuntu's, on its screen
        this._raised = false;       // it is over the dock
        this._wait = 0;
        this.turn = 0;              // how many times another window came in front
        this._last = global.display.focus_window;
        global.display.connectObject(
            'notify::focus-window', () => this._focusChanged(),
            'window-created', (_display, window) => this._born(window),
            'workareas-changed', () => this._home(),
            'grab-op-end', (_display, window) => {
                this._moved(window);
                this._follow(true);
            }, this);
        Main.overview.connectObject('hidden', () => this._follow(), this);
        // The dock is made again when one of its settings changes
        Main.layoutManager.uiGroup.connectObject('child-added', (_group, actor) => {
            if (actor.name === DOCK_ACTOR) {
                this._watchDock();
                this._follow();
            }
        }, this);
        global.workspace_manager.connectObject('active-workspace-changed', () => this._later(), this);
        // After an unlock it may be there already
        const there = global.get_window_actors().map(actor => actor.meta_window).find(isCapsule);
        if (there)
            this._take(there);
    }

    destroy() {
        global.display.disconnectObject(this);
        global.workspace_manager.disconnectObject(this);
        Main.overview.disconnectObject(this);
        Main.layoutManager.uiGroup.disconnectObject(this);
        this._leaveDock();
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
        // One that comes without the keyboard, and that Ubuntu's dock does not count: it hides from the rest when they are over it
        window.set_type(Meta.WindowType.OVERRIDE_OTHER);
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
            'unmanaged', () => {
                this.window = null;
                this._leaveDock();
            }, this);
        if (window.is_above()) {
            this._seen = true;
            this._watchDock();
            this._raised = dockSeen(this._dock);
            this._moved(window);
        } else if (window.get_compositor_private()?.visible) {
            this._shown();
        }
    }

    _shown() {
        this._seen = true;
        this.window.make_above();
        this.window.stick();
        this._watchDock();
        this._raised = dockSeen(this._dock);
        this._home();
        Main.overview.hide();       // it is not drawn there: it would listen unseen
    }

    get _screen() {
        return Main.layoutManager.monitors[this._monitor ?? this.window.get_monitor()] ?? Main.layoutManager.primaryMonitor;
    }

    // Where it belongs, unless the person has moved it. Not before it is shown: mutter would put it in a corner then.
    // `slowly`: with the dock, at its pace
    _home(slowly = false) {
        if (!this._seen || !this.window || this._anchor)
            return;
        const monitor = this._screen, its = dock();
        const area = Main.layoutManager.getWorkAreaForMonitor(monitor.index);
        this._put(capsulePlace(area, monitor, this.window.get_frame_rect(), dockRoom({...its, shown: this._raised})), slowly ? its.pace : 0);
    }

    // --- the dock ---
    // Its own signals say only when the pointer calls it, and not when a window covers it: what is looked at is how much of it
    // is out, and at the end of each of its movements too
    _watchDock() {
        this._leaveDock();
        if (!this.window || !this._seen)
            return;
        const index = this._screen.index;
        this._dock = Main.layoutManager.uiGroup.get_children().find(actor => actor.name === DOCK_ACTOR && actor.monitorIndex === index) ?? null;
        this._dock?.connectObject('destroy', () => {
            this._dock = null;
            this._follow();
        }, this);
        this._dock?.child.connectObject('notify::slide-x', () => this._follow(), 'transitions-completed', () => this._follow(), this);
    }

    _leaveDock() {
        if (this._wait)
            GLib.source_remove(this._wait);
        this._wait = 0;
        this._dock?.child?.disconnectObject(this);
        this._dock?.disconnectObject(this);
        this._dock = null;
    }

    // Up when the dock comes out, and down when it hides: not from under the pointer, which may be going to one of its buttons.
    // While something is dragged, or in the overview, it waits for the end of that
    _follow(dropped = false) {
        const seen = dockSeen(this._dock);
        if (!this._seen || !this.window || seen === this._raised || Main.overview.visible || !dropped && global.display.is_grabbed())
            return;
        if (!seen && isOver(global.get_pointer(), this.window.get_frame_rect())) {
            this._wait ||= GLib.timeout_add(GLib.PRIORITY_DEFAULT, LOOK, () => {
                this._wait = 0;
                this._follow();
                return GLib.SOURCE_REMOVE;
            });
            return;
        }
        this._raised = seen;
        this._home(true);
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

    // The window goes there at once, and what is seen of it takes `pace` ms from where it was
    _put([x, y], pace = 0) {
        const now = this.window.get_frame_rect(), actor = this.window.get_compositor_private();
        if (!now.width || now.x === x && now.y === y)
            return;
        const from = now.y + actor.translation_y;
        this.window.move_frame(false, x, y);
        if (!pace)
            return;
        actor.translation_y = from - y;
        actor.ease({translation_y: 0, duration: pace, mode: Clutter.AnimationMode.EASE_OUT_QUAD});
    }

    // --- the keyboard ---
    // Back to the window of before, if the capsule has it
    giveBack() {
        if (this.window?.has_focus())
            this._others()[0]?.focus(global.get_current_time());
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
            if (!this._allowed)
                this.giveBack();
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
        return this._others()[0] ?? null;
    }
}
