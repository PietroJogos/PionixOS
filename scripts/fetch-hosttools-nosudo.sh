#!/usr/bin/env bash
# Pionix OS - install simple host tools without root (Debian/Ubuntu).
# Downloads the .deb from the configured APT mirrors (apt-get download, no
# root needed) and unpacks it into ~/.local/pionix-hosttools/root.
# build.sh puts ~/.local/pionix-hosttools/root/usr/bin first in PATH.
# Suitable for self-contained tools (e.g. cpio); prefer `sudo apt-get install`.
set -euo pipefail

[ $# -gt 0 ] || { echo "usage: $0 <debian-package>..." >&2; exit 2; }
DEST="${HOME}/.local/pionix-hosttools"
mkdir -p "${DEST}/debs" "${DEST}/root"
cd "${DEST}/debs"
for pkg in "$@"; do
	echo "== ${pkg}"
	apt-get download "${pkg}"
done
for deb in "${DEST}"/debs/*.deb; do
	dpkg -x "${deb}" "${DEST}/root"
done
echo "Installed into ${DEST}/root:"
ls "${DEST}/root/usr/bin" 2>/dev/null || true
