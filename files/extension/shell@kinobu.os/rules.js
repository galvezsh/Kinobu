// The decisions of notices.js, apart from GNOME so that the tests run them (tests/unit/test_extension.py).

// UPower's states of a battery
const CHARGING = 1, DISCHARGING = 2;
const SLOW_HOURS = 5;       // an empty battery that would need longer than this to fill
const NEARLY_FULL = 80;     // every charger slows down at the end, and many computers stop there

// What the charger just plugged in does, from what the battery said in a row: "drains" (the battery
// goes down although it is plugged in), "slow", or null. One good reading is enough for null: a
// computer that was busy for a moment is not a bad charger.
export function charger(readings) {
    if (!readings.length)
        return null;
    if (readings.every(r => r.state === DISCHARGING && r.watts > 0))
        return {what: 'drains'};
    if (!readings.every(r => r.state === CHARGING && r.watts > 0 && r.percentage < NEARLY_FULL))
        return null;
    const hours = r => r.full / r.watts;
    if (!readings.every(r => r.full > 0 && hours(r) > SLOW_HOURS))
        return null;
    const last = readings[readings.length - 1];
    return {what: 'slow', hours: Math.max(1, Math.round((last.full - last.energy) / last.watts))};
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
