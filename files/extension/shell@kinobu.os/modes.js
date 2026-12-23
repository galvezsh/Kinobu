// The theme in both modes. GNOME's own "Dark Style" (the button, Settings > Appearance) changes the mode, and Ubuntu writes Yaru's
// icons with it, over the theme's: here Kinobu's engine is told to put on the pair of the palette, with its icons, its cursor and
// its colours for GTK 3. It writes down which mode it has dressed: with that one there is nothing to do.
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';

import {program} from './texts.js';
import {Watch} from './watch.js';

const SETTLE = 300;         // ms: Settings writes the mode first, and then the icons

export class BothModes {
    constructor(extension) {
        this._engine = program(extension, 'kinobu-theme');
        this._timer = 0;
        this._running = false;
        this._again = false;        // something changed while the engine was running: it may have read what there was before
        this._settings = St.Settings.get();
        this._settings.connectObject('notify::color-scheme', () => this._later(), this);
        this._watch = new Watch([GLib.get_user_state_dir(), 'kinobu', 'look.mode'], file => {
            this._file = file;
            this._later();
        });
    }

    _later() {
        if (this._timer)
            GLib.source_remove(this._timer);
        this._timer = GLib.timeout_add(GLib.PRIORITY_DEFAULT_IDLE, SETTLE, () => {
            this._timer = 0;
            this._look();
            return GLib.SOURCE_REMOVE;
        });
    }

    // The mode that was dressed last: none without a theme of Kinobu's
    _dressed() {
        try {
            return new TextDecoder().decode(this._file.load_contents(null)[1]).trim();
        } catch {
            return '';
        }
    }

    get _mode() {
        return this._settings.color_scheme === St.SystemColorScheme.PREFER_DARK ? 'dark' : 'light';
    }

    _look() {
        if (this._running) {
            this._again = true;
            return;
        }
        const dressed = this._dressed();
        if (!['dark', 'light'].includes(dressed) || dressed === this._mode)
            return;
        const {NONE, STDOUT_SILENCE, STDERR_SILENCE} = Gio.SubprocessFlags;
        const engine = Gio.Subprocess.new([this._engine, 'refresh'], NONE | STDOUT_SILENCE | STDERR_SILENCE);
        this._running = true;
        engine.wait_async(null, () => {
            this._running = false;
            if (!this._gone && this._again)     // one that fails changes nothing, and is not asked for the same again
                this._later();
            this._again = false;
        });
    }

    destroy() {
        this._gone = true;
        this._settings.disconnectObject(this);
        this._watch.destroy();
        if (this._timer)
            GLib.source_remove(this._timer);
        this._timer = 0;
    }
}
