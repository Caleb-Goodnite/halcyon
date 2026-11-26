#!/bin/bash
# Build Halcyon OS from macOS using a Lima Debian VM (default VM name: glassbuild).
#
#   ./build.sh            full build -> out/halcyon-<version>-amd64.iso
#   ./build.sh customize  re-apply theme/config changes and rebuild the ISO (fast path)
#   ./build.sh iso        rebuild only the ISO from the existing compressed system
#   ./build.sh clean      delete build files inside the VM and return the space to macOS
#
# On a Debian/Ubuntu machine you can skip Lima and run build/build-iso.sh directly as root.
set -euo pipefail
cd "$(dirname "$0")"

VM=${VM:-glassbuild}
ARCH=${ARCH:-amd64}
VERSION=$(cat config/version)
OUT="out/halcyon-$VERSION-$ARCH.iso"
vm() { limactl shell "$VM" -- "$@"; }

sync_src() {
    vm sudo mkdir -p /srv/halcyon/src
    vm sudo rm -rf /srv/halcyon/src.new
    vm sudo mkdir -p /srv/halcyon/src.new
    COPYFILE_DISABLE=1 tar --no-xattrs --exclude=out --exclude=.git -czf - . | vm sudo tar -xzf - -C /srv/halcyon/src.new
    vm sudo bash -c 'rm -rf /srv/halcyon/src && mv /srv/halcyon/src.new /srv/halcyon/src'
}

# The package version counts git commits, and git is here on the Mac, not in the VM.
DEB_VERSION=$(build/version.sh)
run() { vm sudo env ARCH="$ARCH" HALCYON_DEB_VERSION="$DEB_VERSION" bash /srv/halcyon/src/build/build-iso.sh "$@"; }

write_iso() {
    mkdir -p out
    rm -f "$OUT"
    # Streamed straight to macOS so the ISO never takes space inside the VM.
    run iso - > "$OUT.part"
    mv "$OUT.part" "$OUT"
    ls -lh "$OUT"
}

case "${1:-all}" in
    all)
        vm sudo apt-get install -y -qq mmdebstrap arch-test python3-pil librsvg2-bin squashfs-tools xorriso dosfstools rsync grub-common >/dev/null
        sync_src; run all; write_iso ;;
    customize)
        sync_src; run customize; run squashfs; write_iso ;;
    iso)
        sync_src; write_iso ;;
    clean)
        vm sudo bash -c 'for m in run dev sys proc; do umount -R /srv/halcyon/work/rootfs/$m 2>/dev/null; done; rm -rf /srv/halcyon/work; apt-get clean; fstrim /'
        echo "Build files removed from the VM." ;;
    *) echo "usage: $0 [all|customize|iso|clean]" >&2; exit 2 ;;
esac
