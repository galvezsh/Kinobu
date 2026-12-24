// Closing and opening the hand on the touchpad (the thumb and three fingers), as Ripple says: GNOME does nothing with it.
// The app grid and the overview follow the hand, by the same way as GNOME's own swipe; any other action happens once.
import Clutter from 'gi://Clutter';
import Shell from 'gi://Shell';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {ACTIONS} from './actions.js';
import {pinchEnd, pinchOf, pinchPlace, pinchStarts} from './rules.js';

const PHASE = Clutter.TouchpadGesturePhase;
const SETTLE = 250;         // ms, once the hand is let go
const LEAST = 0.001;        // a place that nobody sees: see _go
const STEPS = ['_gestureBegin', '_gestureUpdate', '_gestureEnd'];       // the overview's: not made for extensions, so they may go

export class Pinch {
    constructor(launcher) {
        this._launcher = launcher;
        this._hand = null;
    }

    // The extension goes off with the hand there: the overview is not left half way
    destroy() {
        this._letGo();
    }

    // `slots`: what is chosen for each gesture. The beginning and the end always reach GNOME, as those of the swipes
    event(event, slots) {
        const phase = event.get_gesture_phase();
        if (phase === PHASE.BEGIN) {
            this._letGo();
            const mine = event.get_touchpad_gesture_finger_count() === 4 && ('4-pinch' in slots || '4-spread' in slots);
            this._hand = mine ? {slots, what: null, over: false} : null;
        } else if (phase !== PHASE.UPDATE) {
            this._letGo();
        } else if (this._hand) {
            this._try(() => this._move(-Math.log2(event.get_gesture_pinch_scale())));
            return Clutter.EVENT_STOP;
        }
        return Clutter.EVENT_PROPAGATE;
    }

    // `closed`: how much the hand has closed since it began, in halves; less than 0, it has opened
    _move(closed) {
        const hand = this._hand;
        if (hand.what && !hand.over)
            this._go(pinchPlace(hand, hand.what, closed));
        else if (!hand.over)
            this._begin(closed);
    }

    // Nothing in a dialog, with a menu open or on the lock screen; and nothing yet for a hand that has only brushed it
    _begin(closed) {
        const hand = this._hand, inside = Main.actionMode === Shell.ActionMode.OVERVIEW;
        const what = inside || Main.actionMode === Shell.ActionMode.NORMAL ? pinchOf(hand.slots, closed, inside) : null;
        const overview = Boolean(what?.goal) && STEPS.every(step => typeof Main.overview[step] === 'function');
        const follows = overview && St.Settings.get().enable_animations;
        if (!what || !pinchStarts(closed, follows))
            return;
        hand.what = what;
        hand.over = true;           // done at once, and nothing else until the hand is lifted
        if (!overview) {
            ACTIONS[what.action](this._launcher);
            return;
        }
        // Until it is seen for the first time, the overview says that it is at the windows: in Ubuntu a session begins without it
        const seen = Main.overview.visible;
        Main.overview._gestureBegin({confirmSwipe: (_size, _places, from, back) => Object.assign(hand, seen ? {from, back} : {from: 0, back: 0})});
        hand.over = !follows;
        this._go(follows ? pinchPlace(hand, what, closed) : closed * what.way > 0 ? Math.max(what.goal, hand.back) : 0);
        if (!follows)
            Main.overview._gestureEnd(null, 0, hand.place);
    }

    // The overview takes no heed of 0, and one that has not begun to show cannot be ended
    _go(place) {
        this._hand.place = place;
        Main.overview._gestureUpdate(null, place || LEAST);
    }

    // The end of what follows the hand. One that is "cancelled" is let go too, as in GNOME's own swipe: libinput says so of fingers that
    // leave a tenth of a second one after another
    _letGo() {
        const hand = this._hand;
        this._hand = null;
        if (hand?.what && !hand.over)
            this._try(() => Main.overview._gestureEnd(null, SETTLE, pinchEnd(hand, hand.what)));
    }

    _try(act) {
        try {
            act();
        } catch (e) {
            console.error(`Kinobu: the hand on the touchpad: ${e}`);
        }
    }
}
