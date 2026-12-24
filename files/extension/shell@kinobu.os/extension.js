// Kinobu's part inside GNOME Shell. Each part reads a file the apps write and follows its changes;
// without the file it leaves GNOME as it is. GNOME itself turns the extension off on a version that
// metadata.json does not name.
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

import {BothModes} from './modes.js';
import {CubeCover} from './cube.js';
import {Door} from './door.js';
import {EachWallpaper} from './wallpapers.js';
import {Gestures} from './gestures.js';
import {Marker} from './marker.js';
import {Notices} from './notices.js';
import {PanelColours} from './colours.js';
import {QuickLock} from './restyle.js';

export default class Kinobu extends Extension {
    enable() {
        this._parts = [];
        for (const Part of [PanelColours, BothModes, Gestures, Notices, CubeCover, EachWallpaper, QuickLock, Door, Marker]) {
            try {
                this._parts.push(new Part(this));
            } catch (e) {   // one part failing must not take the others with it
                console.error(`Kinobu: ${Part.name}: ${e}`);
            }
        }
    }

    disable() {
        for (const part of this._parts) {
            try {
                part.destroy();
            } catch (e) {   // nor leave them on with the screen locked
                console.error(`Kinobu: ${part.constructor.name}: ${e}`);
            }
        }
        this._parts = null;
    }

    // The stylesheet with the theme's colours, while it is loaded
    get sheet() {
        return this._parts?.find(part => part instanceof PanelColours)?.sheet ?? null;
    }
}
