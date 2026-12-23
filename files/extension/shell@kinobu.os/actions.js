// What a gesture can do. The names are the ones in ripple.json and in the app's list (apps/ripple_settings.py).
import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as Util from 'resource:///org/gnome/shell/misc/util.js';

// The windows on this workspace, minimised ones left out, always in the same order
function windows() {
    return global.display.get_tab_list(Meta.TabList.NORMAL, global.workspace_manager.get_active_workspace())
        .filter(w => !w.minimized)
        .sort((a, b) => a.get_stable_sequence() - b.get_stable_sequence());
}

function otherWindow(next) {
    const all = windows();
    if (!all.length)
        return;
    const now = all.indexOf(global.display.focus_window);
    Main.activateWindow(all[now < 0 ? 0 : (now + (next ? 1 : -1) + all.length) % all.length]);
}

function focused(act) {
    const window = global.display.focus_window;
    if (window && window.window_type === Meta.WindowType.NORMAL)
        act(window);
}

// Hides every window of this workspace; the second time brings back all those it hid here, the one that was in use in front
let hidden = [];
function desktop() {
    const open = windows().filter(w => w.can_minimize()), alive = new Set(global.get_window_actors().map(a => a.meta_window));
    hidden = hidden.filter(w => alive.has(w) && w.minimized);
    if (open.length) {
        hidden.push(...open.sort((a, b) => a.get_user_time() - b.get_user_time()));
        open.forEach(w => w.minimize());
        return;
    }
    const here = global.workspace_manager.get_active_workspace(), back = hidden.filter(w => w.located_on_workspace(here));
    hidden = hidden.filter(w => !back.includes(w));
    back.forEach(w => w.unminimize());
    if (back.length)
        Main.activateWindow(back[back.length - 1]);
}

// A media key, as if it came from a keyboard
let keyboard = null;
function press(key) {
    keyboard ??= Clutter.get_default_backend().get_default_seat()
        .create_virtual_device(Clutter.InputDeviceType.KEYBOARD_DEVICE);
    const now = GLib.get_monotonic_time();
    keyboard.notify_keyval(now, key, Clutter.KeyState.PRESSED);
    keyboard.notify_keyval(now, key, Clutter.KeyState.RELEASED);
}

const open = what => launcher => Util.spawn([launcher, what]);

// One direction (up or down). `launcher`: the command that opens Kinobu's windows, for those that need it
export const ACTIONS = {
    'nothing': () => {},
    'overview': () => Main.overview.show(),
    'apps': () => Main.overview.showApps(),
    'desktop': desktop,
    'maximise': () => focused(w => w.is_maximized() ? w.unmaximize() : w.can_maximize() && w.maximize()),
    'minimise': () => focused(w => w.can_minimize() && w.minimize()),
    'close': () => focused(w => w.delete(global.get_current_time())),
    'notifications': () => Main.panel.toggleCalendar(),
    'quick-settings': () => Main.panel.toggleQuickSettings(),
    'screenshot': () => Main.screenshotUI.open(),
    'lock': () => Main.screenShield?.lock(true),
    'play': () => press(Clutter.KEY_AudioPlay),
    'terminal': open('terminal'),
    'browser': open('browser'),
    'agent': open('agent'),
    'willow': open('voice'),
};

// Left and right: the same action, forwards or backwards
export const PAIRS = {
    'nothing': () => {},
    'windows': otherWindow,
    'tracks': next => press(next ? Clutter.KEY_AudioNext : Clutter.KEY_AudioPrev),
};
