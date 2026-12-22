#!/bin/bash
# System configuration, run inside the target rootfs by build-iso.sh (re-runnable).
set -euo pipefail
say() { echo "  -> $*"; }
CODENAME="Ridge"

say "locale and hostname"
sed -i 's/^# *\(en_US.UTF-8 UTF-8\)/\1/' /etc/locale.gen
grep -q '^en_US.UTF-8 UTF-8' /etc/locale.gen || echo 'en_US.UTF-8 UTF-8' >> /etc/locale.gen
locale-gen >/dev/null
update-locale LANG=en_US.UTF-8
echo halcyon > /etc/hostname
printf '127.0.0.1\tlocalhost\n127.0.1.1\thalcyon\n::1\t\tlocalhost ip6-localhost ip6-loopback\n' > /etc/hosts

say "retired pieces (re-used build trees keep what we've since dropped)"
RETIRED_PKGS="plank"
for p in $RETIRED_PKGS; do
    dpkg -s "$p" >/dev/null 2>&1 && apt-get purge -y "$p" >/dev/null
done
apt-get autoremove --purge -y >/dev/null
rm -rf /etc/skel/.config/plank /usr/share/plank

say "Halcyon system settings (also run by every update)"
/usr/lib/halcyon/configure-system

say "services"
systemctl enable NetworkManager bluetooth tlp zramswap ufw lightdm halcyon-startup-chime halcyon-user-pictures halcyon-shutdown-check earlyoom >/dev/null 2>&1 || true
systemctl mask systemd-rfkill.service systemd-rfkill.socket >/dev/null 2>&1 || true  # TLP manages radios
systemctl --global enable pipewire.socket pipewire-pulse.socket wireplumber.service >/dev/null 2>&1 || true
sed -i 's/^ENABLED=.*/ENABLED=yes/' /etc/ufw/ufw.conf

say "boot splash"
plymouth-set-default-theme halcyon

say "initramfs"
cat > /etc/initramfs-tools/conf.d/halcyon <<'EOF'
COMPRESS=zstd
EOF
update-initramfs -u -k all >/dev/null

say "installer self-check"
# 1.0 and 1.5 shipped without unsquashfs, so no install could finish. Stop the build instead.
for c in calamares unsquashfs rsync mkfs.ext4 mkfs.fat cryptsetup grub-install update-grub efibootmgr parted hwclock; do
    command -v "$c" >/dev/null || { echo "the installer needs $c, which isn't in the image" >&2; exit 1; }
done
for m in $(sed -n '/- exec:/,/- show:/s/^ *- \([a-z]*\)\(@.*\)\{0,1\}$/\1/p' /etc/calamares/settings.conf); do
    ls -d /usr/lib/*/calamares/modules/"$m" >/dev/null 2>&1 ||
        { echo "the installer step \"$m\" doesn't exist" >&2; exit 1; }
done

say "cleanup"
apt-get clean
rm -rf /var/lib/apt/lists/* /var/cache/apt/*.bin /tmp/* /var/tmp/* /root/.bash_history
find /var/log -type f -exec truncate -s 0 {} +
: > /etc/machine-id
rm -f /var/lib/dbus/machine-id
: > /etc/resolv.conf
