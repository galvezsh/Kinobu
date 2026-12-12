#!/usr/bin/env python3
"""Plugs fakeusb.py's device into the test VM, as root there (first: modprobe vhci_hcd). To unplug it:
echo PORT > /sys/devices/platform/vhci_hcd.0/detach"""

import socket
import struct
from pathlib import Path

CONTROLLER = Path("/sys/devices/platform/vhci_hcd.0")
FREE, HIGH_SPEED = "004", 3                 # a port with nothing in it; USB 2 at 480 Mb/s


def main() -> None:
    """Ask for the device and hand the connection to the kernel."""
    server = socket.create_connection(("127.0.0.1", 3240))
    server.sendall(struct.pack(">HHI", 0x0111, 0x8003, 0) + b"1-1".ljust(32, b"\0"))
    left = 8 + 312
    while left:
        part = server.recv(left)
        if not part:
            raise SystemExit("fakeusb.py went away")
        left -= len(part)
    ports = [line.split() for line in (CONTROLLER / "status").read_text().splitlines()[1:]]
    port = next(int(p[1]) for p in ports if p[0] == "hs" and p[2] == FREE)
    (CONTROLLER / "attach").write_text(f"{port} {server.fileno()} {0x10002 + port} {HIGH_SPEED}")
    print("attached to port", port)


if __name__ == "__main__":
    main()
