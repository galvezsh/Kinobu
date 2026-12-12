"""The infrared camera, like the ones made for Windows Hello: the one whose pictures are only grey. It is asked
what it can do and no picture is read, so its light does not go on."""

import errno
import fcntl
import os
import struct
from collections.abc import Iterator
from pathlib import Path

SYSFS, DEV, BY_PATH = Path("/sys/class/video4linux"), Path("/dev"), Path("/dev/v4l/by-path")
VIDIOC_QUERYCAP, VIDIOC_ENUM_FMT = 0x80685600, 0xC0405602
CAPABILITY_SIZE, DEVICE_CAPS = 104, 88              # struct v4l2_capability and where its device_caps is
FORMAT_SIZE, PIXEL_FORMAT = 64, 44                  # struct v4l2_fmtdesc and where its pixelformat is
CAN_CAPTURE = 1                                     # V4L2_CAP_VIDEO_CAPTURE, and V4L2_BUF_TYPE_VIDEO_CAPTURE
GREY = {b"GREY", b"Y8I ", b"Y10 ", b"Y10B", b"Y12 ", b"Y16 "}


def formats(fd: int) -> Iterator[bytes]:
    """The picture formats of an open camera, as their four letters; none for what does not give pictures."""
    capability = bytearray(CAPABILITY_SIZE)
    fcntl.ioctl(fd, VIDIOC_QUERYCAP, capability)
    if not struct.unpack_from("<I", capability, DEVICE_CAPS)[0] & CAN_CAPTURE:
        return
    for index in range(64):
        entry = bytearray(struct.pack("<II", index, CAN_CAPTURE).ljust(FORMAT_SIZE, b"\0"))
        try:
            fcntl.ioctl(fd, VIDIOC_ENUM_FMT, entry)
        except OSError as e:
            if e.errno == errno.EINVAL:             # there are no more
                return
            raise
        yield bytes(entry[PIXEL_FORMAT:PIXEL_FORMAT + 4])


def is_infrared(device: Path) -> bool:
    """True when a camera only gives grey pictures."""
    try:
        fd = os.open(device, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
    except OSError:
        return False
    try:
        found = set(formats(fd))
    except OSError:
        return False
    finally:
        os.close(fd)
    return bool(found) and found <= GREY


def infrared() -> str:
    """The infrared camera, by the name that does not change with the order of starting; "" without one."""
    names = {p.name for p in SYSFS.glob("video*") if is_infrared(DEV / p.name)}
    for link in sorted(BY_PATH.glob("*")) if names else []:
        if link.resolve().name in names:
            return str(link)
    return ""
