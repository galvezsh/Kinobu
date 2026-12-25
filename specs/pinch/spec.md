# The Mac's pinch: the thumb and three fingers
Status: **done** (2026-12-25: tried in the test VM and by the author with their hand; agreed on 2026-12-24), for 0.7.1, the last of its three parts, after [../cleanup-070/](../cleanup-070/spec.md) and [../wallpapers/](../wallpapers/spec.md). Small: the plan and the tasks are here.

## Goal
Closing the thumb and three fingers on the touchpad shows all the apps, and opening them shows the desktop, as on a Mac. Both are chosen in Ripple, as the swipes.

## What was found (2026-12-24, the test VM; facts.md, "A pinch on the touchpad, and what each extension costs")
It reaches GNOME as `TOUCHPAD_PINCH` of four fingers, nothing uses it, and it was never taken for a swipe of four. A prototype moved the app grid with the fingers, there and back. With the thumb still it is a swipe of three; three fingers are not sure and five give nothing: so only four.

## User stories
- As someone who comes from a Mac, I close my hand and see my apps, and open it and see the desktop.
- As someone who changes their mind half way, I open the hand again and nothing has happened.
- As someone who does not want it, I leave it at "Nothing" in Ripple.

## Acceptance criteria
- AC1: Ripple has a group more, "Thumb and three fingers", with two rows: "Closing them" and "Opening them". Each offers "Nothing" (GNOME's own) and the actions of "Up" and "Down" now. It works as soon as it is chosen.
- AC2: With "All the apps" or "Activities overview" chosen, the overview **follows the hand** and, when it is let go, ends in the nearer side. ~~Cancelled, it goes back to where it was.~~ A hand that leaves finger by finger is let go too (see "What the trials changed").
- AC3: Inside the overview, the same gesture goes on to its end and the contrary one closes it, following the hand too. With any other action chosen, a pinch does nothing there.
- AC4: Any other action happens once in each pinch, when the hand has closed to three quarters or opened to one and a third; a brush does nothing.
- AC5: "Show the desktop" twice brings the windows back, as with the swipe.
- AC6: On the lock screen, in a dialog and with a menu open it does nothing. With GNOME's animations off, it acts at once instead of following.
- AC7: The swipes of three and four fingers and the pinch of two (the zoom of the apps) do exactly what they did.
- AC8: A first install, and a new user, start with closing → all the apps and opening → the desktop. An update changes nobody's gestures.
- AC9: Willow can change them ("when I close my hand, open the terminal") and undo it.
- AC10: `kinobu rollback` to 0.7.0 works, and those two choices are there on coming back.

## Out of scope
- Pinches of two, three or five fingers. Windows coming back by closing the hand after "Show the desktop": opening it again does it.

## How
- **`ripple.json`**: two slots more, `4-pinch` (closing) and `4-spread` (opening). 0.7.0 leaves out the slots that it does not know and keeps them in the file (`written()`).
- **`apps/ripple_settings.py`**: `SLOTS`, slot → what it offers, is the one list for Ripple, Willow and the tests, in place of `FINGERS` × `WAYS`. The two new ones offer what `down` does.
- **`gestures.js`**: `_event` gives `TOUCHPAD_PINCH` of four fingers to `Pinch` (new, `pinch.js`), only with one of the two slots chosen. As with the swipes, the beginning and the end always reach GNOME; what is in between, only if it is not ours.
- **`pinch.js`**, with *c* = −log₂ of `get_gesture_pinch_scale()` (closing is more than 0; for `4-spread` the sign is turned):
  - `apps` and `overview` follow the hand from *c* 0.12 on: `Main.overview._gestureBegin(tracker)`, `_gestureUpdate(tracker, place)` and `_gestureEnd(tracker, 250, goal)`, where `tracker` is an object with `confirmSwipe`, which gives the place where it is and the one to go back to; place = from + (*c* − 0.12) × 2.4, between 0 and the goal (2 the app grid, 1 the overview). Let go: the goal if it moved more than half a place, and if not, back. If one of the three is not a function, the action is done as any other.
  - The rest: `ACTIONS` of `actions.js`, once, at a scale of 0.75 or 1.33.
  - Where it is allowed: `Main.actionMode` `NORMAL`, or `OVERVIEW` for AC3. If both slots have `apps` or `overview`, inside the overview `4-pinch` is the one that counts.
  - The sums (the place, the goal, whether it acts) are functions of `rules.js`. The figures are for a pretend hand: the author's own sets the last ones (P4).
- **Texts** (six languages): the group, the two rows, "Nothing", and two that change: `intro` ("…when you swipe, close or open your fingers…") and `overview_note` ("…except closing and opening the hand").
- **Willow**: `gesture` takes the slots of `SLOTS`; its line in the tool `setting` names `4-pinch` and `4-spread`. A tool's text changes: the evals are run again.

## What the trials changed (2026-12-25, the test VM)
- **Cancelled is let go.** libinput cancels a pinch when its fingers leave more than a tenth of a second one after another, which hands do: going back would take the apps away from who had just opened them. GNOME's own swipe does the same. Who changes their mind opens the hand again, as before. The author tried it with their hand that day and found nothing to change (P4).
- **No jump at the beginning**: the place counts from the 0.12 where it starts to follow. As it was written it would have begun at 0.29.
- `_gestureUpdate` takes no heed of 0, and an overview that has not begun to show throws when it is ended: the least place that it is given is 0.001.
- Whether one is inside the overview is looked at when the hand has moved enough, and not when it lands: a second pinch often begins while the first one's overview is still closing.
- **The first one after logging in** began at the windows and not at the desktop, and a hand that was sorry left the overview open: until it is seen once, the overview says that it is there (facts.md). It counts as 0 while it is not seen.
- If one of GNOME's steps fails, nothing is done in that pinch and nothing stays half way.
- With a menu, a dialog or the lock screen, GNOME keeps the touchpad for them and the extension does not even hear of it; it asks all the same.

## Tasks
- [x] P1: `SLOTS`, Ripple, the texts, `GESTURES` of `blocks/own.py` (AC1, AC8, AC10)
  - Check: `test_apps.py`, `test_blocks.py` (a first time has them, an update does not), `test_windows.py` with a picture of the window
- [x] P2: `pinch.js`, `gestures.js`, the rules and their tests (AC2 to AC7) `[high]`
  - Does too: `tests/vm/touchpad.py` learns to pinch (`p4:1.3:0.45`, from `drafts/pinch/pinchpad.py`)
  - Check: in the test VM, each criterion with the pretend touchpad, and the swipes of before: `bash tests/vm/pinch.sh`
- [x] P3: Willow (AC9): `settings_tools.py`, `test_willow_tools.py`, a case more in `tests/evals/willow.py`; `python3 tests/evals/willow.py automatic`
- [x] P4: The author's hand: whether it follows well, does not start by itself and does not get in the way of the swipes; the figures are set with it
  - 2026-12-25, on their laptop: "they work perfectly". The figures stay as they are
- [x] P5: The documents: README, `SKILL.md` and `desktop.md` of the skill, daily-use/spec.md (I1 says that the pinches were not taken), willow/plan.md, facts.md
