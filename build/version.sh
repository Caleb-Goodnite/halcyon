#!/bin/sh
# Prints the halcyon-desktop package version for this checkout:  1:<build>+<release>
#   e.g. 1:142+1.0 = build 142 (commits on this branch) of Halcyon 1.0 (config/version)
# apt compares the build number first, so every merge is an update.
# HALCYON_DEB_VERSION overrides it (build.sh works it out on the Mac, where git is).
cd "$(dirname "$0")/.." || exit 1
if [ -n "${HALCYON_DEB_VERSION:-}" ]; then echo "$HALCYON_DEB_VERSION"; exit 0; fi
n="$(git -c safe.directory='*' rev-list --count HEAD 2>/dev/null)"
echo "1:${n:-0}+$(cat config/version)"
