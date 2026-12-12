// Desktop Cube and Blur my Shell both change GNOME's switch between workspaces. Blur my Shell hides the
// windows behind the cube with the blurred wallpaper; it turns itself off to save power and on again
// afterwards, and the next time Desktop Cube starts (after the lock screen) it puts back the switch it
// had kept from before: the windows show behind the cube. Here Blur my Shell is told to change it again.
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {WorkspaceAnimationController} from 'resource:///org/gnome/shell/ui/workspaceAnimation.js';

import {coverLost} from './rules.js';

const CUBE = 'desktop-cube@schneegans.github.com';
const BLUR = 'blur-my-shell@aunetx';
const WAIT = 500;   // ms: the extensions start one after another

export class CubeCover {
    constructor() {
        this._timer = 0;
        Main.extensionManager.connectObject('extension-state-changed', () => this._later(), this);
        this._later();
    }

    _later() {
        if (this._timer)
            return;
        this._timer = GLib.timeout_add(GLib.PRIORITY_DEFAULT_IDLE, WAIT, () => {
            if (Main.overview.visible || Main.wm._workspaceAnimation?._switchData)   // in use: wait
                return GLib.SOURCE_CONTINUE;
            this._timer = 0;
            this._check();
            return GLib.SOURCE_REMOVE;
        });
    }

    _check() {
        const blur = Main.extensionManager.lookup(BLUR)?.stateObj?._overview_blur;
        const cube = Main.extensionManager.lookup(CUBE)?.stateObj;
        const now = WorkspaceAnimationController.prototype._prepareWorkspaceSwitch;
        if (!coverLost(blur?.enabled, blur?._patched_PrepareSwitch, now, cube?._origPrepSwitch))
            return;
        try {
            blur.disable();
            blur.enable();
        } catch (e) {
            console.error(`Kinobu: the blur behind the cube could not be put back: ${e}`);
        }
    }

    destroy() {
        Main.extensionManager.disconnectObject(this);
        if (this._timer)
            GLib.source_remove(this._timer);
        this._timer = 0;
    }
}
