# Halcyon OS

A lightweight Linux desktop with the calm, simple feel of the classic 2014-era Mac
desktop. Flat-but-detailed icons, a frosted menu bar, a translucent 2-D dock, and
traffic-light window buttons. It adds modern privacy and battery features, and every
asset is original.

Built on Debian 13 and the Linux kernel, booted by GRUB (BIOS and UEFI, Secure Boot
via Debian's signed shim). Runs on old hardware: X11, no GPU required, about 600 MB of RAM at idle.

## What's in it

| Mac idea | Halcyon |
|---|---|
| Menu bar with app menus | Xfce panel: logo menu (About, Settings, Sleep, Restart, Shut Down), global app menu, weather, Wi-Fi, sound, battery %, clock |
| Dock | Plank with launch bounce, running-app dots, optional magnification |
| Spotlight | **Search**, Super+Space (local only, nothing leaves the computer) |
| Launchpad | **Apps** grid, Super+A |
| Mission Control | **Overview**, Super+Up |
| Control Center | Wi-Fi, Bluetooth, Dark Mode, Low Power, Do Not Disturb, brightness, volume |
| Finder | **Files** (Thunar) |
| Force Quit | Alt+Super+Esc |
| Screenshots | Shift+Super+3 / 4 / 5 |
| Privacy indicators | Orange dot = microphone, green dot = camera, with a notification naming the app |

**Privacy & Security** shows which apps are using the mic, camera, and network right
now. It explains what each account permission allows, has switches for the firewall
(on by default), automatic security updates, and network time, and lists every part
of the system that contacts the internet and why.

**Battery:** TLP power management (PCIe/SATA/USB/Wi-Fi/audio power saving, CPU energy
hints), compressed RAM swap, and hardware video decoding. **Low Power Mode** also turns
off animations and blur, and it switches on by itself at 20% battery.

**Smoothness:** picom animations for opening, closing, and minimizing windows, plus
rounded corners and frosted blur. It falls back to a lighter compositor on hardware that
can't keep up.

## Build (macOS host)

Needs Homebrew `lima` with a Debian 13 VM (default name `glassbuild`, override with `VM=`).

```bash
./build.sh            # full build → out/halcyon-1.0-amd64.iso
./build.sh customize  # after theme/config edits: faster rebuild
./build.sh clean      # delete build files in the VM and give the space back to macOS
```

Peak disk use is about 4.5 GB inside the VM plus the ~1.3 GB ISO on the Mac. The ISO is
streamed out of the VM rather than copied.

On a Debian/Ubuntu machine, skip Lima and run `sudo build/build-iso.sh all` and
`sudo build/build-iso.sh iso halcyon.iso`.

## Try it

```bash
test/run-vm.sh            # UEFI live session
test/run-vm.sh bios       # legacy BIOS
test/run-vm.sh uefi disk  # with a test disk, to try the installer
test/run-vm.sh uefi hd    # boot what you installed
```

On an Apple Silicon Mac the x86 VM is emulated, so expect it to be slow. Real hardware is
much faster.

To put it on a USB stick, write the ISO with balenaEtcher, or with `dd` on the raw disk.
Then boot the laptop from USB. The installer can go **alongside** an existing OS (it shrinks
a partition), **replace** one partition, use **manual** partitioning, or erase the disk.
Disk encryption is optional.

## Layout

```
build.sh                  host wrapper (Lima)
build/build-iso.sh        stages: rootfs → customize → squashfs → iso
build/chroot-setup.sh     system setup run inside the image
build/grub.cfg            live USB boot menu
config/packages*.list     package sets (shared + per-architecture; arm64 is prepared)
assets/generate.py        draws wallpapers, logo, window buttons, boot and installer art
overlay/                  files copied into the image (themes, configs, Halcyon apps)
test/run-vm.sh            QEMU launcher
```

Halcyon's own apps are Python + GTK 3 in `overlay/usr/bin/halcyon-*` and run on any CPU
architecture.
