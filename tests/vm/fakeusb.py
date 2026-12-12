#!/usr/bin/env python3
"""A pretend USB device for the test VM (Echo's slow port notice), served over USB/IP: fakeusb.py fast|usb2|hub|billboard.
Left running as any user; then, as root, attachusb.py plugs it in."""

import socket
import struct
import sys

ENUM, UNLINK = 1, 2                         # USB/IP's commands: a request, and its cancellation
STALL = -32
DEVICE, CONFIGURATION, STRING, BOS = 1, 2, 3, 15      # USB's descriptors
EXTENSION = bytes([7, 0x10, 2, 2, 0, 0, 0])
SUPERSPEED = bytes([10, 0x10, 3, 0, 0x0E, 0, 1, 10, 0xFF, 7])     # "I can go at 5 Gb/s"
KINDS = {                                   # class, name, what its Binary Object Store says
    "fast": (0x00, "Fast Network Adapter", (EXTENSION, SUPERSPEED)),
    "usb2": (0x00, "Old Network Adapter", (EXTENSION,)),
    "hub": (0x09, "USB 3 Hub", (EXTENSION, SUPERSPEED)),
    "billboard": (0x11, "USB-C to HDMI Adapter", (EXTENSION, SUPERSPEED)),
}


def descriptors(kind: str) -> dict[tuple[int, int], bytes]:
    """What the device answers: (type, index) → bytes."""
    number = list(KINDS).index(kind) + 1
    usb_class, name, store = KINDS[kind]
    interface = bytes([9, 4, 0, 0, 0, 0xFF, 0, 0, 0])
    found = {
        (DEVICE, 0): struct.pack("<BBHBBBBHHHBBBB", 18, DEVICE, 0x0210, usb_class, 0, 0, 64, 0x1209, number, 0x100,
                                 1, 2, 3, 1),
        (CONFIGURATION, 0): struct.pack("<BBHBBBBB", 9, CONFIGURATION, 18, 1, 1, 0, 0x80, 50) + interface,
        (BOS, 0): struct.pack("<BBHB", 5, BOS, 5 + sum(map(len, store)), len(store)) + b"".join(store),
        (STRING, 0): b"\x04\x03\x09\x04",
    }
    for index, text in enumerate(("Test maker", name, "T1"), 1):
        raw = text.encode("utf-16-le")
        found[STRING, index] = bytes([2 + len(raw), STRING]) + raw
    return found


def receive(client: socket.socket, size: int) -> bytes:
    """Exactly this many bytes."""
    data = b""
    while len(data) < size:
        part = client.recv(size - len(data))
        if not part:
            raise EOFError
        data += part
    return data


def answer(request: bytes, known: dict[tuple[int, int], bytes]) -> tuple[bytes, int]:
    """(data, status) of a control request."""
    kind, code, value, _index, length = struct.unpack("<BBHHH", request)
    if code == 6:                           # GET_DESCRIPTOR
        data = known.get((value >> 8, value & 255))
        return (b"", STALL) if data is None else (data[:length], 0)
    return (b"\0\0"[:length] if kind & 0x80 else b""), 0


def serve(client: socket.socket, usb_class: int, known: dict[tuple[int, int], bytes]) -> None:
    """One plugging in: the import, then requests until it is unplugged."""
    receive(client, 8 + 32)
    about = struct.pack(">IIIHHHBBBBBB", 1, 2, 3, 0x1209, 1, 0x100, usb_class, 0, 0, 0, 1, 1)
    client.sendall(struct.pack(">HHI", 0x0111, 3, 0) + b"/sys/devices/fake/1-1".ljust(256, b"\0")
                   + b"1-1".ljust(32, b"\0") + about)
    while True:
        header = receive(client, 48)
        command, sequence, _device, inwards, endpoint = struct.unpack(">IIIII", header[:20])
        if command == ENUM:
            length = struct.unpack(">I", header[24:28])[0]
            if not inwards and length:
                receive(client, length)
            data, status = answer(header[40:48], known) if endpoint == 0 else (b"", 0)
            sent = data if inwards else b""
            client.sendall(struct.pack(">IIIIIiIIII", 3, sequence, 0, 0, 0, status, len(sent) if inwards else length,
                                       0, 0, 0) + bytes(8) + sent)
        elif command == UNLINK:
            client.sendall(struct.pack(">IIIIIi", 4, sequence, 0, 0, 0, 0) + bytes(24))


def main() -> None:
    """Serve the device each time it is plugged in."""
    if len(sys.argv) != 2 or sys.argv[1] not in KINDS:
        sys.exit(f"Usage: fakeusb.py {'|'.join(KINDS)}")
    known = descriptors(sys.argv[1])
    server = socket.create_server(("127.0.0.1", 3240))
    print("ready", flush=True)
    while True:
        client, _address = server.accept()
        with client:
            try:
                serve(client, KINDS[sys.argv[1]][0], known)
            except (EOFError, OSError):
                pass                        # unplugged


if __name__ == "__main__":
    main()
