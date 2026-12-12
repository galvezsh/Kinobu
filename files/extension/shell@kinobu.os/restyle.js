// Unlocking, without the wait. GNOME turns every extension off with the lock screen and on again after it, and
// for each one that brings a stylesheet it works out the look of the whole desktop again: a dozen times in a row,
// seconds with the screen still. Here those are held while the extensions start, and done once at the end.
// Nothing is skipped: the stylesheets are loaded as always and in the same order.
//
// Only loading can wait. What is on the screen points into the stylesheets it was made with, so before one is
// taken away everything must have let go of it, or GNOME Shell crashes (seen in the test VM): the first that
// is taken away ends the hold, and the rest goes GNOME's own way.
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const SIGNAL = {signalId: 'custom-stylesheets-changed'};
const QUIET = 2;        // turns of the main loop without an extension starting or stopping: they are done
const LIMIT = 1000;     // ms: with one that takes longer the look is not held any more

// One at a time, and it ends by itself
let held = null;
let waiting = 0;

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

function finish() {
    Main.extensionManager.disconnect(held.extensionsId);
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

// Called when the extension is turned off. With the screen locked one thing is left behind: the wait for the unlock,
// which has to be noticed before the first extension starts. Staying on there instead ("unlock-dialog") is
// worse: GNOME then turns it off and on for each of the others, and a quick unlock finds them half way.
export function atNextUnlock() {
    if (waiting || !Main.sessionMode.isLocked)
        return;
    waiting = Main.sessionMode.connect('updated', () => {
        if (Main.sessionMode.isLocked)
            return;
        Main.sessionMode.disconnect(waiting);
        waiting = 0;
        hold();
    });
}
