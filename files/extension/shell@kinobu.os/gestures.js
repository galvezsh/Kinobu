// Touchpad swipes with 3 and 4 fingers, and the hand that closes and opens (pinch.js): what Ripple wrote in ~/.config/kinobu/ripple.json.
// GNOME's own swipes (change workspace, overview) keep their animation that follows the fingers: those
// events are let through untouched. Any other action takes the swipe before GNOME sees it.
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Shell from 'gi://Shell';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {ACTIONS, PAIRS} from './actions.js';
import {Pinch} from './pinch.js';
import {launcher} from './texts.js';
import {Watch} from './watch.js';

// In touchpad units: about 12 to a millimetre of the fingers on any touchpad
const DECIDE = 20;          // how far before the direction is known
const FIRST_STEP = 60;      // how far before an action runs: a short brush does nothing
const NEXT_STEP = 350;      // and then again while the fingers go on, for the ones that repeat
const REPEATS = new Set(['windows']);   // the only ones that do: skipping five songs at once is no help
const GNOME = 'gnome';

export class Gestures {
    constructor(extension) {
        this._launcher = launcher(extension);
        this._slots = {};
        this._swipe = null;
        this._pinch = new Pinch(this._launcher);
        this._touchpad = new Gio.Settings({schema_id: 'org.gnome.desktop.peripherals.touchpad'});
        this._watch = new Watch([GLib.get_user_config_dir(), 'kinobu', 'ripple.json'], file => this._read(file));
        this._id = global.stage.connect('captured-event::touchpad', (_stage, event) => this._event(event));
    }

    destroy() {
        global.stage.disconnect(this._id);
        this._watch.destroy();
        this._pinch.destroy();
    }

    _read(file) {
        this._slots = {};
        try {
            const [, bytes] = file.load_contents(null);
            const gestures = JSON.parse(new TextDecoder().decode(bytes)).gestures ?? {};
            for (const [slot, action] of Object.entries(gestures)) {
                if (action in (slot.endsWith('-sides') ? PAIRS : ACTIONS))
                    this._slots[slot] = action;
            }
        } catch (e) {
            if (!e.matches?.(Gio.IOErrorEnum, Gio.IOErrorEnum.NOT_FOUND))
                console.error(`Kinobu: ripple.json: ${e.message}`);
        }
    }

    _event(event) {
        if (event.type() === Clutter.EventType.TOUCHPAD_PINCH)
            return this._pinch.event(event, this._slots);
        if (event.type() !== Clutter.EventType.TOUCHPAD_SWIPE)
            return Clutter.EVENT_PROPAGATE;
        const phase = event.get_gesture_phase();
        if (phase === Clutter.TouchpadGesturePhase.BEGIN) {
            const fingers = Math.min(event.get_touchpad_gesture_finger_count(), 4);
            const mine = ['sides', 'up', 'down'].some(way => `${fingers}-${way}` in this._slots);
            this._swipe = mine && Main.actionMode === Shell.ActionMode.NORMAL
                ? {fingers, x: 0, y: 0, action: null, done: 0} : null;
        }
        // The beginning and the end always reach GNOME, so its own state stays right
        if (!this._swipe || phase !== Clutter.TouchpadGesturePhase.UPDATE)
            return Clutter.EVENT_PROPAGATE;

        const swipe = this._swipe;
        const [dx, dy] = event.get_gesture_motion_delta_unaccelerated();
        swipe.x += dx;
        swipe.y += dy;
        if (!swipe.action) {
            if (Math.hypot(swipe.x, swipe.y) < DECIDE)
                return Clutter.EVENT_STOP;
            swipe.sides = Math.abs(swipe.x) > Math.abs(swipe.y);
            const way = swipe.sides ? 'sides' : this._forward(swipe.y) ? 'up' : 'down';
            swipe.action = this._slots[`${swipe.fingers}-${way}`] ?? GNOME;
        }
        if (swipe.action === GNOME)
            return Clutter.EVENT_PROPAGATE;
        this._act(swipe);
        return Clutter.EVENT_STOP;
    }

    // Up, or towards the next one: the same sense as GNOME's own swipes with each way of scrolling
    _forward(distance) {
        return this._touchpad.get_boolean('natural-scroll') ? distance < 0 : distance > 0;
    }

    _act(swipe) {
        const distance = swipe.sides ? swipe.x : swipe.y;
        const step = swipe.done ? NEXT_STEP : FIRST_STEP;
        if (Math.abs(distance) < step || (swipe.done && !REPEATS.has(swipe.action)))
            return;
        swipe.x = swipe.y = 0;
        swipe.done++;
        try {
            if (!swipe.sides) {
                ACTIONS[swipe.action](this._launcher);
                return;
            }
            const rtl = Clutter.get_default_text_direction() === Clutter.TextDirection.RTL;
            PAIRS[swipe.action](this._forward(distance) !== rtl);
        } catch (e) {
            console.error(`Kinobu: ${swipe.action}: ${e}`);
        }
    }
}
