// SPDX-License-Identifier: GPL-3.0-or-later
// The prototype that was tried on 2026-12-24 (plan.md, 4 and 8), as it is: a wallpaper for each workspace, kept ready, asked in the one place
// where GNOME makes them. The idea and the places that it changes are of workspace-wallpapers, by Jonathan Lambrechts (corjix), GPL-2.0-or-later:
// github.com/jonathan-lambrechts/gnome-workspace-wallpapers. Nothing uses it; it goes with W2 (tasks.md). What it lacks: plan.md, 5.
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import {InjectionManager} from 'resource:///org/gnome/shell/extensions/extension.js';
import {BackgroundManager} from 'resource:///org/gnome/shell/ui/background.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Workspace} from 'resource:///org/gnome/shell/ui/workspace.js';
import {WorkspaceBackground} from 'resource:///org/gnome/shell/ui/workspaceAnimation.js';

const SCHEMA = 'org.gnome.desktop.background';
const AROUND = ['primary-color', 'secondary-color', 'color-shading-type', 'picture-options'];
const SETTLED = 2000;
const SHARE = 32;                 // of the computer's memory, one part in so many for the pictures kept ready
let throughLock = null;            // the pictures and who draws them while the screen is locked: GNOME turns this extension off, and not all the others

export class EachWallpaper {
    constructor(uris) {
        this._settings = new Gio.Settings({schema_id: SCHEMA});
        this._pictures = throughLock?.pictures ?? new Map();        // address -> GNOME's Background, kept
        this._managers = throughLock?.managers ?? new Map();        // who draws one -> its workspace, or null: the one that is open
        throughLock = null;
        this._building = undefined;
        this._take(uris);
        const drawn = Main.layoutManager._bgManagers[0]?.backgroundActor?.content.background;
        this._Background = drawn?.constructor;
        if (!this._Background?.prototype._loadFile)
            throw new Error('GNOME keeps its wallpapers in another way');
        const each = this;
        this._changes = new InjectionManager();
        this._changes.overrideMethod(BackgroundManager.prototype, '_createBackgroundActor', original => function () {
            if (this._settingsSchema !== SCHEMA)
                return original.call(this);
            if (!each._managers.has(this)) {
                for (const manager of each._managers.keys())
                    manager.backgroundActor === null && each._managers.delete(manager);
                each._managers.set(this, each._building ?? null);
            }
            if (each._starting)
                each._quiet.add(this);
            const own = this._backgroundSource;
            this._backgroundSource = {getBackground: monitor => each._picture(this, monitor) ?? own.getBackground(monitor)};
            try {
                return original.call(this);
            } finally {
                this._backgroundSource = own;
            }
        });
        this._changes.overrideMethod(BackgroundManager.prototype, '_swapBackgroundActor', original => function () {
            if (!each._quiet?.has(this))
                return original.call(this);
            each._quiet.delete(this);
            const old = this.backgroundActor;
            this.backgroundActor = this._newBackgroundActor;
            this._newBackgroundActor = null;
            this.emit('changed');
            old.destroy();
        });
        const during = (what, original) => function (...args) {
            const before = each._building;
            each._building = what(this, args);
            try {
                return original.apply(this, args);
            } finally {
                each._building = before;
            }
        };
        this._changes.overrideMethod(WorkspaceBackground.prototype, '_createBackground', original => during(me => me._workspace, original));
        this._changes.overrideMethod(Workspace.prototype, '_init', original => during((me, args) => args[0], original));
        this._quiet = new Set();
        this.kept = +new TextDecoder().decode(GLib.file_get_contents('/proc/meminfo')[1]).match(/^MemTotal:\s+(\d+)/)[1] * 1024 / SHARE;
        const wm = global.workspace_manager;
        this._ids = ['workspace-switched', 'workspaces-reordered', 'notify::n-workspaces'].map(s => wm.connect(s, () => {
            this._refresh(true); this._write();
        }));
        this._picked = this._settings.connect('changed', (s, key) => key.startsWith('picture-uri') && this._pick());
        this._interface = new Gio.Settings({schema_id: 'org.gnome.desktop.interface'});
        this._mode = this._interface.connect('changed::color-scheme', () => { this._refresh(false); this._readySoon(); });
        this._mutter = new Gio.Settings({schema_id: 'org.gnome.mutter'});
        this._alone = this._mutter.connect('changed::workspaces-only-on-primary', () => this._refresh(true));
        // Whoever draws GNOME's wallpaper already, Blur my Shell too, asks for it again when GNOME says that it is another one
        for (const manager of Main.layoutManager._bgManagers)
            this._managers.set(manager, null);
        this._starting = true;
        for (const shared of Object.values(Main.layoutManager._bgManagers[0]._backgroundSource._backgrounds))
            shared.emit('bg-changed');
        this._starting = false;
        this._refresh(true);
        this._readySoon();
    }

    /** The list as it can be used: what is not a picture of this computer counts as none. A place is an address, or two: by day and by night. */
    _take(list) {
        const good = uri => {
            if (typeof uri !== 'string' || !uri.startsWith('file:///'))
                return '';
            const file = Gio.File.new_for_uri(uri);
            return file.get_path() && file.query_file_type(Gio.FileQueryInfoFlags.NONE, null) === Gio.FileType.REGULAR ? uri : '';
        };
        this._each = (Array.isArray(list) ? list : []).slice(0, 12).map(one => {
            const [day, night] = (Array.isArray(one) ? one : [one]).map(good);
            return [day || night || '', night || day || ''];
        });
    }

    set(uris) { this._take(uris); this._refresh(false); this._drop(); this._write(); this._readySoon(); }

    /** The address of a place; one with none has that of the first that has it. */
    _of(index, night = this._interface?.get_string('color-scheme') === 'prefer-dark') {
        return (this._each[index]?.[0] ? this._each[index] : this._each.find(pair => pair[0]))?.[+night] ?? '';
    }

    _index(workspace) {
        const wm = global.workspace_manager;
        for (let i = 0; workspace && i < wm.get_n_workspaces(); i++) {
            if (wm.get_workspace_by_index(i) === workspace)
                return i;
        }
        return wm.get_active_workspace_index();
    }

    _picture(manager, monitor) {
        const alone = Meta.prefs_get_workspaces_only_on_primary() && monitor !== Main.layoutManager.primaryIndex;
        return this._background(this._of(alone ? 0 : this._index(this._managers.get(manager))), monitor);
    }

    _background(uri, monitor) {
        const file = uri.startsWith('file:///') ? Gio.File.new_for_uri(uri) : null;
        if (!file)
            return null;
        const timed = uri.endsWith('.xml');
        const key = timed ? `${monitor} ${uri}` : uri;
        if (!this._pictures.has(key)) {
            const made = new this._Background({monitorIndex: timed ? monitor : 0, layoutManager: Main.layoutManager, settings: this._around(key), file,
                style: this._settings.get_enum('picture-options')});
            const pictures = this._pictures;
            made._kinobu = made.connect('bg-changed', () => { pictures.delete(key); made.disconnect(made._kinobu); made.destroy(); });
            this._pictures.set(key, made);
        }
        return this._pictures.get(key);
    }

    _let(key) { const old = this._pictures.get(key); if (old) { this._pictures.delete(key); old.disconnect(old._kinobu); old.destroy(); } }

    /** GNOME's settings as a Background asks for them, without the address: another one there is not a change of this picture. */
    _around(key) {
        const settings = this._settings, ids = new Map();
        return {
            schema_id: `${SCHEMA} ${key}`,       // GNOME keeps one timed wallpaper for each of these
            get_string: k => settings.get_string(k), get_enum: k => settings.get_enum(k),
            connectObject: (signal, call, owner) => ids.set(owner, AROUND.map(k => settings.connect(`changed::${k}`, call))),
            disconnectObject: owner => { ids.get(owner)?.forEach(id => settings.disconnect(id)); ids.delete(owner); },
        };
    }

    _refresh(quiet) {
        for (const manager of [...this._managers.keys()]) {
            if (!manager.backgroundActor) {
                this._managers.delete(manager);
                continue;
            }
            const wanted = this._picture(manager, manager._monitorIndex);
            const now = (manager._newBackgroundActor ?? manager.backgroundActor).content.background;
            if (!wanted || wanted === now)
                continue;
            quiet ? this._quiet.add(manager) : this._quiet.delete(manager);
            manager._updateBackgroundActor();
        }
    }

    _drop() {
        const used = new Set(); for (let i = 0; i < global.workspace_manager.get_n_workspaces(); i++) used.add(this._of(i));
        for (const key of [...this._pictures.keys()])
            if (!used.has(key.slice(key.indexOf('file:')))) this._let(key);
    }

    /** The addresses by nearness to the workspace that is open. */
    _near() {
        const wm = global.workspace_manager, here = wm.get_active_workspace_index();
        const places = [...Array(wm.get_n_workspaces()).keys()].sort((a, b) => Math.abs(a - here) - Math.abs(b - here));
        return [...new Set(places.map(i => this._of(i)))].filter(uri => uri);
    }

    _bytes(uri) {
        const texture = Meta.BackgroundImageCache.get_default().load(Gio.File.new_for_uri(uri)).get_texture();
        return texture ? texture.get_width() * texture.get_height() * 4 * 4 / 3 : 0;
    }

    /** Those of the other workspaces, one after another and the nearest first, while they fit; what does not fit goes when nobody draws it. */
    _readySoon(wait = 500) {
        if (this._soon) GLib.source_remove(this._soon);
        this._soon = GLib.timeout_add(GLib.PRIORITY_LOW, wait, () => {
            this._soon = 0;
            let bytes = 0;
            for (const uri of this._near().filter(one => !one.endsWith('.xml'))) {
                const there = this._pictures.get(uri);
                if (!there && bytes < this.kept) {
                    const made = this._background(uri, 0);
                    const id = made?.connect('loaded', () => { made.disconnect(id); this._changes && this._readySoon(100); });
                    break;
                }
                bytes += there?.isLoaded ? this._bytes(uri) : 0;
                if (there && bytes > this.kept && bytes > this._bytes(uri) && !Main.overview.visible && !Main.wm._workspaceAnimation._switchData)
                    this._free(uri);
            }
            this.bytes = bytes;
            return GLib.SOURCE_REMOVE;
        });
    }

    /** Lets go of one that nobody draws, and of its memory now: JavaScript would take minutes. */
    _free(key) { const old = this._pictures.get(key); this._let(key); old?.set_file(null, old._style); }

    _write() {
        if (this._later) GLib.source_remove(this._later);
        this._later = GLib.timeout_add(GLib.PRIORITY_LOW, SETTLED, () => { this._later = 0; this._writeNow(); this._readySoon(); return GLib.SOURCE_REMOVE; });
    }

    _writeNow() {
        const here = global.workspace_manager.get_active_workspace_index(), pair = [this._of(here, false), this._of(here, true)];
        const now = ['picture-uri', 'picture-uri-dark'].map(k => this._settings.get_string(k));
        if (!pair[0] || pair.every((uri, i) => uri === now[i]))
            return;
        this._wrote = pair;
        const together = new Gio.Settings({schema_id: SCHEMA});
        together.delay(); together.set_string('picture-uri', pair[0]); together.set_string('picture-uri-dark', pair[1]); together.apply();
    }

    /** What somebody has just chosen in GNOME: of the workspace that is open. Both addresses come one after the other. */
    _pick() {
        if (this._choosing) return;
        this._choosing = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 100, () => {
            this._choosing = 0;
            const here = global.workspace_manager.get_active_workspace_index();
            const now = ['picture-uri', 'picture-uri-dark'].map(k => this._settings.get_string(k));
            const same = pair => pair && pair.every((uri, i) => uri === now[i]);
            if (!same(this._wrote) && !same(this._each[here])) {
                const list = this._each.map(pair => pair); while (list.length <= here) list.push(['', '']);
                list[here] = now; this.set(list);
            }
            return GLib.SOURCE_REMOVE;
        });
    }

    destroy() {
        for (const id of this._ids) global.workspace_manager.disconnect(id);
        this._settings.disconnect(this._picked); this._interface.disconnect(this._mode); this._mutter.disconnect(this._alone);
        if (this._later) this._writeNow();
        for (const t of ['_soon', '_later', '_choosing']) if (this[t]) GLib.source_remove(this[t]);
        this._changes.clear();
        if (Main.sessionMode.isLocked) { throughLock = {pictures: this._pictures, managers: this._managers}; return; }
        const drawing = [...this._managers.keys()].filter(m => m.backgroundActor);
        for (const manager of drawing) manager._updateBackgroundActor();
        for (const key of [...this._pictures.keys()]) this._let(key);
        this._managers.clear(); this._changes = null;
    }
}
