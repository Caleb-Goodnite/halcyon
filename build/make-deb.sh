#!/bin/bash
# Build the halcyon-desktop package: every Halcyon file (overlay/ plus the generated artwork) in
# one Debian package, so installed computers update Halcyon with apt like any other software.
#
#   build/make-deb.sh <amd64|arm64> <version> <out-dir> <artwork-dir> [notes-file]
#
# <artwork-dir> is what assets/generate.py wrote. notes-file: one change per line, shown as
# "What's new" in Settings > Software Update. Used by the ISO build and by the update workflow.
set -euo pipefail
ARCH="${1:?arch}" VERSION="${2:?version}" OUT="${3:?out dir}" ART="${4:?artwork dir}" NOTES="${5:-}"
SRC="$(cd "$(dirname "$0")/.." && pwd)"
. "$SRC/config/updates.conf"
RELEASE="$(cat "$SRC/config/version")"

PKG="$(mktemp -d)"
trap 'rm -rf "$PKG"' EXIT
R="$PKG/root"
mkdir -p "$R"

# Files that only belong on the live USB stay out: the installer deletes them, and an update
# must never bring them back (the live session's password-free admin rules, the installer).
rsync -rlt \
  --exclude /etc/polkit-1/rules.d/49-halcyon-live.rules --exclude /etc/live \
  --exclude /etc/calamares --exclude /usr/share/applications/halcyon-install.desktop \
  "$SRC/overlay/" "$ART/rootfs/" "$R/"
find "$R" -type d -exec chmod 755 {} +
find "$R" -type f -exec chmod 644 {} +
chmod 755 "$R"/usr/bin/* "$R"/usr/lib/halcyon/installer/* "$R"/etc/grub.d/*
find "$R/usr/lib/halcyon" -maxdepth 1 -type f ! -name '*.py' -exec chmod 755 {} +
chmod 755 "$R"/usr/lib/halcyon/mac/*

# The update source, once a signing key exists (build/make-signing-key.sh).
if [ -s "$SRC/config/halcyon-archive-keyring.gpg" ]; then
  install -D -m644 "$SRC/config/halcyon-archive-keyring.gpg" "$R/usr/share/keyrings/halcyon-archive-keyring.gpg"
  mkdir -p "$R/etc/apt/sources.list.d"
  cat > "$R/etc/apt/sources.list.d/halcyon.sources" <<SOURCES
# Halcyon OS updates (Settings > Software Update). Signed; see /usr/share/keyrings.
Types: deb
URIs: $UPDATE_URL
Suites: $UPDATE_CHANNEL
Components: main
Signed-By: /usr/share/keyrings/halcyon-archive-keyring.gpg
SOURCES
fi
build="${VERSION#*:}"; build="${build%%+*}"
cat > "$R/usr/share/halcyon/build-info" <<INFO
HALCYON_VERSION=$VERSION
HALCYON_RELEASE=$RELEASE
HALCYON_BUILD=$build
HALCYON_CODENAME=Ridge
ARCH=$ARCH
BUILD_DATE=$(date -u +%Y-%m-%dT%H:%M:%SZ)
UPDATE_URL=$UPDATE_URL
UPDATE_CHANNEL=$UPDATE_CHANNEL
INFO

# Depends: the whole package set for this CPU, so a package Halcyon adds later is installed by
# the update that needs it. Live-USB-only packages are left out (the installer removes them).
deps="$(cat "$SRC/config/packages.list" "$SRC/config/packages-$ARCH.list" | sed 's/#.*//' | awk 'NF {print $1}' |
  grep -vxE 'live-boot|live-config|live-config-systemd|live-tools|calamares|squashfs-tools' | sort -u | paste -sd, - | sed 's/,/, /g')"
mkdir -p "$R/DEBIAN"
{
  echo "Package: halcyon-desktop"
  echo "Version: $VERSION"
  echo "Architecture: $ARCH"
  echo "Maintainer: Halcyon OS <https://github.com/Caleb-Goodnite/halcyon-releases>"
  echo "Installed-Size: $(du -sk "$R" | cut -f1)"
  echo "Depends: $deps"
  echo "Section: misc"
  echo "Priority: optional"
  echo "Description: Halcyon OS $RELEASE desktop"
  if [ -n "$NOTES" ] && [ -s "$NOTES" ]; then
    sed -e 's/^[[:space:]]*//' -e '/^$/d' -e 's/^/ * /' "$NOTES" | head -n 20
  else
    echo " The Halcyon desktop, apps, themes and artwork."
  fi
} > "$R/DEBIAN/control"
# Files in /etc are settings: an update replaces them unless you edited them yourself.
(cd "$R" && find etc -type f -printf '/%p\n' | sort) > "$R/DEBIAN/conffiles"
install -m755 "$SRC/build/deb/preinst" "$SRC/build/deb/postinst" "$SRC/build/deb/prerm" "$SRC/build/deb/postrm" "$R/DEBIAN/"

mkdir -p "$OUT"
deb="$OUT/halcyon-desktop_${VERSION#*:}_${ARCH}.deb"
dpkg-deb --root-owner-group -Zxz --build "$R" "$deb" >/dev/null
echo "$deb"
