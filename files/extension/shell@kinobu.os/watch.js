// A file of the user's that Kinobu's apps write: calls back now and after each change.
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

export class Watch {
    constructor(parts, changed) {
        this._file = Gio.File.new_for_path(GLib.build_filenamev(parts));
        this._changed = changed;
        this._monitor = this._file.monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, null);
        this._monitor.connect('changed', (_monitor, _file, _other, event) => {
            if (event !== Gio.FileMonitorEvent.CHANGED && event !== Gio.FileMonitorEvent.ATTRIBUTE_CHANGED)
                this._changed(this._file);
        });
        this._changed(this._file);
    }

    destroy() {
        this._monitor.cancel();
        this._monitor = null;
    }
}
