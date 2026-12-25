<!-- Managed by Kinobu: rewritten on every run and update. Do not edit it, changes are lost: add your own skills next to this one. -->
# Software

## Where software comes from, in order

1. Ubuntu's repositories: `apt search <name>`, `sudo apt install <pkg>`; `sudo apt remove <pkg>` and then `sudo apt autoremove`
   (without it a suite such as LibreOffice leaves parts, with their icons)
2. Snap: `snap find <name>`, `sudo snap install <name>` (IDEs need `--classic`)
3. The vendor's official `.deb`: `sudo apt install ./file.deb` (it resolves dependencies)

What is installed: `dpkg -l | grep <name>`, `snap list`, `command -v <tool>`. Most apps were
chosen in menus at setup: never assume one is there. `kinobu list` tells the ones @APP_NAME@ installed.

Third-party repositories (`/etc/apt/sources.list.d/`, keys in `/usr/share/keyrings/` and
`/etc/apt/keyrings/`) exist only for the apps chosen at setup. Google Chrome's `.deb` adds its own.
With an x86-64-v3 CPU, `/etc/apt/apt.conf.d/99enable-amd64v3` makes APT prefer packages built for
it; removing that file goes back to plain amd64 ones.

## Updating

```bash
sudo apt update && sudo apt full-upgrade
sudo snap refresh
```

Security updates install themselves. After a kernel or driver update, `/run/reboot-required`
exists: reboot. Handy and LM Studio are `.deb` files from their vendors, outside APT: @APP_NAME@'s update
installs Handy's new releases; LM Studio's, by hand, from its page (lmstudio.ai).

## Docker

Check with `command -v docker`. To add it, use Docker's official repository
(docs.docker.com/engine/install/ubuntu), then:

```bash
sudo apt install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

Use `sudo docker …`. The `docker` group avoids sudo but equals passwordless root: only if the user
explicitly asks (`sudo usermod -aG docker $USER`, then log out and in). GPUs inside containers also need the NVIDIA Container Toolkit.

## Games

Steam, when chosen at setup, is Valve's own package (`steam-launcher`) from Valve's source, with 32-bit packages allowed
(`dpkg --print-foreign-architectures`). A game that does not open: first the 32-bit half of the driver, which must have the version of
the other (`dpkg -l 'libnvidia-gl-*'`; with AMD or Intel, `mesa-vulkan-drivers:i386`). The games and their saves are in `~/.local/share/Steam`: never delete it unasked.
A game that looks hung at its first start is often preparing its shaders: `top -H` shows `dxvk-shader` threads, and it ends by itself in minutes. Slow with two graphics cards: see which one draws the desktop
(`journalctl -b _COMM=gnome-shell | grep primary`), where the screen is plugged, and its Hz. Some large games stay slower than on Windows, or take much more memory: that is the translation, not a fault of the computer.
XTerm and UXTerm are the terminal that Steam needs (taking `xterm` out takes Steam out): Kinobu hides them from the apps with two files in `/usr/local/share/applications/` (`debian-xterm.desktop`, `debian-uxterm.desktop`).
To see them again: `sudo rm` those two; an update leaves it so.

## Virtual machines

virt-manager with QEMU and KVM, when chosen at setup: `virsh -c qemu:///system list --all`, disks
in `/var/lib/libvirt/images/`, NAT network `default`. It asks for the password in GNOME's window, also of who is in the
`libvirt` group (as good as root, and Ubuntu's package puts every administrator in it):
`/etc/systemd/system/libvirtd.{service,socket}.d/kinobu.conf` and a polkit rule do it. Never pass host disks or
devices (USB, GPU) to a VM without asking. If KVM is missing right after installing, log out and in.

## Languages and IDEs

- Java: GraalVM in `/opt/java/` (`echo $JAVA_HOME`), first in a terminal's PATH, so `update-alternatives` changes nothing there. Another
  version beside it: `sudo apt install openjdk-17-jdk`, and in a project's terminal `export JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64
  PATH=/usr/lib/jvm/java-17-openjdk-amd64/bin:$PATH` (in an IDE, the project's JDK).
- Node.js and npm from APT; global npm packages go to `~/.local` (no sudo).
- Python: `python3` with `pip` and `venv`; `uv` and `uvx` in `~/.local/bin`.
- IDEs (JetBrains, Android Studio, Eclipse…) are snaps when chosen: `snap list`.
