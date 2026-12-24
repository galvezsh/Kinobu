// The decisions of the rest of the extension, apart from GNOME so that the tests run them (tests/unit/test_extension.py).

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

// A drive that should have opened by itself and did not, of the only kind Kinobu repairs: Windows' (NTFS), on USB or
// removable. `automount` is GNOME's own setting and what the drive says about opening by itself.
export function cannotOpen({type, usb, mounted, automount}) {
    return type === 'ntfs' && usb && !mounted && automount;
}

// A USB device plugged into a port that holds it back, told from its own data in sysfs. Not a hub (class 09: its
// slow half always says that it can go faster), nor a USB-C adapter's description of itself (11, Billboard), nor
// what is fixed inside the computer.
export function slowUsb({speed, bos, class: kind, removable}) {
    return !['09', '11'].includes(kind) && removable !== 'fixed' && fasterPort(speed, bos);
}

// What to call a USB device: its maker and its product, without saying the maker twice
export function usbName(maker, product) {
    return product.toLowerCase().startsWith(maker.toLowerCase()) ? product : `${maker} ${product}`.trim();
}

// Blur my Shell is on, but its change to the workspace switch is neither the one in use nor the one
// Desktop Cube calls: nothing covers the windows behind the cube. False when Blur my Shell is off or
// no longer keeps its change where it did.
export function coverLost(blurOn, blurSwitch, inUse, calledByCube) {
    return Boolean(blurOn && blurSwitch) && inUse !== blurSwitch && calledByCube !== blurSwitch;
}

// --- Willow's capsule ---
const MARGIN = 12, ICONS = 40;      // px over what is under it, and what Ubuntu's dock has around its icons
const NEAR = 40;                    // px: left so near its usual place, it is there

// Whether Ubuntu's dock is out, or coming: one that goes away is not.
// Just made, it is all out and does not know yet that it is
export function dockSeen(dock) {
    const COMING = 1, GOING = 3, state = dock?.getDockState();
    return Boolean(dock) && (state === COMING || state !== GOING && dock.child.slideX > 0);
}

// The room at the bottom that Ubuntu's dock takes while it is seen: one that stays is already out of the work area
export function dockRoom({position, fixed, icons, shown}) {
    return shown && position === 'BOTTOM' && !fixed ? icons + ICONS : 0;
}

// Left almost in its usual place: nobody wants it 10 px away from it
export function isHome(place, [x, y]) {
    return Math.abs(place.x - x) <= NEAR && Math.abs(place.y - y) <= NEAR;
}

// All of it inside the area; larger than it, its beginning
function inside(area, {x, y, width, height}) {
    const within = (at, from, room) => Math.max(from, Math.min(at, from + room));
    return [within(x, area.x, area.width - width), within(y, area.y, area.height - height)];
}

// Where the person left it, said so that it is as good for another screen: how far its middle is from that of the work area,
// and its bottom from the bottom
export function movedFrom(area, place) {
    const [x, y] = inside(area, place);
    return {across: x + place.width / 2 - area.x - area.width / 2, up: area.y + area.height - y - place.height};
}

// Its place there. Null if this screen does not reach so far
export function movedPlace(area, {width, height}, {across, up}) {
    if (Math.abs(across) > area.width / 2 || up >= area.height)
        return null;
    return inside(area, {x: Math.round(area.x + area.width / 2 + across - width / 2), y: area.y + area.height - up - height, width, height});
}

// The pointer is on it, or between it and what is under it
export function isOver([x, y], place) {
    return x >= place.x && x < place.x + place.width && y >= place.y && y < place.y + place.height + MARGIN;
}

// Where it goes: at the bottom of the work area, in the middle, over the dock that is out. Never above the top
export function capsulePlace(area, monitor, size, dock) {
    const bottom = Math.min(area.y + area.height, monitor.y + monitor.height - dock) - MARGIN;
    return [area.x + Math.floor((area.width - size.width) / 2), Math.max(area.y, bottom - size.height)];
}

// One half of a screen's work area, the two of them without a gap nor a pixel over
export function halfOf({x, y, width, height}, side) {
    const half = Math.floor(width / 2);
    return side === 'left' ? [x, y, half, height] : [x + half, y, width - half, height];
}

// Whether what is before the cursor is still what was written there, as far as it is seen: an app may give only its last line.
// Spaces aside, for some apps change them. `before` is null when the app does not say it: then nobody knows, and it is taken as so.
// `told`: what it said when that was pasted. GTK says nothing new after a paste until something else is done there
export function stillThere(written, told, before) {
    if (before === null || before === told)
        return true;
    const [wrote, seen] = [written, before].map(text => text.replace(/\s+/g, ' ').trimStart());
    return seen !== '' && (seen.endsWith(wrote) || wrote.endsWith(seen));
}

// Which of the kinds that the clipboard offers is kept, to be given back: only one can be. An office's cells come with a picture of
// them, and then the text goes first; a browser's picture comes with its address
export function clipboardKind(kinds) {
    const texts = ['text/plain;charset=utf-8', 'UTF8_STRING', 'text/plain'], files = ['x-special/gnome-copied-files', 'text/uri-list'];
    const office = kinds.some(kind => ['text/rtf', 'text/richtext'].includes(kind) || kind.startsWith('application/x-openoffice'));
    return (office ? [...files, ...texts, 'image/png'] : ['image/png', ...files, ...texts]).find(kind => kinds.includes(kind)) ?? kinds[0] ?? null;
}

// Password managers mark what they copy
export function isSecret(kinds) {
    return kinds.includes('x-kde-passwordManagerHint');
}

// The beginning of a text, as much of it as goes in one message of D-Bus, with no letter cut in two
const MOST = 1000000;
export function upTo(text, most = MOST) {
    return text.length > most ? text.slice(0, most).replace(/[\ud800-\udbff]$/, '') : text;
}

// Whether a keyboard has our letters, by the name that GNOME gives it: "es", "ru", "rs+latin"
const NOT_LATIN = ('af am ara bd bg brai bt by eg et ge gn gr il in iq ir kg kh kz la lk ma mk mm mn mv my np pk rs ru sy th tj tm tz ua uz').split(' ');
export function hasLatin(layout) {
    const [country, variant = ''] = layout.split('+');
    return NOT_LATIN.includes(country) ? /latin|^(alt|crh.*|eng?|french|ku|ku_alt|ku_f|rif|ruchey_en|us)$/.test(variant)
        : !/^(ar|ber|cyrillic.*|geo|mon_.*|rus?|tib.*|ug)$/.test(variant);
}

// --- the hand that closes and opens on the touchpad ---
// `closed`: how much it has closed, in halves: 1 is half as open, -1 twice as much. The figures are to be tried with a real hand
const GOALS = {overview: 1, apps: 2};       // their places in the overview's own line, where 0 is the desktop
const SOON = 0.12, ENOUGH = Math.log2(4 / 3), PACE = 2.4, HALF = 0.5;

// What such a hand does, by what is chosen for each gesture: `way` is 1 if closing it takes there and -1 if opening it does, and `goal` the
// place of what follows the hand. Inside the overview there is only that, whichever way the hand goes. Undefined when it is nothing
export function pinchOf(slots, closed, inside) {
    return [['4-pinch', 1], ['4-spread', -1]].map(([slot, way]) => ({action: slots[slot], way, goal: GOALS[slots[slot]] ?? 0}))
        .find(one => inside ? one.goal : one.action && one.way * closed > 0);
}

// Whether it has moved enough: soon for what follows it, that can be taken back, and later for what is done and is done
export function pinchStarts(closed, follows) {
    return Math.abs(closed) >= (follows ? SOON : ENOUGH);
}

// Where the overview is with the hand like that. `from` is where it was, and `back` where it was going to or stood
export function pinchPlace({from, back}, {way, goal}, closed) {
    const moved = Math.max(Math.abs(closed) - SOON, 0) * Math.sign(closed) * way * PACE;
    return Math.max(0, Math.min(from + moved, Math.max(from, back, goal)));
}

// Where it goes when the hand is let go: on, if it had moved more than half a place or there was no more, and if not back
export function pinchEnd({from, back, place}, {goal}) {
    const top = Math.max(goal, back);
    if (place <= 0 || place - from < -HALF)
        return 0;
    return place >= top || place - from > HALF ? top : back;
}

// --- the text of the screen ---
const LEAST = 8, WORDS = 80;        // px on a side; letters of a text that a notice shows

// What is between two points, [x, y, width, height], in whole numbers and inside the stage
export function areaOf(from, to, stage) {
    const near = [0, 1].map(i => Math.max(Math.floor(Math.min(from[i], to[i])), 0));
    const far = [0, 1].map(i => Math.min(Math.ceil(Math.max(from[i], to[i])), stage[i]));
    return [...near, far[0] - near[0], far[1] - near[1]];
}

// A click, or a hand that slipped: not an area
export function tooSmall([, , width, height]) {
    return width < LEAST || height < LEAST;
}

// A text in one line, as much of it as a notice shows
export function firstWords(text) {
    const letters = [...text.replace(/\s+/g, ' ').trim()];
    return letters.length > WORDS ? `${letters.slice(0, WORDS).join('').trimEnd()}…` : letters.join('');
}

// --- the wallpaper of each workspace ---
const PLACES = 12;                  // workspaces with one of their own: the engine's EXTENSION_SLOTS

// The list of the file as it can be used: for each workspace its two addresses, by day and by night. What is not a file of this
// computer that is there counts as none, and the good one of two is both. Empty with a file that says nothing, or that says `off`
export function wallpapersOf(text, isThere) {
    let list = null;
    try {
        list = JSON.parse(text);
    } catch {}
    if (!Array.isArray(list?.each) || list.off)
        return [];
    const good = uri => typeof uri === 'string' && uri.startsWith('file:///') && isThere(uri) ? uri : '';
    return list.each.slice(0, PLACES).map(one => {
        const [day, night] = [one].flat().map(good);
        return [day || night || '', night || day || ''];
    });
}

// The address for a workspace; without one of its own, that of the first that has it. '' when none has
export function wallpaperOf(pairs, place, dark) {
    const pair = pairs[place]?.[0] ? pairs[place] : pairs.find(([day]) => day);
    return pair?.[dark ? 1 : 0] ?? '';
}

// Whether GNOME's two addresses are what the person has just chosen: neither what was last written there by us nor what that workspace has
export function isPick(now, wrote, pair) {
    return ![wrote, pair].some(known => known?.[0] === now[0] && known?.[1] === now[1]);
}

// What the file has for each workspace, with that one changed. The rest stays as it is written, also what cannot be used today
export function withPick(each, place, [day, night]) {
    const list = Array.isArray(each) ? [...each] : [];
    if (place >= PLACES)
        return list;
    while (list.length < place)
        list.push('');
    list[place] = day === night ? day : [day, night];
    return list;
}

// The workspaces, the nearest to this one first
export function byNearness(count, here) {
    return [...Array(count).keys()].sort((a, b) => Math.abs(a - here) - Math.abs(b - here));
}

// Which pictures are kept ready, of those of the workspaces in that order: while they fit in `room`, and the first always. One whose
// size is not known yet is the last of them: nobody can say what fits after it until it is read
export function keptOf(addresses, sizes, room) {
    const kept = [];
    let taken = 0;
    for (const uri of new Set(addresses.filter(one => one))) {
        taken += sizes[uri] ?? 0;
        if (kept.length && (taken > room || !(uri in sizes) && taken === room))
            break;
        kept.push(uri);
        if (!(uri in sizes))
            break;
    }
    return kept;
}
