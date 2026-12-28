#!/bin/sh
set -eu
cd "$(dirname "$0")"
out="${1:-../rtl433-cc1101_0.4.0-2_all.deb}"
root="$(mktemp -d)"
chmod 0755 "$root"
trap 'rm -rf "$root"' EXIT HUP INT TERM
mkdir -p "$root/DEBIAN" "$root/usr/bin" "$root/usr/share/doc/rtl433-cc1101"
cat > "$root/DEBIAN/control" <<'EOF'
Package: rtl433-cc1101
Version: 0.4.0-2
Section: hamradio
Priority: optional
Architecture: all
Maintainer: rtl433-cc1101 Contributors
Depends: python3 (>= 3.9), python3-spidev, python3-libgpiod (>= 2.0), rtl-433 (>= 25.02), coreutils, psmisc
Description: Experimental CC1101 receive-only bridge for Cardputer Zero
 Streams OOK pulses and reconstructed FSK IQ to rtl_433, with mixed
 time-shared reception and a WH31L FIFO mode.
EOF
install -m 0755 rtl_433_cc1101 "$root/usr/bin/rtl_433_cc1101"
install -m 0644 README.md "$root/usr/share/doc/rtl433-cc1101/README.md"
install -m 0644 docs/technical.md "$root/usr/share/doc/rtl433-cc1101/technical.md"
install -m 0644 CHANGELOG.md "$root/usr/share/doc/rtl433-cc1101/CHANGELOG.md"
cat > "$root/usr/share/doc/rtl433-cc1101/copyright" <<'EOF'
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: rtl433-cc1101

Files: *
Copyright: 2026 rtl433-cc1101 contributors
License: GPL-2+
 This program is licensed under the GNU General Public License,
 version 2 or (at your option) any later version.
 On Debian systems the full text of the GNU General Public License
 version 2 can be found in /usr/share/common-licenses/GPL-2.
EOF
dpkg-deb --root-owner-group --build "$root" "$out"
