# Face unlock — how
Part of [spec.md](spec.md). All of "The package" and "Who asks" was tried in the test VM on 2026-12-12 with a pretend camera (facts.md, "Face unlock"), except that there the pieces were put in place by hand.

## Pieces
| Piece | What |
|---|---|
| `src/kinobu/system/camera.py` (new) | `infrared() -> str`: the stable path of the infrared camera, `""` without one |
| `src/kinobu/face.py` (new) | The pinned downloads, and building the package |
| `src/kinobu/blocks/face.py` (new) | The block `face`, `Face unlock`; in `ORDER` after `drivers`, and in `UPDATE` after `voice` |
| `src/kinobu/tools/face.py` (new) | `kinobu-face`: what needs root, run with `pkexec` |
| `src/kinobu/apps/iris.py` (new) | The window |
| `files/face/` (new) | `face-gate`, `pam-config`, `control`, `postinst`, `prerm`, `postrm`, `os.kinobu.face.policy` |
| `files/i18n/*.json` | Its texts, under `iris`. Its launcher and its icon are Grove's since 0.8.0 ([../grove/](../grove/spec.md)) |
| `catalogue.py`, `menus.py` | `W("extra", "face", "Face unlock", "open the locked screen by looking at it")` under a new section `This computer`. `preselected` adds it when `infrared()` gives a camera; without one, `items` shows `needs an infrared camera, like Windows Hello's: none found`. `offered` is false for it with the package `howdy` |

## The camera (`infrared`)
For each `/sys/class/video4linux/video*`: open `/dev/<name>`, `VIDIOC_QUERYCAP` (its `device_caps` must have `V4L2_CAP_VIDEO_CAPTURE`, bit 0) and `VIDIOC_ENUM_FMT` until it fails. It is infrared when it has formats and **all** are greyscale: `GREY`, `Y8I `, `Y10 `, `Y10B`, `Y12 `, `Y16 `. The result is
its link in `/dev/v4l/by-path` (the first by name; `video2` may be another tomorrow). Standard library only (`fcntl`, `struct`). No frame is read: the camera's light does not go on. `FakeSystem` gives `""` unless the test says otherwise.
**What Howdy keeps is a port**, and tomorrow a common webcam, which a photo on a phone could deceive, may be in it: `configured()` gives the camera of `config.ini` only when what is there *now* is an infrared one. The block, `kinobu-face` and the gate ask it, not only whether the path exists.

## The package (`face.py`)
```python
HOWDY = Download("https://github.com/boltgolt/howdy/releases/download/v3.0.2/howdy_3.0.2_amd64.deb", "6c48fea3e231bb2a397169fe817a13295ac515e56e51a6df341cfdd4f1822d47")
DLIB = Download("https://files.pythonhosted.org/packages/ef/ce/e1c3a58dd0ac8f04b58e1eb6b2e6c568bef41dfbc70ec0aec52403a0d3e6/dlib-19.24.9.tar.gz", "211a233d1883f6340719b8f5c6a51fad7446702a1d2c7024e4a5053e599f7fb5")
MODELS = "https://raw.githubusercontent.com/davisking/dlib-models/fd81b6308a6a73d4ce08859eb2f4b628a21e27a2/"
    # dlib_face_recognition_resnet_model_v1.dat.bz2  abb1f61041e434465855ce81c2bd546e830d28bcbed8d27ffbe5bb408b11553a
    # shape_predictor_5_face_landmarks.dat.bz2       6e787bbebf5c9efdb793f6cd1f023230c4413306605f24f299f12869f95aa472
PACKAGE = "kinobu-face"
def version(system) -> str        # "3.0.2+kinobu<REVISION>~py3.14": REVISION goes up with any change in files/face or the pins
def build(ctx, folder) -> Path    # the .deb; everything in `folder`, as the user, without root
```
1. `packages_step`: `python3-opencv python3-numpy libinireader0 libevdev2 cmake g++ python3-dev python3-pip python3-setuptools python3-wheel` (no recommended ones).
2. The four downloads through `system.net` (30 MB), each with its SHA-256.
3. `dpkg-deb -R howdy.deb pkg`. Out: `DEBIAN/{preinst,postinst,prerm}`, `usr/share/pam-configs/howdy`, `etc/howdy/dlib-data/install.sh` (also from `DEBIAN/conffiles`).
4. `python3 -m pip install --no-deps --no-index --no-build-isolation --no-cache-dir --break-system-packages --target site ./dlib-19.24.9` (two and a half minutes with 4 cores). `site/dlib` and `site/_dlib_pybind11*.so` go to `pkg/lib/security/howdy/`: `compare.py` and `cli.py` find them there, and Ubuntu's Python stays clean.
5. The two models, uncompressed, in `pkg/etc/howdy/dlib-data/`. `pkg/usr/lib/kinobu-face/gate` and `camera.py` (a copy of `system/camera.py`), `pkg/usr/share/pam-configs/kinobu-face`, the policy, with the texts of `files/i18n`, in `pkg/usr/share/polkit-1/actions/`.
   At the top of Howdy's `compare.py`, `LIMITS`: a camera that opens and gives no picture (some after a suspend) holds a password that was typed 4 s and not 20 (OpenCV waits two times), and anything that hangs, 12. `pkg/etc/howdy/models/`, mode 711.
6. `config.ini`: `timeout = 3`, `suppress_unknown = true`, `dark_threshold = 80` (step `face.darkness` for one installed before: APT keeps its file); the rest as it comes (`workaround = off`: with `native` the password box may hang).
7. `DEBIAN/control`: `Package: kinobu-face`, the version, `Provides`, `Conflicts` and `Replaces: howdy`, `Depends: libc6, libevdev2, libgcc-s1, libinireader0, libpam0g, libpam-modules, libpam-runtime, libstdc++6, python3 (>= 3.14), python3 (<< 3.15), python3-numpy, python3-opencv` (the limits from the Python that built it). `md5sums` again.
8. `postinst`: `pam-auth-update --package`, with `--enable kinobu-face` only when it is not in `/var/lib/pam/seen`: who turned it off keeps it off with a new version.  `prerm`, on `remove`: `pam-auth-update --package --remove kinobu-face`. `postrm`, on `purge`: `rm -rf /etc/howdy`.
9. `chmod -R go-w`, `dpkg-deb --root-owner-group -b`, and `apt-get install -y -o Dpkg::Options::=--force-confold ./kinobu-face.deb`.

The block's steps: `face.packages`; `face.package` (`check`: the installed version is `version()`; in `UPDATE`, nothing when it is not installed); `face.camera` (`device_path` of `/etc/howdy/config.ini` is `none` or its file is missing, and there is a camera → `howdy set device_path <infrared()>`); the app's launcher and icon.
All `optional`: without them the password is as always. The list (../installed/) has `kinobu-face` and the packages of step 1 with the program `face`, `only_kinobu`: nobody renews it without Kinobu, so `kinobu remove` has it ticked.

## Who asks (`pam-config`, `face-gate`)
```
Name: Face unlock on the lock screen (Kinobu)
Default: no
Priority: 512
Auth-Type: Primary
Auth:
	[success=ignore default=2]	pam_succeed_if.so quiet service = gdm-password
	[success=ignore default=1]	pam_exec.so quiet /usr/lib/kinobu-face/gate
	[success=end default=ignore]	/lib/security/howdy/pam_howdy.so
```
`gate` (sh) says yes only when `PAM_USER` has a session of class `user`, `wayland` or `x11`, that is **locked** (`LockedHint`, which GNOME Shell tells logind), of this computer (`Remote=no`) and not closing: that is the lock screen, not the login; with
no `PAM_RHOST`, which GDM sets for a remote login (GNOME's "Remote Login": the person may be sitting in front while another comes in by the network); and when the camera is an infrared one now (`camera.py`, 13 ms). Any other answer, or a missing file, goes on to the password.
The eleven situations and a few more are in `test_face.py`, `TestGate`.

## `kinobu-face` (root, with `pkexec`)
- The action `os.kinobu.face`: `allow_active` = `auth_self_keep`, the rest `no`; `exec.path` = the command. It only acts on the user of `PKEXEC_UID`, refuses to run without it, and sets `umask 077`.
- `add`: first `device_path`, as the step `face.camera` (a camera bought later, or plugged into another port); then `howdy -U <user> add -y <date>`, then `check`. `check`: `/usr/bin/python3 /lib/security/howdy/compare.py <user>`. `clear`: `howdy -U <user> clear -y`.
- After each of Howdy's programs, `sync`: it writes its settings and the faces where they are, and a power cut would leave them empty.
- It prints one word: `ok`, `added` (it is added, but it was not seen when it was tried: whoever adds it again keeps the same look twice), `dark` (13, or `add` saying so), `noface` (11, or `add` without a face), `several` (`add` with more than one person), `nocamera` (no camera in the settings nor found), `busy` (14 with the camera there: it gives no picture), `none` (10), `error`. What Howdy says goes to the journal.

## Iris
- One `Adw.ApplicationWindow`, 460 wide. Is there a face: `/etc/howdy/models/<user>.dat` exists (the folder lets one ask for a name, not list nor read).
- **No camera** (`infrared()` is `""`): `This computer has no infrared camera`, `Plug one in, like the ones made for Windows Hello, and it will appear here`. It looks again every two seconds while the window is open.
- **No face**: the camera's picture in a circle, `Look at the camera`, the button `Add my face`, and below `Quicker than your password, not safer: someone very like you could open it. Your password always works.`
- **With a face**: `Your face opens the lock screen`, the buttons `Try it`, `Add another look` (`With glasses, for example`), `Delete my face` (asks first).
- The picture: OpenCV on `infrared()`, in a thread, 15 a second, as `Gdk.MemoryTexture`; it stops before `kinobu-face` runs (one program at a time can use the camera) and as soon as the window is not the one in use: the lock screen needs the camera at
  once, and GNOME says that a window is hidden three seconds later (`SUSPEND_HIDDEN_TIMEOUT_S`, mutter 50). A camera that gives nothing is waited for 2 s (`NO_PICTURE`), as Howdy does.
- The answers: `dark` → `The picture is too dark. Come closer, or the infrared light of this camera does not work in Linux`; `noface` → `I did not see a face: look straight at the camera`; `busy` → `Another app is using the camera: close it and try again`; `nocamera` → `I cannot find the infrared camera`.
- Sprout shows it on a computer with the package, as it does the other apps.
- The launcher has `TryExec` with the gate: without the package it is not in the app grid. The infrared light blinks, so the pictures much darker than the others are left out of the circle.

## Risks
| Risk | Answer |
|---|---|
| PAM broken = nobody gets in | Every line ends in the password (`default=ignore`, `default=1/2`); only `pam-auth-update` writes `common-auth`, never Kinobu. T3 tries each piece missing |
| A photo opens it | Infrared cameras do not see screens, and see prints badly. Howdy itself warns of it: Iris says so (AC10), and D1 and D2 limit what it opens |
| Ubuntu's next version brings another Python | The package's limits make APT take it out, the password stays, and the next `kinobu update` builds it again (the person's choice is in the list: ../installed/) |
| The laptop's infrared light stays off | Only a real computer tells: T5, by the author |

## Versions and docs
facts.md, "Face unlock" (2026-12-12). Read again before coding: [Howdy](https://github.com/boltgolt/howdy) (a 3.0.3 would bring the fix of `timeout_notice`), `man pam-auth-update`, `man pkexec`.
