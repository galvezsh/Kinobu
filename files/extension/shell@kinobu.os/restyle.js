// Locking and unlocking, without the wait. GNOME turns every extension off with the lock screen and on again after
// it, and for each one that brings a stylesheet it works out the look of the whole desktop again: a dozen times in
// a row, seconds with the screen still. Here it is done once. Nothing is skipped: every extension stops and starts
// as always, and the stylesheets are loaded in the same order.
//
// Unlocking, the changes of look are held while the extensions start, and done at the end. Only loading can wait:
// what is on the screen points into the stylesheets it was made with, so before one is taken away everything must
// have let go of it, or GNOME Shell crashes (seen in the test VM). The first that is taken away ends the hold.
//
// Locking, the stylesheets that are about to go are left out all at once, with a new theme, before the first
// extension stops: taking away one that the theme does not have costs nothing. The old theme goes by itself when
// nothing on the screen uses it any more.
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import St from 'gi://St';

import {InjectionManager} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {ExtensionState} from 'resource:///org/gnome/shell/misc/extensionUtils.js';

const SIGNAL = {signalId: 'custom-stylesheets-changed'};
const QUIET = 2;        // turns of the main loop without an extension starting or stopping: they are done
const LIMIT = 1000;     // ms: with one that takes longer the look is not held any more
const LOCKED = 'unlock-dialog';     // GNOME's name for the lock screen

// One at a time, and it ends by itself
let held = null;
let waiting = 0;
let kinobu = null;      // the extension: its `sheet` is the one with the theme's colours, loaded by itself

const currentTheme = () => St.ThemeContext.get_for_stage(global.stage).get_theme();

// GNOME's own answer to a new stylesheet waits. The User Themes extension changes the whole theme: then the new one's
function grab() {
    const theme = held.context.get_theme();
    if (theme === held.theme || held.over)
        return;
    if (held.theme)
        GObject.signal_handlers_unblock_matched(held.theme, SIGNAL);
    held.theme = theme;
    GObject.signal_handlers_block_matched(theme, SIGNAL);
}

// The look is worked out now, once, and from here on as always
function letGo() {
    if (held.over)
        return;
    held.over = true;
    St.Theme.prototype.unload_stylesheet = held.unload;
    held.context.disconnect(held.themeId);
    GObject.signal_handlers_unblock_matched(held.theme, SIGNAL);
    held.theme.emit(SIGNAL.signalId);
}

// Unlocked again before every extension had stopped: the ones that never did get back the stylesheet that was left out
function mend() {
    const theme = currentTheme();
    const there = theme.get_custom_stylesheets();
    const running = Main.extensionManager.getUuids().map(uuid => Main.extensionManager.lookup(uuid))
        .filter(({state}) => state === ExtensionState.ACTIVE).map(({stylesheet}) => stylesheet);
    for (const file of [...running, kinobu?.sheet]) {
        if (file && !there.some(other => other.equal(file)))
            theme.load_stylesheet(file);
    }
}

function finish() {
    Main.extensionManager.disconnect(held.extensionsId);
    try {
        mend();
    } catch (e) {
        console.error(`Kinobu: after the unlock: ${e}`);
    }
    letGo();
    held = null;
}

// Holds the changes of look while the extensions start
function hold() {
    if (held)
        return;
    const limit = GLib.get_monotonic_time() + LIMIT * 1000;
    const context = St.ThemeContext.get_for_stage(global.stage);
    const unload = St.Theme.prototype.unload_stylesheet;
    held = {context, limit, unload, quiet: 0, theme: null, over: false};
    grab();
    St.Theme.prototype.unload_stylesheet = function (...args) {
        letGo();
        return unload.apply(this, args);
    };
    held.themeId = context.connect('changed', () => grab());
    held.extensionsId = Main.extensionManager.connect('extension-state-changed', () => {
        held.quiet = 0;
    });
    GLib.timeout_add(GLib.PRIORITY_DEFAULT, 0, () => {
        if (held.quiet++ < QUIET && GLib.get_monotonic_time() < held.limit)
            return GLib.SOURCE_CONTINUE;
        finish();
        return GLib.SOURCE_REMOVE;
    });
}

// Left behind when the extension is turned off by the lock screen: the unlock has to be noticed before the first
// extension starts. Staying on there instead ("unlock-dialog") is worse: GNOME then turns it off and on for each of
// the others, and a quick unlock finds them half way.
function atNextUnlock() {
    if (waiting)
        return;
    waiting = Main.sessionMode.connect('updated', () => {
        if (Main.sessionMode.isLocked)
            return;
        Main.sessionMode.disconnect(waiting);
        waiting = 0;
        hold();
    });
}

// A theme like the one in use, without the stylesheets of the extensions that the lock screen turns off
function leaveOut() {
    const old = currentTheme();
    const going = Main.extensionManager.getUuids().map(uuid => Main.extensionManager.lookup(uuid))
        .filter(({sessionModes}) => !sessionModes.includes(LOCKED)).map(({stylesheet}) => stylesheet);
    going.push(kinobu.sheet);
    const theme = new St.Theme({
        application_stylesheet: old.application_stylesheet,
        theme_stylesheet: old.theme_stylesheet,
        default_stylesheet: old.default_stylesheet,
    });
    for (const file of old.get_custom_stylesheets()) {
        if (!going.some(other => other?.equal(file)))
            theme.load_stylesheet(file);
    }
    St.ThemeContext.get_for_stage(global.stage).set_theme(theme);
}

// Comes before GNOME's own answer to the lock, which is to stop the extensions. Whatever happens here, it locks
export class QuickLock {
    constructor(extension) {
        kinobu = extension;
        this._injections = new InjectionManager();
        this._injections.overrideMethod(Main.sessionMode, 'pushMode', pushMode => function (mode, ...rest) {
            if (mode === LOCKED) {
                try {
                    if (held)
                        letGo();
                    atNextUnlock();
                    leaveOut();
                } catch (e) {
                    console.error(`Kinobu: the lock takes longer: ${e}`);
                }
            }
            return pushMode.call(this, mode, ...rest);
        });
    }

    destroy() {
        this._injections.clear();
    }
}
