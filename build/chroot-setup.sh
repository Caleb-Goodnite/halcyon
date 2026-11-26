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

say "branding"
if ! dpkg-divert --list /etc/os-release | grep -q .; then
    dpkg-divert --local --rename --divert /etc/os-release.debian --add /etc/os-release
fi
cat > /etc/os-release <<EOF
PRETTY_NAME="Halcyon OS $VERSION"
NAME="Halcyon OS"
VERSION_ID="$VERSION"
VERSION="$VERSION ($CODENAME)"
VERSION_CODENAME=trixie
ID=halcyon
ID_LIKE=debian
LOGO=halcyon-logo
EOF
printf 'Halcyon OS %s \\n \\l\n\n' "$VERSION" > /etc/issue

# xfdesktop falls back to its own default pictures; point all of them at Halcyon's wallpaper.
for f in /usr/share/backgrounds/xfce/*; do
    case "$f" in *.xfce) continue ;; esac   # our own backups from an earlier run
    [ -L "$f" ] && continue
    dpkg-divert --local --rename --divert "$f.xfce" --add "$f" >/dev/null
    ln -sf /usr/share/backgrounds/halcyon/ridge-day.jpg "$f"
done

say "app names and menu tidy-up"
mkdir -p /usr/local/share/applications
rename_app() {  # desktop-file-id, new name
    local src=/usr/share/applications/$1.desktop dst=/usr/local/share/applications/$1.desktop
    [ -f "$src" ] || { echo "     (skip $1: not installed)"; return; }
    awk -v name="$2" '
        /^\[/ { main = ($0 == "[Desktop Entry]") }
        main && /^Name(\[[^]]*\])?=/ { if ($0 ~ /^Name=/) print "Name=" name; next }
        main && /^GenericName/ { next }
        { print }' "$src" > "$dst"
}
rename_app thunar "Files"
rename_app org.xfce.mousepad "Text Editor"
rename_app xfce4-terminal "Terminal"
rename_app xfce-settings-manager "Settings"
rename_app org.xfce.ristretto "Image Viewer"
rename_app xfce4-taskmanager "Activity"
rename_app galculator "Calculator"
rename_app org.xfce.Parole "Media Player"
rename_app xfce4-screenshooter "Screenshot"
rename_app org.pulseaudio.pavucontrol "Sound Settings"
rename_app nm-connection-editor "Network Connections"
rename_app blueman-manager "Bluetooth"
rename_app xarchiver "Archive Utility"
hide_app() {
    for id in "$@"; do
        local src=/usr/share/applications/$id.desktop
        [ -f "$src" ] || continue
        { grep -v '^NoDisplay=' "$src"; } | sed '/^\[Desktop Entry\]/a NoDisplay=true' > "/usr/local/share/applications/$id.desktop"
    done
}
hide_app rofi rofi-theme-selector picom plank python3.13 calamares ktelnetservice6 \
    org.kde.kded6 org.kde.kiod6 org.kde.kwalletd6 xfce4-web-browser xfce4-file-manager \
    xfce4-mail-reader xfce4-terminal-emulator thunar-bulk-rename xfce4-session-logout
update-desktop-database -q /usr/local/share/applications /usr/share/applications 2>/dev/null || true

say "icons, schemas, dconf"
for t in hicolor Halcyon Halcyon-Dark; do gtk-update-icon-cache -q -f /usr/share/icons/$t 2>/dev/null || true; done
dconf update

say "services"
systemctl enable NetworkManager bluetooth tlp zramswap ufw lightdm >/dev/null 2>&1 || true
systemctl mask systemd-rfkill.service systemd-rfkill.socket >/dev/null 2>&1 || true  # TLP manages radios
systemctl --global enable pipewire.socket pipewire-pulse.socket wireplumber.service >/dev/null 2>&1 || true
sed -i 's/^ENABLED=.*/ENABLED=yes/' /etc/ufw/ufw.conf

say "boot splash"
T=/usr/share/plymouth/themes
for f in bullet.png entry.png lock.png capslock.png keyboard.png keymap-render.png; do
    [ -f "$T/spinner/$f" ] && cp -n "$T/spinner/$f" "$T/halcyon/"
done
plymouth-set-default-theme halcyon

say "permissions on Halcyon tools"
chmod 755 /usr/bin/halcyon-* /usr/lib/halcyon/*/ /usr/lib/halcyon/power-mode /usr/lib/halcyon/system-setting \
    /usr/lib/halcyon/session /usr/lib/halcyon/first-login /usr/lib/halcyon/rofi-launch /usr/lib/halcyon/installer/*
chmod 644 /usr/lib/halcyon/hc.py

say "initramfs"
cat > /etc/initramfs-tools/conf.d/halcyon <<'EOF'
COMPRESS=zstd
EOF
update-initramfs -u -k all >/dev/null

say "cleanup"
apt-get clean
rm -rf /var/lib/apt/lists/* /var/cache/apt/*.bin /tmp/* /var/tmp/* /root/.bash_history
find /var/log -type f -exec truncate -s 0 {} +
: > /etc/machine-id
rm -f /var/lib/dbus/machine-id
: > /etc/resolv.conf
