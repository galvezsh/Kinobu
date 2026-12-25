// The theme's colours in the top bar, the calendar with the notifications and the quick settings: a
// stylesheet the look writes for each mode, loaded over GNOME's own. Only colours; removing the file is undoing it.
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {Watch} from './watch.js';

export class PanelColours {
    constructor() {
        this._loaded = null;
        this._ready = false;
        this._settings = St.Settings.get();
        // A theme writes both: only that of the mode in use is worth working out the look of the whole desktop again
        this._watches = ['dark', 'light'].map(mode =>
            new Watch([GLib.get_user_data_dir(), 'kinobu', `shell-${mode}.css`], () => this._ready && mode === this._mode && this._load()));
        this._settings.connectObject(
            'notify::color-scheme', () => this._load(),
            'notify::shell-color-scheme', () => this._load(),       // Ubuntu's: only the panels
            'notify::high-contrast', () => this._load(), this);
        this._ready = true;     // each watch calls back at once: the look is worked out only here
        this._load();
    }

    // Of the panels, which may not be that of the apps
    get _mode() {
        return Main.getStyleVariant() === 'dark' ? 'dark' : 'light';
    }

    // The file of the mode in use; none with high contrast, whose colours are there to be read
    _file() {
        if (this._settings.high_contrast)
            return null;
        const file = Gio.File.new_for_path(
            GLib.build_filenamev([GLib.get_user_data_dir(), 'kinobu', `shell-${this._mode}.css`]));
        return file.query_exists(null) ? file : null;
    }

    get sheet() {
        return this._loaded;
    }

    _unload() {
        if (this._loaded)
            St.ThemeContext.get_for_stage(global.stage).get_theme().unload_stylesheet(this._loaded);
        this._loaded = null;
    }

    _load() {
        this._unload();
        const file = this._file();
        if (!file)
            return;
        try {
            // With a byte that is not UTF-8, GNOME would never come back from reading it: at this login, and at the next one
            new TextDecoder('utf-8', {fatal: true}).decode(file.load_contents(null)[1]);
            St.ThemeContext.get_for_stage(global.stage).get_theme().load_stylesheet(file);
            this._loaded = file;
        } catch (e) {
            console.error(`Kinobu: the panels keep GNOME's colours: ${e.message}`);
        }
    }

    destroy() {
        this._settings.disconnectObject(this);
        this._watches.forEach(watch => watch.destroy());
        this._unload();
    }
}
