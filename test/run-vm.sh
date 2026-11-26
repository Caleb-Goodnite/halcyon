#!/bin/bash
# Try Halcyon OS in a QEMU virtual machine on macOS (Homebrew qemu).
#   test/run-vm.sh            UEFI, boot the ISO
#   test/run-vm.sh bios       legacy BIOS, boot the ISO
#   test/run-vm.sh uefi disk  attach a 24 GB test disk (grows only as it fills) to try installing
#   test/run-vm.sh uefi hd    boot the installed test disk
# On an Apple Silicon Mac an x86 VM is emulated, so it runs much slower than a real laptop.
set -euo pipefail
cd "$(dirname "$0")/.."
mode=${1:-uefi}; extra=${2:-}
ISO=$(ls -t out/halcyon-*-amd64.iso | head -1)
SHARE=$(brew --prefix qemu)/share/qemu
DISK=out/test-disk.qcow2
args=(-m 3072 -smp 4 -machine q35 -accel tcg,thread=multi -cpu max
      -vga std -display cocoa -device qemu-xhci -device usb-tablet
      -nic user,model=virtio-net-pci
      -monitor "${QEMU_MONITOR:-unix:out/qemu-monitor.sock,server,nowait}")
if [ "$mode" = uefi ]; then
    [ -f out/efivars.fd ] || cp "$SHARE/edk2-i386-vars.fd" out/efivars.fd
    args+=(-drive if=pflash,format=raw,readonly=on,file="$SHARE/edk2-x86_64-code.fd"
           -drive if=pflash,format=raw,file=out/efivars.fd)
fi
case "$extra" in
    disk) [ -f "$DISK" ] || qemu-img create -f qcow2 "$DISK" 24G >/dev/null
          args+=(-drive file="$DISK",if=virtio -cdrom "$ISO" -boot d) ;;
    hd)   args+=(-drive file="$DISK",if=virtio) ;;
    *)    args+=(-cdrom "$ISO" -boot d) ;;
esac
exec qemu-system-x86_64 "${args[@]}"
