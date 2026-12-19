#!/bin/bash
# Halcyon OS image builder. Runs as root inside a Debian 13 build machine
# (the Lima VM on macOS, or any Debian/Ubuntu box).
#
#   build-iso.sh rootfs     install packages into $WORK/rootfs (cached by package-list hash)
#   build-iso.sh customize  apply overlay, generated art and system setup (fast, re-runnable)
#   build-iso.sh squashfs   pack the rootfs into $WORK/iso/live/filesystem.squashfs
#   build-iso.sh iso FILE   write the bootable hybrid ISO to FILE ("-" = stdout)
#   build-iso.sh all        rootfs + customize + squashfs
#
# Disk use is kept low on purpose: only the rootfs and one squashfs exist at a time,
# and the ISO can be streamed straight to the host instead of being stored here.
set -euo pipefail

ARCH=${ARCH:-amd64}
SUITE=trixie
MIRROR=${MIRROR:-http://deb.debian.org/debian}
SRC=${SRC:-/srv/halcyon/src}
WORK=${WORK:-/srv/halcyon/work}
R=$WORK/rootfs
ISO=$WORK/iso
VERSION=$(cat "$SRC/config/version")
COMPONENTS="main contrib non-free non-free-firmware"

log() { echo "==> $*" >&2; }

package_list() {
    grep -hv '^\s*#' "$SRC/config/packages.list" "$SRC/config/packages-$ARCH.list" | awk 'NF' | sort -u
}

mount_chroot() {
    mountpoint -q "$R/proc" || mount -t proc proc "$R/proc"
    mountpoint -q "$R/sys" || mount -t sysfs sys "$R/sys"
    mountpoint -q "$R/dev" || mount --rbind /dev "$R/dev"
    mountpoint -q "$R/run" || mount -t tmpfs tmpfs "$R/run"
}

umount_chroot() {
    for m in run dev sys proc; do
        mountpoint -q "$R/$m" && umount -R "$R/$m" || true
    done
}

stage_rootfs() {
    local hash
    hash=$(package_list | sha256sum | cut -c1-16)-$ARCH
    # Same package list: still bring in Debian's latest fixes (update_rootfs with nothing to add),
    # so a new install doesn't start out dozens of updates behind.
    if [ -f "$R/.halcyon-pkglist" ] && [ "$(cut -d- -f2 "$R/.halcyon-pkgs")" = "$ARCH" ]; then
        update_rootfs
    else
        create_rootfs
    fi
    package_list > "$R/.halcyon-pkglist"
    echo "$hash" > "$R/.halcyon-pkgs"
}

# Package list edited: install/purge just the difference instead of starting over.
update_rootfs() {
    local added removed
    added=$(comm -13 "$R/.halcyon-pkglist" <(package_list) | paste -sd' ' -)
    removed=$(comm -23 "$R/.halcyon-pkglist" <(package_list) | paste -sd' ' -)
    log "updating rootfs: +[$added] -[$removed]"
    trap umount_chroot EXIT
    mount_chroot
    cp /etc/resolv.conf "$R/etc/resolv.conf"
    local apt="chroot $R env DEBIAN_FRONTEND=noninteractive apt-get -y -o APT::Install-Recommends=false"
    # Debian's lists only: the image's own Halcyon update source (from halcyon-desktop) isn't
    # needed here, and before the first update is published it has nothing to list.
    $apt update -qq -o Dir::Etc::SourceParts=/nonexistent
    # A customize run that needed packages not installed yet leaves halcyon-desktop half-configured,
    # which makes apt refuse everything. Take it out; the customize stage installs it again.
    if ! chroot "$R" dpkg-query -W -f='${Status}' halcyon-desktop 2>/dev/null | grep -q "ok installed"; then
        chroot "$R" dpkg --remove --force-depends halcyon-desktop >/dev/null 2>&1 || true
    fi
    [ -n "$added" ] && $apt install $added
    [ -n "$removed" ] && $apt purge $removed
    $apt full-upgrade
    # A kernel update leaves the old kernel installed; the image only needs the newest.
    local k newest
    newest=$(ls "$R/boot" | sed -n 's/^vmlinuz-//p' | sort -V | tail -1)
    for k in $(ls "$R/boot" | sed -n 's/^vmlinuz-//p'); do
        [ "$k" = "$newest" ] || $apt purge "linux-image-$k"
    done
    $apt autoremove --purge
    $apt clean
    umount_chroot
    trap - EXIT
}

create_rootfs() {
    umount_chroot
    rm -rf "$R"
    mkdir -p "$WORK"
    log "installing $(package_list | wc -l) packages for $ARCH (this takes a while)"
    mmdebstrap \
        --arch="$ARCH" --variant=minbase \
        --components="$COMPONENTS" \
        --aptopt='APT::Install-Recommends "false"' \
        --aptopt='Acquire::Languages "none"' \
        --dpkgopt='path-exclude=/usr/share/man/*' \
        --dpkgopt='path-exclude=/usr/share/info/*' \
        --dpkgopt='path-exclude=/usr/share/doc/*' \
        --dpkgopt='path-include=/usr/share/doc/*/copyright' \
        --dpkgopt='path-exclude=/usr/share/lintian/*' \
        --include="$(package_list | paste -sd, -)" \
        "$SUITE" "$R" \
        "deb $MIRROR $SUITE $COMPONENTS" \
        "deb $MIRROR $SUITE-updates $COMPONENTS" \
        "deb http://security.debian.org/debian-security $SUITE-security $COMPONENTS"
}

stage_customize() {
    [ -f "$R/.halcyon-pkgs" ] || { log "run the rootfs stage first"; exit 1; }
    trap umount_chroot EXIT
    mount_chroot

    log "generating artwork"
    rm -rf "$WORK/assets"
    python3 "$SRC/assets/generate.py" "$WORK/assets" "$VERSION"

    log "applying overlay"
    # The live-USB-only files come from here; everything else is (re)installed by the package below.
    rsync -a --no-owner --no-group "$SRC/overlay/" "$R/"
    rsync -a --no-owner --no-group "$WORK/assets/rootfs/" "$R/"

    local deb_version deb
    deb_version="${HALCYON_DEB_VERSION:-$(sh "$SRC/build/version.sh")}"
    log "installing halcyon-desktop $deb_version"
    rm -rf "$WORK/deb"
    deb="$(bash "$SRC/build/make-deb.sh" "$ARCH" "$deb_version" "$WORK/deb" "$WORK/assets")"
    cp "$deb" "$R/tmp/halcyon-desktop.deb"
    chroot "$R" env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/root LANG=C.UTF-8 DEBIAN_FRONTEND=noninteractive \
        dpkg -i --force-confnew /tmp/halcyon-desktop.deb
    rm -rf "$R/tmp/halcyon-desktop.deb" "$WORK/deb"

    log "configuring system inside chroot"
    cp "$SRC/build/chroot-setup.sh" "$R/tmp/chroot-setup.sh"
    chroot "$R" env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/root LANG=C.UTF-8 \
        ARCH="$ARCH" VERSION="$VERSION" DEBIAN_FRONTEND=noninteractive \
        bash /tmp/chroot-setup.sh
    rm -f "$R/tmp/chroot-setup.sh"

    umount_chroot
    trap - EXIT
}

stage_squashfs() {
    umount_chroot
    mkdir -p "$ISO/live"
    rm -f "$ISO/live/filesystem.squashfs"
    log "compressing root filesystem"
    local bcj=()
    [ "$ARCH" = amd64 ] && bcj=(-Xbcj x86)
    mksquashfs "$R" "$ISO/live/filesystem.squashfs" -noappend -comp xz "${bcj[@]}" -b 1M \
        -wildcards -e 'proc/*' 'sys/*' 'dev/*' 'run/*' 'tmp/*' '.halcyon-pkgs' \
        'var/cache/apt/*.bin' 'var/cache/apt/archives/*.deb' 'var/lib/apt/lists/*' >&2
    du -h "$ISO/live/filesystem.squashfs" >&2
}

stage_iso() {
    local out=${1:?output file or -}
    local kver
    kver=$(ls "$R/boot" | sed -n 's/^vmlinuz-//p' | sort -V | tail -1)
    log "assembling boot files (kernel $kver)"
    cp "$R/boot/vmlinuz-$kver" "$ISO/live/vmlinuz"
    cp "$R/boot/initrd.img-$kver" "$ISO/live/initrd.img"

    rm -rf "$ISO/boot" "$ISO/.disk" "$ISO/EFI"
    mkdir -p "$ISO/boot/grub/fonts" "$ISO/.disk"
    echo "Halcyon OS $VERSION $ARCH" > "$ISO/.disk/info"
    cp -r "$WORK/assets/grub/theme" "$ISO/boot/grub/themes-halcyon"
    cp "$WORK/assets/grub/"*.pf2 "$ISO/boot/grub/fonts/"
    cp "$R/usr/share/grub/unicode.pf2" "$ISO/boot/grub/fonts/"
    sed "s/@VERSION@/$VERSION/g" "$SRC/build/grub.cfg" > "$ISO/boot/grub/grub.cfg"

    # BIOS: GRUB El Torito image + modules loaded from the ISO.
    cp -r "$R/usr/lib/grub/i386-pc" "$ISO/boot/grub/i386-pc"
    grub-mkimage -O i386-pc-eltorito -d "$R/usr/lib/grub/i386-pc" -p /boot/grub \
        -o "$ISO/boot/grub/bios.img" \
        biosdisk iso9660 part_msdos part_gpt normal configfile linux search \
        search_fs_file echo test all_video gfxterm gfxmenu png font ls cat

    # UEFI: Debian's signed shim + signed CD GRUB, so Secure Boot laptops boot too.
    local efi="$WORK/efi.img" mnt="$WORK/efi-mnt"
    rm -f "$efi"; mkdir -p "$mnt"
    mkfs.vfat -C -n HALCYON_EFI "$efi" 8192 >/dev/null
    mount -o loop "$efi" "$mnt"
    mkdir -p "$mnt/EFI/boot" "$mnt/EFI/debian"
    cp "$R/usr/lib/shim/shimx64.efi.signed" "$mnt/EFI/boot/bootx64.efi"
    cp "$R/usr/lib/shim/mmx64.efi.signed" "$mnt/EFI/boot/mmx64.efi"
    cp "$R/usr/lib/grub/x86_64-efi-signed/gcdx64.efi.signed" "$mnt/EFI/boot/grubx64.efi"
    # Fallback config in case the signed image looks next to itself.
    printf 'search --file --set=root /.disk/info\nset prefix=($root)/boot/grub\nconfigfile $prefix/grub.cfg\n' \
        | tee "$mnt/EFI/boot/grub.cfg" > "$mnt/EFI/debian/grub.cfg"
    umount "$mnt"
    cp "$efi" "$ISO/boot/grub/efi.img"

    log "writing ISO"
    local target=$out  # "-" streams the ISO to stdout
    xorriso -as mkisofs \
        -iso-level 3 -full-iso9660-filenames -joliet -joliet-long -rational-rock \
        -volid "HALCYON_${VERSION//./_}" \
        --grub2-mbr "$R/usr/lib/grub/i386-pc/boot_hybrid.img" \
        -partition_offset 16 --mbr-force-bootable \
        -append_partition 2 28732ac11ff8d211ba4b00a0c93ec93b "$efi" -appended_part_as_gpt \
        -iso_mbr_part_type a2a0d0ebe5b9334487c068b6b72699c7 \
        -c boot/boot.catalog \
        -eltorito-boot boot/grub/bios.img -no-emul-boot -boot-load-size 4 -boot-info-table --grub2-boot-info \
        -eltorito-alt-boot -e --interval:appended_partition_2:all:: -no-emul-boot \
        -o "$target" "$ISO" 2> >(grep -v -E '^(xorriso : UPDATE|Drive current)' >&2)
    rm -f "$efi"
}

case "${1:-all}" in
    rootfs) stage_rootfs ;;
    customize) stage_customize ;;
    squashfs) stage_squashfs ;;
    iso) stage_iso "${2:-$WORK/halcyon.iso}" ;;
    all) stage_rootfs; stage_customize; stage_squashfs ;;
    *) echo "unknown stage: $1" >&2; exit 2 ;;
esac
