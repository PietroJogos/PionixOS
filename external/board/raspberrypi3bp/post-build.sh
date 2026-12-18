#!/bin/bash
# Pionix OS - post-build: system identity, inittab, persistent logs, permissions
set -euo pipefail

TARGET_DIR="$1"
BOARD_DIR="$(cd "$(dirname "$0")" && pwd)"
EXT_DIR="${BR2_EXTERNAL_PIONIX_PATH}"

# shellcheck source=/dev/null
. "${EXT_DIR}/pionix.version"

KREL="$(ls "${TARGET_DIR}/lib/modules" 2>/dev/null | head -n1 || true)"
BUILD_DATE="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
# Exported by build.sh; Buildroot itself also exports BR2_VERSION_FULL to scripts
BR_VER="${PIONIX_BUILDROOT_VERSION:-${BR2_VERSION_FULL:-unknown}}"

# --- Identity -----------------------------------------------------------------
cat > "${TARGET_DIR}/usr/lib/os-release" <<EOF
NAME="Pionix OS"
ID=pionix
VERSION="${PIONIX_VERSION} ${PIONIX_STAGE}"
VERSION_ID=${PIONIX_VERSION}
PRETTY_NAME="Pionix OS ${PIONIX_VERSION} ${PIONIX_STAGE}"
VARIANT="Console"
VARIANT_ID=console
BUILD_ID=${BUILD_DATE}
HOME_URL="https://github.com/PietroJogos/PionixOS"
EOF
ln -sf ../usr/lib/os-release "${TARGET_DIR}/etc/os-release"

cat > "${TARGET_DIR}/etc/pionix-release" <<EOF
PIONIX_NAME="Pionix OS"
PIONIX_VERSION="${PIONIX_VERSION}"
PIONIX_STAGE="${PIONIX_STAGE}"
PIONIX_ARCH="${PIONIX_ARCH_LABEL}"
PIONIX_TARGET_HW="${PIONIX_TARGET_HW}"
PIONIX_KERNEL="${KREL}"
PIONIX_BUILD_DATE="${BUILD_DATE}"
PIONIX_BUILDROOT="${BR_VER}"
EOF

cat > "${TARGET_DIR}/etc/issue" <<EOF

Pionix OS ${PIONIX_VERSION} ${PIONIX_STAGE} (\\l)

EOF
echo "pionix" > "${TARGET_DIR}/etc/hostname"

# --- init / terminals ----------------------------------------------------------
install -m 0644 "${BOARD_DIR}/inittab" "${TARGET_DIR}/etc/inittab"

# --- Persistent logs (Buildroot defaults /var/log -> /tmp, i.e. RAM) -------------
if [ -L "${TARGET_DIR}/var/log" ]; then
	rm -f "${TARGET_DIR}/var/log"
fi
mkdir -p "${TARGET_DIR}/var/log/pionix" "${TARGET_DIR}/var/lib/pionix" "${TARGET_DIR}/boot"

# --- Services not needed in a console-only alpha (saves RAM/CPU) -------------
rm -f "${TARGET_DIR}/etc/init.d/S50crond"

# --- Remove host-only debugger helpers (they embed build-host paths) -----------
rm -f "${TARGET_DIR}"/usr/lib/*-gdb.py "${TARGET_DIR}"/lib/*-gdb.py

# --- Permissions (sources may come from a Windows/NTFS checkout) ---------------
find "${TARGET_DIR}/etc/pionix" "${TARGET_DIR}/etc/profile.d" "${TARGET_DIR}/etc/default" \
	-type f -exec chmod 0644 {} +
chmod 0644 "${TARGET_DIR}/etc/motd"
chmod 0755 "${TARGET_DIR}"/etc/init.d/rcS "${TARGET_DIR}"/etc/init.d/rcK \
	"${TARGET_DIR}"/etc/init.d/S*pionix* "${TARGET_DIR}"/etc/init.d/S10mdev \
	"${TARGET_DIR}"/usr/sbin/pionix-* \
	"${TARGET_DIR}"/usr/libexec/pionix/autologin
chmod 0644 "${TARGET_DIR}"/usr/libexec/pionix/functions.sh
for l in pionix-shutdown pionix-reboot desligar reiniciar; do
	ln -sf pionix-power "${TARGET_DIR}/usr/sbin/${l}"
done

echo "Pionix: post-build done (kernel ${KREL}, ${BUILD_DATE})"
