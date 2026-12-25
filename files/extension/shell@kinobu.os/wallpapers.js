// SPDX-License-Identifier: GPL-3.0-or-later
// A wallpaper for each workspace. The idea, and the places of GNOME that it changes, are of workspace-wallpapers, by Jonathan Lambrechts
// (corjix), GPL-2.0-or-later: github.com/jonathan-lambrechts/gnome-workspace-wallpapers.
//
// ~/.local/state/kinobu/wallpapers.json says which picture each workspace has (specs/wallpapers/plan.md). Whoever draws a wallpaper in GNOME
// (the desktop, a slide between workspaces, the overview, Blur my Shell) asks for it in one place, BackgroundManager: there it is given that of
// the workspace that it draws. The pictures are kept in memory while they fit, or each slide would wait for the disk. GNOME's own setting
// follows the workspace in use when it rests: a picture that the person chooses is known by its being another one than what was written.
import GDesktopEnums from 'gi://GDesktopEnums';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';

import {InjectionManager} from 'resource:///org/gnome/shell/extensions/extension.js';
import {BackgroundManager} from 'resource:///org/gnome/shell/ui/background.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Workspace} from 'resource:///org/gnome/shell/ui/workspace.js';
import {ExtensionState} from 'resource:///org/gnome/shell/misc/extensionUtils.js';

import {byNearness, isPick, keptOf, wallpaperOf, wallpapersOf, withPick} from './rules.js';
import {Watch} from './watch.js';

const ORIGINAL = 'workspace-wallpapers@jonathan.aljl.eu';
const SCHEMA = 'org.gnome.desktop.background';
const PICTURE = ['picture-uri', 'picture-uri-dark'];
const AROUND = ['picture-options', 'primary-color', 'secondary-color', 'color-shading-type'];   // what else a wallpaper is made of
const LIST = [GLib.get_user_state_dir(), 'kinobu', 'wallpapers.json'];
const SHARE = 32;                   // the pictures kept ready take one part in so many of the computer's memory, at most
const READ = 500, NEXT = 100;       // ms: after a change, the first picture is read; and after each one, the next
const REST = 2000;                  // ms without changes: GNOME's setting is written, and what is not used is let go
const PICKED = 100;                 // ms: GNOME's Settings writes one address, and then the other

// Something to do in a while. Asked for again, the wait begins again
class Later {
    constructor(wait, what) {
        this._wait = wait;
        this._what = what;
        this._id = 0;
    }

    get waiting() {
        return this._id !== 0;
    }

    start(wait = this._wait) {
        this.stop();
        this._id = GLib.timeout_add(GLib.PRIORITY_LOW, wait, () => {
            this._id = 0;
            this._what();
            return GLib.SOURCE_REMOVE;
        });
    }

    // Now, if it was waiting
    hurry() {
        if (!this.waiting)
            return;
        this.stop();
        this._what();
    }

    stop() {
        if (this._id)
            GLib.source_remove(this._id);
        this._id = 0;
    }
}

const isTimed = uri => uri.endsWith('.xml');        // one that changes with the hour: GNOME makes it for each screen

// The pictures in memory, each one in GNOME's own Background: it brings the colour behind a transparent one, the timed ones, a file that
// changes and what a suspend does. They outlive the part while the screen is locked
class Pictures {
    constructor(Background) {
        this._Background = Background;
        this._settings = new Gio.Settings({schema_id: SCHEMA});
        this._there = new Map();        // the address (a timed one: the screen and the address) -> its Background
        this._leaving = new Set();      // of no use any more: they go when nobody draws them
        this._made = new WeakSet();
        this.sizes = {};                // address -> bytes, of those that were read once
        this.bad = new Set();           // the addresses of files that are there and are not pictures
        this.told = null;               // who wants to know of each one that is read (`loaded`) or that has to be made again (`changed`)
        Main.layoutManager.connectObject('monitors-changed', () => this._screens(), this);
    }

    _key(uri, monitor) {
        return isTimed(uri) ? `${monitor} ${uri}` : uri;
    }

    has(uri, monitor) {
        return this._there.has(this._key(uri, monitor));
    }

    get(uri, monitor) {
        const key = this._key(uri, monitor);
        if (!this._there.has(key))
            this._there.set(key, this._make(uri, monitor, key));
        return this._there.get(key);
    }

    // One of these, and not GNOME's
    made(background) {
        return this._made.has(background);
    }

    get loading() {
        return [...this._there.values()].some(picture => !picture.isLoaded);
    }

    _make(uri, monitor, key) {
        const file = Gio.File.new_for_uri(uri);
        const made = new this._Background({
            monitorIndex: isTimed(uri) ? monitor : 0, layoutManager: Main.layoutManager, settings: this._around(key), file,
            style: this._settings.get_enum('picture-options'),
        });
        // GNOME never says that a timed one with nothing in it is loaded, and its own start waits for the wallpaper
        made._updateAnimation = function () {
            this._Background.prototype._updateAnimation.call(made);
            if (!made._animation.keyFrameFiles.length)
                made._setLoaded();
        }.bind(this);
        made.connectObject(
            'loaded', () => this._loaded(uri, made._animation?.keyFrameFiles ?? [file]),
            'bg-changed', () => {
                this._leave(key);
                this.told?.changed();
            }, this);
        this._made.add(made);
        return made;
    }

    // GNOME's settings as a Background asks for them, without the address: another one there is not a change of this picture
    _around(key) {
        const settings = this._settings;
        return {
            schema_id: `${SCHEMA} ${key}`,      // GNOME keeps one timed wallpaper for each of these names
            get_string: name => settings.get_string(name),
            get_enum: name => settings.get_enum(name),
            connectObject: (_signal, changed, owner) => settings.connectObject(...AROUND.flatMap(name => [`changed::${name}`, changed]), owner),
            disconnectObject: owner => settings.disconnectObject(owner),
        };
    }

    // How much it takes, with the smaller copies of it that the card keeps; or that it is not a picture
    _loaded(uri, files) {
        const images = files.map(file => Meta.BackgroundImageCache.get_default().load(file));
        const textures = images.map(image => image.get_texture()).filter(texture => texture);
        this.sizes[uri] = textures.reduce((bytes, texture) => bytes + texture.get_width() * texture.get_height() * 4 * 4 / 3, 0);
        if (!textures.length && images.every(image => image.is_loaded()))
            this.bad.add(uri);
        this.told?.loaded(this.bad.has(uri));
    }

    _leave(key) {
        const old = this._there.get(key);
        this._there.delete(key);
        old.disconnectObject(this);
        this._leaving.add(old);
    }

    // The timed ones have a picture for each shape of screen
    _screens() {
        for (const [key, picture] of [...this._there].filter(([one]) => isTimed(one))) {
            if (picture._monitorIndex < Main.layoutManager.monitors.length)
                picture.updateResolution();
            else
                this._leave(key);
        }
        for (const old of this._leaving) {
            if (old._monitorIndex >= Main.layoutManager.monitors.length)
                this._end(old);
        }
        this.told?.changed();
    }

    // GNOME fails with one that is let go before it is read: that one waits
    _end(old) {
        if (!old.isLoaded)
            return false;
        this._leaving.delete(old);
        old.destroy();
        return true;
    }

    // Lets go of all but `kept` that nobody draws. Whether there is one that still has to go
    sweep(kept, drawn) {
        for (const [key, picture] of [...this._there]) {
            if (!drawn.has(picture) && !kept.some(uri => key === uri || isTimed(uri) && key.endsWith(` ${uri}`)))
                this._leave(key);
        }
        for (const old of [...this._leaving]) {
            if (!drawn.has(old) && this._end(old))
                old.set_file(null, GDesktopEnums.BackgroundStyle.NONE);     // its memory, now: JavaScript would take minutes
        }
        return this._leaving.size > 0;
    }

    // None is of use any more
    clear() {
        [...this._there.keys()].forEach(key => this._leave(key));
    }

    // Whoever is still drawing one goes on with it
    destroy() {
        Main.layoutManager.disconnectObject(this);
        this.clear();
        for (const old of [...this._leaving]) {
            if (!this._end(old))
                old.connectObject('loaded', () => this._end(old), this);
        }
    }
}

// The file as it is written; null without it
function contentsOf(file) {
    try {
        return new TextDecoder().decode(file.load_contents(null)[1]);
    } catch {
        return null;
    }
}

function isThere(uri) {
    const file = Gio.File.new_for_uri(uri);
    return file.get_path() !== null && file.query_file_type(Gio.FileQueryInfoFlags.NONE, null) === Gio.FileType.REGULAR;
}

// The workspace that is drawn around this actor: a panel of a slide says it, and so does a workspace of the overview once it is made
function workspaceAround(actor) {
    for (; actor; actor = actor.get_parent()) {
        const workspace = actor.metaWorkspace ?? actor._workspace;
        if (workspace instanceof Meta.Workspace)
            return workspace;
    }
    return null;
}

const here = () => global.workspace_manager.get_active_workspace_index();
const sliding = () => Boolean(Main.wm._workspaceAnimation?._switchData);
const originalIsOn = () => Main.extensionManager.lookup(ORIGINAL)?.state === ExtensionState.ACTIVE;

// The class of GNOME's wallpapers, which it does not give, and those that it has now. Asked with one that nobody sees: at a login the
// extensions may start before the desktop has its own
function ofGnome() {
    const container = new Meta.BackgroundGroup();
    const manager = new BackgroundManager({container, monitorIndex: 0, controlPosition: false});
    const Background = manager.backgroundActor.content.background.constructor;
    const shared = Object.values(manager._backgroundSource._backgrounds);
    manager.destroy();
    container.destroy();
    const asked = ['_loadFile', '_updateAnimation', '_setLoaded', 'updateResolution'].every(name => Background.prototype[name]) &&
        ['_createBackgroundActor', '_updateBackgroundActor', '_swapBackgroundActor'].every(name => BackgroundManager.prototype[name]);
    if (!asked)
        throw new Error('GNOME draws its wallpapers in another way');
    return {Background, shared};
}

// With the screen locked GNOME turns this extension off, and not all those who draw a wallpaper: what there is waits here, whole
let throughLock = null;

export class EachWallpaper {
    constructor() {
        const {Background, shared} = ofGnome();
        this._pictures = throughLock?.pictures ?? new Pictures(Background);
        this._managers = throughLock?.managers ?? new Map();        // who draws a wallpaper -> its workspace; null: the one in use
        this._text = throughLock?.text ?? null;                     // of the list
        throughLock = null;
        this._quiet = new WeakSet();        // of these, those that change with no fade
        this._making = undefined;           // the workspace that the overview is making
        this._pickedIn = null;              // the place of the workspace where somebody has just chosen one
        this._room = Number(new TextDecoder().decode(GLib.file_get_contents('/proc/meminfo')[1]).match(/^MemTotal:\s+(\d+)/)[1]) * 1024 / SHARE;
        this._settings = new Gio.Settings({schema_id: SCHEMA});
        this._wrote = this._written;        // GNOME's two addresses, as far as is known here: another two are the person's
        this._interface = new Gio.Settings({schema_id: 'org.gnome.desktop.interface'});
        this._mutter = new Gio.Settings({schema_id: 'org.gnome.mutter'});
        this._reading = new Later(READ, () => this._read());
        this._resting = new Later(REST, () => this._rest());
        this._picking = new Later(PICKED, () => this._pick());
        this._watch = new Watch(LIST, file => this._use(contentsOf(file)));
        this._take();
        this._aside = originalIsOn();
        this._pictures.told = {
            loaded: bad => this._loaded(bad),
            changed: () => {        // its file may be gone
                this._take();
                this._soon();
            },
        };
        this._override();
        this._follow();
        // Whoever draws GNOME's own wallpaper already asks for it again when GNOME says that it is another one: so they are known
        Main.layoutManager._bgManagers.forEach(manager => this._add(manager, null));
        this._starting = true;
        shared.forEach(background => background.emit('bg-changed'));
        this._starting = false;
        this._refresh(true);
        this._soon();
    }

    _override() {
        const each = this;
        this._changes = new InjectionManager();
        this._changes.overrideMethod(BackgroundManager.prototype, '_createBackgroundActor', original => function () {
            if (this._settingsSchema !== SCHEMA)
                return original.call(this);
            each._know(this);
            const own = this._backgroundSource;
            this._backgroundSource = {getBackground: monitor => each._wanted(this, monitor) ?? own.getBackground(monitor)};
            try {
                return original.call(this);
            } finally {
                this._backgroundSource = own;
            }
        });
        this._changes.overrideMethod(BackgroundManager.prototype, '_swapBackgroundActor', original => function () {
            if (!each._quiet.delete(this)) {
                original.call(this);
                return;
            }
            const old = this.backgroundActor;
            this.backgroundActor = this._newBackgroundActor;
            this._newBackgroundActor = null;
            this.emit('changed');
            old.destroy();
        });
        this._changes.overrideMethod(Workspace.prototype, '_init', original => function (workspace, ...rest) {
            each._making = workspace;
            try {
                original.call(this, workspace, ...rest);
            } finally {
                each._making = undefined;
            }
        });
    }

    // The extension that this one took after, turned on by the person, is in charge while it runs. It writes in the very pictures that are on
    // the screen: those of here are read again after it. A lock turns off both, and that says nothing
    _giveWay() {
        if (Main.sessionMode.isLocked || this._aside === originalIsOn())
            return;
        this._aside = !this._aside;
        this._pictures.clear();
        this._picking.stop();
        this._pickedIn = null;
        this._wrote = this._written;
        this._again(true);
    }

    _follow() {
        Main.extensionManager.connectObject('extension-state-changed', (_manager, {uuid}) => {
            if (uuid === ORIGINAL)
                this._giveWay();
        }, this);
        this._settings.connectObject('changed', (_settings, key) => {
            if (PICTURE.includes(key)) {
                this._pickedIn ??= here();
                this._picking.start();
            } else if (key === 'picture-options') {     // from only a colour to a picture there was none to be told of
                this._soon();
            }
        }, this);
        this._interface.connectObject('changed::color-scheme', () => this._again(false), this);
        this._mutter.connectObject('changed::workspaces-only-on-primary', () => this._again(true), this);
        // The next login begins on the first workspace, and GNOME with the picture that is written here: another one would be seen for a second
        global.connectObject('shutdown', () => {
            this._write(0);
            Gio.Settings.sync();
        }, this);
        const moved = () => this._again(true);
        global.workspace_manager.connectObject('workspace-switched', moved, 'workspaces-reordered', moved, 'notify::n-workspaces', moved, this);
    }

    // --- the list ---
    _use(text) {
        if (text === this._text)
            return;
        this._text = text;
        this._pictures.bad.clear();
        if (this._changes) {        // not while it starts
            this._take();
            this._again(false);
        }
    }

    _take() {
        this._pairs = wallpapersOf(this._text, uri => !this._pictures.bad.has(uri) && isThere(uri));
    }

    // The address of a workspace, by its place
    _addressOf(place, dark = this._interface.get_string('color-scheme') === 'prefer-dark') {
        return wallpaperOf(this._pairs, place, dark);
    }

    // --- who draws a wallpaper, and which one ---
    _know(manager) {
        if (this._starting)
            this._quiet.add(manager);
        for (const one of [...this._managers.keys()].filter(({backgroundActor}) => backgroundActor === null))
            this._forget(one);
        this._add(manager, this._making === undefined ? workspaceAround(manager._container) : this._making);
    }

    // The lock screen goes without a word to those that draw for it: what they drew in is what says it
    _add(manager, workspace) {
        if (this._managers.has(manager))
            return;
        this._managers.set(manager, workspace);
        manager._container.connectObject('destroy', () => this._managers.delete(manager), manager);
    }

    _forget(manager) {
        this._managers.delete(manager);
        manager._container.disconnectObject(manager);
    }

    // The place that a workspace has now: they move, and one goes. Without one, that of the workspace in use
    _placeOf(workspace) {
        const all = global.workspace_manager;
        for (let place = 0; workspace && place < all.get_n_workspaces(); place++) {
            if (all.get_workspace_by_index(place) === workspace)
                return place;
        }
        return here();
    }

    // GNOME draws only a colour, or somebody else is in charge
    get _none() {
        return this._aside || this._settings.get_enum('picture-options') === GDesktopEnums.BackgroundStyle.NONE;
    }

    // The picture for who draws one, or null for GNOME's own. A screen without workspaces keeps that of the first
    _wanted(manager, monitor) {
        try {
            const still = this._mutter.get_boolean('workspaces-only-on-primary') && monitor !== Main.layoutManager.primaryIndex;
            const uri = this._none ? '' : this._addressOf(still ? 0 : this._placeOf(this._managers.get(manager)));
            return uri ? this._pictures.get(uri, monitor) : null;
        } catch (e) {       // a desktop with GNOME's wallpaper, and not without any
            console.error(`Kinobu: the wallpaper of a workspace: ${e}`);
            return null;
        }
    }

    // Those who draw another one than theirs change it
    _refresh(quiet) {
        for (const manager of [...this._managers.keys()]) {
            if (!manager.backgroundActor) {
                this._forget(manager);
                continue;
            }
            const now = (manager._newBackgroundActor ?? manager.backgroundActor).content.background;
            const wanted = this._wanted(manager, manager._monitorIndex);
            if (wanted ? wanted === now : !this._pictures.made(now))
                continue;
            if (quiet)
                this._quiet.add(manager);
            else
                this._quiet.delete(manager);
            manager._updateBackgroundActor();
        }
    }

    _again(quiet) {
        this._refresh(quiet);
        this._soon();
    }

    // --- the pictures kept ready ---
    _soon() {
        this._reading.start();
        this._resting.start();
    }

    get _kept() {
        const places = byNearness(global.workspace_manager.get_n_workspaces(), here());
        return this._none ? [] : keptOf(places.map(place => this._addressOf(place)), this._pictures.sizes, this._room);
    }

    // One after another: each stops the desktop for a moment when it goes to the card
    _read() {
        const screen = Main.layoutManager.primaryIndex;
        if (Main.layoutManager._startingUp || sliding())
            this._reading.start();
        else if (!this._pictures.loading) {     // with one on its way, after it
            const next = this._kept.find(uri => !this._pictures.has(uri, screen));
            if (next)
                this._pictures.get(next, screen);
        }
    }

    _loaded(bad) {
        if (bad) {
            this._take();
            this._refresh(false);
        }
        this._reading.start(NEXT);
        this._resting.start();
    }

    // What is on the screen now, with what is still fading
    get _drawn() {
        const managers = [...this._managers.keys()].filter(manager => manager.backgroundActor);
        return new Set(managers.flatMap(manager => manager._container.get_children()).map(actor => actor.content?.background));
    }

    _rest() {
        this._write();
        if (Main.overview.visible || sliding() || this._reading.waiting || this._pictures.loading || this._pictures.sweep(this._kept, this._drawn))
            this._resting.start();
    }

    // --- GNOME's own setting ---
    get _written() {
        return PICTURE.map(key => this._settings.get_string(key));
    }

    _write(place = here()) {
        this._pick();       // one was chosen, and GNOME has not said it yet
        const pair = [false, true].map(dark => this._addressOf(place, dark));
        if (this._aside || !pair[0] || pair.every((uri, i) => uri === this._wrote[i]))
            return;
        this._wrote = pair;
        const both = new Gio.Settings({schema_id: SCHEMA});     // at once: whoever follows them hears of it one time
        both.delay();
        PICTURE.forEach((key, i) => both.set_string(key, pair[i]));
        both.apply();
    }

    // What somebody has just chosen in GNOME stays on the workspace where it was chosen
    _pick() {
        const place = this._pickedIn ?? here(), now = this._written;
        const pick = isPick(now, this._wrote, this._pairs[place]);
        this._picking.stop();
        this._pickedIn = null;
        this._wrote = now;
        if (!pick || this._aside)
            return;
        const file = this._watch.target, written = contentsOf(file);        // again: the engine may have written it now
        let list = null;
        try {
            list = JSON.parse(written);
        } catch {}
        if (!(list instanceof Object) || Array.isArray(list))
            list = {};
        if (written === null || list.off)       // without the file there is one for all of them: Kinobu may be on its way out
            return;
        // A path, which GNOME takes too, written as an address
        const addresses = now.map(uri => uri && Gio.File.new_for_commandline_arg(uri).get_uri());
        const text = `${JSON.stringify({...list, each: withPick(list.each, place, addresses)})}\n`;
        try {
            GLib.mkdir_with_parents(file.get_parent().get_path(), 0o700);
            file.replace_contents(new TextEncoder().encode(text), null, false, Gio.FileCreateFlags.REPLACE_DESTINATION, null);
        } catch (e) {               // it is seen until the next login
            console.error(`Kinobu: the wallpaper chosen could not be kept: ${e.message}`);
        }
        this._use(text);
    }

    destroy() {
        this._picking.hurry();
        Main.extensionManager.disconnectObject(this);
        this._settings.disconnectObject(this);
        this._interface.disconnectObject(this);
        this._mutter.disconnectObject(this);
        global.workspace_manager.disconnectObject(this);
        global.disconnectObject(this);
        this._watch.destroy();
        this._reading.stop();
        if (this._resting.waiting)
            this._write();
        this._resting.stop();
        this._changes.clear();
        this._pictures.told = null;
        if (Main.sessionMode.isLocked) {
            throughLock = {pictures: this._pictures, managers: this._managers, text: this._text};
            return;
        }
        for (const manager of [...this._managers.keys()]) {
            this._forget(manager);
            if (manager.backgroundActor && this._pictures.made((manager._newBackgroundActor ?? manager.backgroundActor).content.background))
                manager._updateBackgroundActor();
        }
        this._pictures.destroy();
    }
}
