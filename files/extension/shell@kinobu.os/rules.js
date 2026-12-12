// The decisions of notices.js, apart from GNOME so that the tests run them (tests/unit/test_extension.py).

const DISCHARGING = 2;      // UPower's state of a battery

// The battery goes down although the charger is plugged in, in every reading in a row. One good reading is
// enough for false: a computer that was busy for a moment is not a bad charger. How fast a charger fills the
// battery says nothing sure about the charger, so a slow one is not told.
export function drains(readings) {
    return readings.length > 0 && readings.every(r => r.state === DISCHARGING && r.watts > 0);
}

// What an NVMe disk says of itself (UDisks' SmartCriticalWarning) means that it is failing: the spare space is running
// out, it is worn, it went read-only or its memory's backup failed. A hot disk ("temperature") is not a failing one.
export function diskFailing(warnings) {
    return warnings.some(w => ['spare', 'degraded', 'readonly', 'volatile_mem', 'pmr_readonly'].includes(w));
}

// The folder of the USB device a disk is in, from the disk's own up; null when it is not a USB one. The first one
// and no further: above it there may be a hub, which says that it can go faster when the disk cannot.
export function usbDevice(folder, exists) {
    for (; folder.startsWith('/sys/devices/'); folder = folder.slice(0, folder.lastIndexOf('/'))) {
        if (exists(`${folder}/idVendor`))
            return folder;
    }
    return null;
}

// True when a USB device says it can go faster than its port lets it: `speed` is sysfs' (Mbit/s) and
// `bos` its Binary Object Store, where a USB 3 device keeps a SuperSpeed capability (type 3 or 10)
export function fasterPort(speed, bos) {
    if (!(speed > 0) || speed > 480)
        return false;
    for (let at = bos[0]; at > 0 && at + 2 < bos.length; at += bos[at]) {
        if (bos[at + 1] === 0x10 && (bos[at + 2] === 0x03 || bos[at + 2] === 0x0a))
            return true;
        if (!bos[at])
            break;
    }
    return false;
}

// Blur my Shell is on, but its change to the workspace switch is neither the one in use nor the one
// Desktop Cube calls: nothing covers the windows behind the cube. False when Blur my Shell is off or
// no longer keeps its change where it did.
export function coverLost(blurOn, blurSwitch, inUse, calledByCube) {
    return Boolean(blurOn && blurSwitch) && inUse !== blurSwitch && calledByCube !== blurSwitch;
}
