// Notices other systems give and GNOME does not, the ones left on in Grove: a charger that is not enough,
// a disk that is failing, a fast USB device in a slow port, a drive unplugged without ejecting it, a Windows
// drive that does not open. Everything comes from what GNOME, UPower, UDisks and udev already announce: nothing here polls, except the minutes after plugging a charger in.
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as MessageTray from 'resource:///org/gnome/shell/ui/messageTray.js';

import {cannotOpen, diskFailing, drains, slowUsb, usbName} from './rules.js';
import {launcher, texts} from './texts.js';
import {Watch} from './watch.js';

// Ubuntu's package gir1.2-gudev-1.0: without it only the notice of the USB devices is missing
let GUdev = null;
try {
    GUdev = (await import('gi://GUdev')).default;
} catch (e) {
    console.warn(`Kinobu: GUdev: ${e.message}`);
}

const SETTLE = 60;          // seconds a charger and the computer take to agree on the power
const EVERY = 20, TIMES = 7;
const USB_SETTLE = 5;       // seconds: a USB 3 device may show up at USB 2 speed first
const USB_GONE = 10;        // seconds without it to call it unplugged: waking the computer up takes them all away and back
const OPENS = 10;           // seconds GNOME has to open a drive by itself
const EJECTS = 120e6;       // µs in which GNOME lets go of a drive, once it is asked to
const UPOWER = 'org.freedesktop.UPower';
const UDISKS = 'org.freedesktop.UDisks2';

// What was already told. GNOME turns the extension off with the screen locked and on again after it, and makes
// Notices anew: these live until the session ends
const toldDisks = new Set();
const toldUsb = new Map();      // the folder of the USB device (its port) → which device it was
let measured = null;            // whether the charger that is plugged in was: one that was there before the session is taken as so

// The bytes of a file of sysfs, none when it is not there
function sysfs(path) {
    try {
        return GLib.file_get_contents(path)[1];
    } catch {
        return new Uint8Array();
    }
}

const sysfsText = path => new TextDecoder().decode(sysfs(path)).trim();

export class Notices {
    constructor(extension) {
        this._texts = texts(extension, 'echo');
        this._launcher = launcher(extension);
        this._off = new Set();
        this._watch = new Watch([GLib.get_user_config_dir(), 'kinobu', 'echo.json'], file => this._read(file));
        this._cancel = new Gio.Cancellable();
        this._timers = new Set();
        this._watchCharger();
        this._watchDisks();
        this._watchUsb();
        this._watchDrives();
    }

    destroy() {
        this._watch.destroy();
        this._stopReading();
        this._upower?.disconnect(this._upowerId);
        this._cancel.cancel();
        this._timers.forEach(id => GLib.source_remove(id));
        this._usb?.disconnect(this._usbId);
        Gio.DBus.system.signal_unsubscribe(this._disksId);
        this._volumes.disconnectObject(this);
        this._unread.forEach((_notice, disk) => toldDisks.delete(disk));    // nobody read it: told again after the lock
        this._source?.destroy();
    }

    // Calls back once, unless the notices are gone by then
    _later(seconds, act) {
        const id = GLib.timeout_add_seconds(GLib.PRIORITY_LOW, seconds, () => {
            this._timers.delete(id);
            act();
            return GLib.SOURCE_REMOVE;
        });
        this._timers.add(id);
    }

    _read(file) {
        this._off = new Set();
        try {
            const [, bytes] = file.load_contents(null);
            this._off = new Set(JSON.parse(new TextDecoder().decode(bytes)).off);
        } catch (e) {
            if (!e.matches?.(Gio.IOErrorEnum, Gio.IOErrorEnum.NOT_FOUND))
                console.error(`Kinobu: echo.json: ${e.message}`);
        }
    }

    // options.critical: it stays on screen until it is read. options.clicked: what a click on it does
    _tell(which, title, icon, values = {}, {critical = false, clicked = null} = {}) {
        const fill = text => text?.replace(/\{(\w+)\}/g, (_all, key) => values[key]);
        if (this._off.has(which) || !this._texts[title])
            return null;
        if (!this._source) {
            this._source = new MessageTray.Source({title: 'Kinobu', iconName: 'os.kinobu.Grove'});
            this._source.connect('destroy', () => (this._source = null));
            Main.messageTray.add(this._source);
        }
        const notice = new MessageTray.Notification({
            source: this._source, title: fill(this._texts[title]), body: fill(this._texts[`${title}_body`]), iconName: icon,
            urgency: critical ? MessageTray.Urgency.CRITICAL : MessageTray.Urgency.NORMAL,
            // Ubuntu's own alert. GNOME shows a critical notice, and plays it, even with Do Not Disturb: not the sound
            sound: this._source.policy.showBanners ? new MessageTray.Sound(null, 'dialog-warning') : null,
        });
        if (clicked)
            notice.connect('activated', clicked);
        this._source.addNotification(notice);
        return notice;
    }

    // --- the charger ---
    _watchCharger() {
        const proxy = (path, name, done) => Gio.DBusProxy.new_for_bus(Gio.BusType.SYSTEM, Gio.DBusProxyFlags.NONE, null,
            UPOWER, path, name, this._cancel, (_source, result) => {
                try {
                    done(Gio.DBusProxy.new_for_bus_finish(result));
                } catch (e) {
                    if (!e.matches?.(Gio.IOErrorEnum, Gio.IOErrorEnum.CANCELLED))
                        console.error(`Kinobu: UPower: ${e.message}`);
                }
            });
        proxy('/org/freedesktop/UPower/devices/DisplayDevice', `${UPOWER}.Device`, battery => (this._battery = battery));
        proxy('/org/freedesktop/UPower', UPOWER, upower => {
            this._upower = upower;
            this._plugged = !upower.get_cached_property('OnBattery')?.deepUnpack();
            measured = this._plugged && (measured ?? true);
            if (this._plugged && !measured)         // plugged in with the screen locked, or locked while it was measured
                this._measure();
            this._upowerId = upower.connect('g-properties-changed', () => this._powerChanged());
        });
    }

    _powerChanged() {
        const plugged = !this._upower.get_cached_property('OnBattery')?.deepUnpack();
        if (plugged === this._plugged)
            return;
        this._plugged = plugged;
        measured = false;
        this._stopReading();
        if (plugged)
            this._measure();
    }

    _measure() {
        if (this._off.has('charger'))
            return;
        this._readings = [];
        this._timer = GLib.timeout_add_seconds(GLib.PRIORITY_LOW, SETTLE, () => {
            this._timer = GLib.timeout_add_seconds(GLib.PRIORITY_LOW, EVERY, () => this._reading());
            return GLib.SOURCE_REMOVE;
        });
    }

    _stopReading() {
        if (this._timer)
            GLib.source_remove(this._timer);
        this._timer = 0;
    }

    _reading() {
        const value = name => this._battery?.get_cached_property(name)?.deepUnpack();
        if (!value('IsPresent')) {          // a desktop computer
            this._timer = 0;
            return GLib.SOURCE_REMOVE;
        }
        this._readings.push({state: value('State'), watts: value('EnergyRate')});
        if (this._readings.length < TIMES)
            return GLib.SOURCE_CONTINUE;
        this._timer = 0;
        measured = true;
        if (drains(this._readings))
            this._tell('charger', 'charger_drains', 'battery-caution-charging-symbolic');
        return GLib.SOURCE_REMOVE;
    }

    // --- the computer's disks ---
    // UDisks asks NVMe disks for their health every 10 minutes. GNOME only tells of the SATA ones
    _watchDisks() {
        this._unread = new Map();           // a failing disk → its notice, until it is clicked or closed
        this._disksId = Gio.DBus.system.signal_subscribe(UDISKS, 'org.freedesktop.DBus.Properties', 'PropertiesChanged',
            null, `${UDISKS}.NVMe.Controller`, Gio.DBusSignalFlags.NONE, (_bus, _sender, _path, _interface, _signal, values) => {
                const [, changed, unset] = values.deepUnpack();
                if ('SmartCriticalWarning' in changed || unset.includes('SmartCriticalWarning'))
                    this._lookAtDisks();
            });
        this._lookAtDisks();
    }

    // Everything UDisks knows: the path of each object → its interfaces → their values
    _udisks(done) {
        Gio.DBus.system.call(UDISKS, '/org/freedesktop/UDisks2', 'org.freedesktop.DBus.ObjectManager', 'GetManagedObjects',
            null, null, Gio.DBusCallFlags.NONE, -1, this._cancel, (bus, result) => {
                try {
                    done(bus.call_finish(result).deepUnpack()[0]);
                } catch (e) {
                    if (!e.matches?.(Gio.IOErrorEnum, Gio.IOErrorEnum.CANCELLED))
                        console.error(`Kinobu: UDisks: ${e.message}`);
                }
            });
    }

    _lookAtDisks() {
        this._udisks(objects => Object.entries(objects).forEach(([disk, interfaces]) => this._health(disk, interfaces)));
    }

    _health(disk, interfaces) {
        const warnings = interfaces[`${UDISKS}.NVMe.Controller`]?.SmartCriticalWarning?.deepUnpack() ?? [];
        if (!diskFailing(warnings)) {
            toldDisks.delete(disk);
            return;
        }
        if (toldDisks.has(disk))
            return;
        const name = interfaces[`${UDISKS}.Drive`]?.Model?.deepUnpack() || 'NVMe';
        const notice = this._tell('disk', 'disk', 'drive-harddisk-symbolic', {name}, {critical: true});
        if (!notice)
            return;
        toldDisks.add(disk);
        this._unread.set(disk, notice);
        notice.connect('destroy', () => this._unread.delete(disk));
    }

    // --- USB devices ---
    _watchUsb() {
        this._forgetUsb();
        if (!GUdev)
            return;
        this._usb = new GUdev.Client({subsystems: ['usb']});
        this._usbId = this._usb.connect('uevent', (_client, action, device) => {
            if (device.get_devtype() !== 'usb_device')
                return;
            if (action === 'add')
                this._later(USB_SETTLE, () => this._slowPort(device.get_sysfs_path()));
            else if (action === 'remove')
                this._later(USB_GONE, () => this._forgetUsb());
        });
    }

    _forgetUsb() {
        for (const folder of toldUsb.keys()) {
            if (!GLib.file_test(folder, GLib.FileTest.EXISTS))
                toldUsb.delete(folder);
        }
    }

    _slowPort(folder) {
        const read = name => sysfsText(`${folder}/${name}`);
        const device = ['idVendor', 'idProduct', 'serial'].map(read).join(':');
        if (toldUsb.get(folder) === device || !slowUsb({speed: parseFloat(read('speed')), class: read('bDeviceClass'),
            removable: read('removable'), bos: sysfs(`${folder}/bos_descriptors`)}))
            return;
        const name = usbName(read('manufacturer'), read('product')) || 'USB';
        if (this._tell('usb', 'usb_slow', 'media-removable-symbolic', {name}))
            toldUsb.set(folder, device);
    }

    // --- USB drives ---
    _watchDrives() {
        this._ejecting = new Map();         // a folder → when GNOME was asked to let it go (it may say that it is in use)
        this._devices = new Map();          // a mounted folder → the device it was on
        this._opened = new Set();           // the devices that opened since they were plugged in
        this._closed = new Map();           // a drive that does not open → its notice
        this._volumes = Gio.VolumeMonitor.get();
        const known = mount => {
            const volume = mount.get_volume();
            const device = volume?.get_identifier('unix-device');
            if (device && (mount.get_drive()?.is_removable() || volume.can_eject() || mount.can_eject()))
                this._devices.set(mount.get_root().get_uri(), device);
        };
        this._volumes.get_mounts().forEach(known);
        this._volumes.connectObject(
            'mount-added', (_monitor, mount) => {
                known(mount);
                this._opened.add(mount.get_volume()?.get_identifier('unix-device'));
            },
            'volume-added', (_monitor, volume) => {
                const device = volume.get_identifier('unix-device');
                this._opened.delete(device);
                this._later(OPENS, () => this._didItOpen(volume, device?.split('/').pop() ?? ''));
            },
            'volume-removed', (_monitor, volume) => this._closed.get(volume)?.destroy(),
            'mount-pre-unmount', (_monitor, mount) => this._ejecting.set(mount.get_root().get_uri(), GLib.get_monotonic_time()),
            'mount-removed', (_monitor, mount) => this._gone(mount), this);
    }

    // Unplugged while in use: its device went away before its folder did
    _gone(mount) {
        const folder = mount.get_root().get_uri();
        const device = this._devices.get(folder);
        this._devices.delete(folder);
        const ejected = GLib.get_monotonic_time() - (this._ejecting.get(folder) ?? -Infinity) < EJECTS;
        this._ejecting.delete(folder);
        if (!ejected && device && !GLib.file_test(device, GLib.FileTest.EXISTS))
            this._tell('unplugged', 'unplugged', 'drive-removable-media-symbolic', {name: mount.get_name()});
    }

    // A drive pulled out of Windows without ejecting it: the kernel refuses it and GNOME only writes it in the log
    _didItOpen(volume, device) {
        if (!/^[a-z0-9]+$/.test(device) || this._opened.has(`/dev/${device}`))
            return;
        const path = `/org/freedesktop/UDisks2/block_devices/${device}`;
        this._udisks(objects => {
            if (!this._isThere(volume))
                return;
            const block = objects[path]?.[`${UDISKS}.Block`];
            const drive = objects[block?.Drive.deepUnpack()]?.[`${UDISKS}.Drive`];
            const settings = new Gio.Settings({schema_id: 'org.gnome.desktop.media-handling'});
            if (block && drive && cannotOpen({
                type: block.IdType.deepUnpack(),
                usb: drive.Removable.deepUnpack() || drive.ConnectionBus.deepUnpack() === 'usb',
                mounted: Boolean(volume.get_mount() || objects[path][`${UDISKS}.Filesystem`]?.MountPoints.deepUnpack().length),
                automount: settings.get_boolean('automount') && volume.should_automount(),
            }))
                this._open(volume, device, path);
        });
    }

    // An unplugged volume must not even be looked at
    _isThere(volume) {
        return this._volumes.get_volumes().includes(volume);
    }

    // Asked once more, for the real answer: only a drive that UDisks fails to open is told
    _open(volume, device, path) {
        const quietly = new GLib.Variant('(a{sv})', [{'auth.no_user_interaction': new GLib.Variant('b', true)}]);
        Gio.DBus.system.call(UDISKS, path, `${UDISKS}.Filesystem`, 'Mount', quietly, null, Gio.DBusCallFlags.NONE, -1,
            this._cancel, (bus, result) => {
                try {
                    bus.call_finish(result);
                } catch (e) {
                    const failed = Gio.DBusError.get_remote_error(e) === `${UDISKS}.Error.Failed`;
                    if (!failed || !this._isThere(volume))
                        return;
                    const notice = this._tell('windows', 'windows', 'drive-removable-media-symbolic', {name: volume.get_name()},
                        {clicked: () => this._repair(device)});
                    if (!notice)
                        return;
                    this._closed.set(volume, notice);
                    notice.connect('destroy', () => this._closed.delete(volume));
                }
            });
    }

    // The window that repairs it (apps/repair.py), in front: the click gives it the focus
    _repair(device) {
        Gio.AppInfo.create_from_commandline(`${GLib.shell_quote(this._launcher)} repair ${device}`, 'Kinobu',
            Gio.AppInfoCreateFlags.SUPPORTS_STARTUP_NOTIFICATION).launch([], global.create_app_launch_context(0, -1));
    }
}
