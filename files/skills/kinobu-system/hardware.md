<!-- Managed by Kinobu: rewritten on every run and update. Do not edit it, changes are lost: add your own skills next to this one. -->
# Hardware (always check it live)

| What | Command |
|---|---|
| Summary | `fastfetch`, `hostnamectl` |
| CPU | `lscpu` |
| Memory | `free -h` |
| GPUs and their drivers | `lspci -nnk \| grep -A3 -E 'VGA\|3D\|Display'` |
| NVIDIA GPU, VRAM, load | `nvidia-smi` (only with the NVIDIA driver) |
| Vulkan / OpenGL | `vulkaninfo --summary`, `glxinfo -B` |
| Disks and partitions (read-only) | `lsblk -f`, `df -h` |
| USB devices | `lsusb` |
| Network | `ip -br a`, `nmcli device` |
| Kernel | `uname -r` |
| Secure Boot | `mokutil --sb-state` |
| Live usage | Mission Center (Ctrl+Shift+Esc), `top` |

## Drivers

```bash
sudo ubuntu-drivers list       # the drivers Ubuntu recommends for this hardware
sudo ubuntu-drivers install    # install them
```

`Kernel driver in use`, in `lspci`, is the driver at work; `llvmpipe` in `glxinfo -B` means that the processor draws, without the card.
Reboot after installing drivers. With Secure Boot on, a new driver may ask to enrol a MOK key at
the next start.

## Face unlock (Grove)

Only with an infrared camera, and only on the lock screen: the login after turning on, `sudo` and the
administrator's windows always ask for the password, on purpose. Do not change that, nor
`/etc/pam.d/common-auth` (`pam-auth-update` writes it).

```bash
dpkg -s kinobu-face | grep Version             # installed? (chosen as "Face unlock" in kinobu install)
grep device_path /etc/howdy/config.ini         # its camera: "none" without one
journalctl -b -g 'howdy|kinobu-face'           # why it failed
sudo apt purge kinobu-face                     # take it out, with every user's face
```

A picture that is always too dark: the laptop needs `linux-enable-ir-emitter` to turn the infrared light on
(not part of @APP_NAME@).
