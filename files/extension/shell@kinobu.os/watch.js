// A file of the user's that Kinobu's apps write: calls back now and after each change. If it is a link (somebody who keeps their
// settings in another folder), the file it takes to is the one that changes.
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

const LINKS = 8;            // one after the other, at most: they may go in a ring

export class Watch {
    constructor(parts, changed) {
        this._file = Gio.File.new_for_path(GLib.build_filenamev(parts));
        this._changed = changed;
        this._monitors = [this._follow(this._file)];
        this._target = null;
        this._followLink();
        this._changed(this._file);
    }

    _follow(file) {
        const monitor = file.monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, null);
        monitor.connect('changed', (_monitor, _file, _other, event) => {
            if (event === Gio.FileMonitorEvent.CHANGED || event === Gio.FileMonitorEvent.ATTRIBUTE_CHANGED)
                return;
            this._followLink();
            this._changed(this._file);
        });
        return monitor;
    }

    // Where the link takes now, if it is one
    _followLink() {
        let target = this._file;
        for (let links = 0; links < LINKS; links++) {
            try {
                const to = target.query_info('standard::symlink-target', Gio.FileQueryInfoFlags.NOFOLLOW_SYMLINKS, null)
                    .get_attribute_byte_string('standard::symlink-target');
                if (!to)
                    break;
                target = target.get_parent().resolve_relative_path(to);
            } catch {       // nothing there yet
                break;
            }
        }
        if (target.equal(this._target ?? this._file))
            return;
        this._target = target;
        this._monitors.splice(1).forEach(monitor => monitor.cancel());
        if (!target.equal(this._file))
            this._monitors.push(this._follow(target));
    }

    // The file itself: where the link takes, if it is one
    get target() {
        return this._target ?? this._file;
    }

    destroy() {
        this._monitors.forEach(monitor => monitor.cancel());
        this._monitors = [];
    }
}
