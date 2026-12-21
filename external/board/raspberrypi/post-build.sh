#!/bin/bash
# Pionix OS - post-build: system identity, inittab, persistent logs, desktop
# integration (icon/bytecode caches, sudo rule, firmware names), permissions.
set -euo pipefail

TARGET_DIR="$1"
BOARD_DIR="$(cd "$(dirname "$0")" && pwd)"
EXT_DIR="${BR2_EXTERNAL_PIONIX_PATH}"
HOST_DIR="${HOST_DIR:-$(cd "${TARGET_DIR}/../host" && pwd)}"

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
VARIANT="Desktop"
VARIANT_ID=desktop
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
PIONIX_DESKTOP="Pionix Desktop ${PIONIX_VERSION}"
EOF

cat > "${TARGET_DIR}/etc/issue" <<EOF

Pionix OS ${PIONIX_VERSION} ${PIONIX_STAGE} (\\l)

EOF
# login message: the version comes from external/pionix.version, like os-release
cat > "${TARGET_DIR}/etc/motd" <<EOF
Pionix OS ${PIONIX_VERSION} ${PIONIX_STAGE} - experimental build, not for production use.
Type 'pionix-help' for commands. Logs: /var/log/pionix/
EOF
echo "pionix" > "${TARGET_DIR}/etc/hostname"

# --- init / terminals ----------------------------------------------------------
install -m 0644 "${BOARD_DIR}/inittab" "${TARGET_DIR}/etc/inittab"

# --- Persistent logs (Buildroot defaults /var/log -> /tmp, i.e. RAM) -------------
if [ -L "${TARGET_DIR}/var/log" ]; then
	rm -f "${TARGET_DIR}/var/log"
fi
mkdir -p "${TARGET_DIR}/var/log/pionix" "${TARGET_DIR}/var/lib/pionix" "${TARGET_DIR}/boot"

# --- Services not needed (saves RAM/CPU) --------------------------------------
rm -f "${TARGET_DIR}/etc/init.d/S50crond"

# --- Remove host-only debugger helpers (they embed build-host paths) -----------
rm -f "${TARGET_DIR}"/usr/lib/*-gdb.py "${TARGET_DIR}"/lib/*-gdb.py

# --- Wi-Fi firmware names expected by brcmfmac for the CYW43455 ----------------
# linux-firmware ships the binary under cypress/; brcmfmac asks for brcm/ names.
FW="${TARGET_DIR}/lib/firmware"
if [ -d "${FW}/cypress" ]; then
	mkdir -p "${FW}/brcm"
	for ext in bin clm_blob; do
		src="${FW}/cypress/cyfmac43455-sdio.${ext}"
		dst="${FW}/brcm/brcmfmac43455-sdio.${ext}"
		if [ -e "${src}" ] && [ ! -e "${dst}" ]; then
			ln -sf "../cypress/cyfmac43455-sdio.${ext}" "${dst}"
		fi
	done
fi

# --- sudo: the desktop user may run only the whitelisted Pionix admin helper ---
if [ -f "${TARGET_DIR}/etc/sudoers" ]; then
	grep -q '^@includedir /etc/sudoers.d' "${TARGET_DIR}/etc/sudoers" ||
		echo '@includedir /etc/sudoers.d' >> "${TARGET_DIR}/etc/sudoers"
	mkdir -p "${TARGET_DIR}/etc/sudoers.d"
	rm -f "${TARGET_DIR:?}/etc/sudoers.d/pionix"
	cat > "${TARGET_DIR}/etc/sudoers.d/pionix" <<'EOF'
# Pionix Desktop: the graphical user may run the Pionix admin helper (power,
# date/time, timezone, CPU governor, boot configuration, keyboard, Wi-Fi
# region) without a password. Nothing else is allowed through sudo.
pionix ALL=(root) NOPASSWD: /usr/libexec/pionix/pionix-admin
EOF
	chmod 0440 "${TARGET_DIR}/etc/sudoers.d/pionix"
fi

# --- Desktop user home --------------------------------------------------------
if grep -q '^pionix:' "${TARGET_DIR}/etc/passwd"; then
	mkdir -p "${TARGET_DIR}/home/pionix"
	chmod 0750 "${TARGET_DIR}/home/pionix"
fi

# --- Pionix cursor theme (generated from original vector shapes) ----------------
if [ -x "${HOST_DIR}/bin/python3" ] && [ -f "${EXT_DIR}/board/common/art/make-cursors.py" ]; then
	"${HOST_DIR}/bin/python3" "${EXT_DIR}/board/common/art/make-cursors.py" \
		"${TARGET_DIR}/usr/share/icons/Pionix"
fi

# --- Pionix app icons also in hicolor (window icons, GTK icon lookups) ----------
mkdir -p "${TARGET_DIR}/usr/share/icons/hicolor/scalable/apps"
for svg in "${TARGET_DIR}"/usr/share/pionix/icons/apps/*.svg; do
	[ -f "${svg}" ] && cp -f "${svg}" "${TARGET_DIR}/usr/share/icons/hicolor/scalable/apps/"
done

# --- Use Pionix launchers instead of foot's own menu entries --------------------
for f in foot.desktop footclient.desktop foot-server.desktop; do
	[ -f "${TARGET_DIR}/usr/share/applications/${f}" ] && rm -f "${TARGET_DIR}/usr/share/applications/${f:?}"
done

# --- Caches: Pionix icon theme, Python bytecode ---------------------------------
if [ -x "${HOST_DIR}/bin/gtk-update-icon-cache" ]; then
	for t in "${TARGET_DIR}"/usr/share/icons/Pionix "${TARGET_DIR}"/usr/share/icons/hicolor; do
		[ -f "${t}/index.theme" ] && "${HOST_DIR}/bin/gtk-update-icon-cache" -q -f -t "${t}"
	done
fi
if [ -d "${TARGET_DIR}/usr/lib/pionix" ] && [ -x "${HOST_DIR}/bin/python3" ]; then
	# -s/-p: record target paths (not build-host paths) in the .pyc files
	"${HOST_DIR}/bin/python3" -m compileall -q -f \
		-s "${TARGET_DIR}" -p / "${TARGET_DIR}/usr/lib/pionix"
fi

# --- Permissions (sources may come from a Windows/NTFS checkout) ---------------
find "${TARGET_DIR}/etc/pionix" "${TARGET_DIR}/etc/profile.d" "${TARGET_DIR}/etc/default" \
	-type f -exec chmod 0644 {} +
find "${TARGET_DIR}/etc/xdg" "${TARGET_DIR}/usr/share/pionix" "${TARGET_DIR}/usr/lib/pionix" \
	"${TARGET_DIR}/usr/share/applications" -type f -exec chmod 0644 {} + 2>/dev/null || true
chmod 0644 "${TARGET_DIR}/etc/motd"
chmod 0644 "${TARGET_DIR}/etc/asound.conf"
find "${TARGET_DIR}/etc/pulse" -type f -exec chmod 0644 {} + 2>/dev/null || true
chmod 0755 "${TARGET_DIR}"/etc/init.d/rcS "${TARGET_DIR}"/etc/init.d/rcK \
	"${TARGET_DIR}"/etc/init.d/S*pionix* \
	"${TARGET_DIR}"/usr/sbin/pionix-*
find "${TARGET_DIR}/usr/bin" -maxdepth 1 -name 'pionix-*' -type f -exec chmod 0755 {} +
find "${TARGET_DIR}/usr/libexec/pionix" -type f ! -name 'functions.sh' ! -name '*.py' \
	-exec chmod 0755 {} +
chmod 0644 "${TARGET_DIR}"/usr/libexec/pionix/functions.sh
chmod 0755 "${TARGET_DIR}/sbin/resolvconf" "${TARGET_DIR}/etc/init.d/S50sshd"
[ -f "${TARGET_DIR}/etc/ssh/sshd_config" ] && chmod 0644 "${TARGET_DIR}/etc/ssh/sshd_config"
# the image must never ship SSH host keys: each device creates its own
rm -f "${TARGET_DIR}"/etc/ssh/ssh_host_*
# root has no usable password: the serial console logs in with "login -f root"
# (no password needed), and with SSH available an empty root password would let
# any SSH user become root with "su". Lock it ("*" never matches a password).
sed -i 's/^root:[^:]*:/root:*:/' "${TARGET_DIR}/etc/shadow"
grep -q '^root:\*:' "${TARGET_DIR}/etc/shadow"
[ -f "${TARGET_DIR}/etc/iwd/main.conf" ] && chmod 0644 "${TARGET_DIR}/etc/iwd/main.conf"
for l in pionix-shutdown pionix-reboot desligar reiniciar; do
	ln -sf pionix-power "${TARGET_DIR}/usr/sbin/${l}"
done

# --- Privacy: Python records the build user's ~/.local as "userbase" in its
# sysconfig snapshot. Python recomputes it at run time, so the build machine's
# value is only a leak of the local user name: replace it with a neutral one.
for f in "${TARGET_DIR}"/usr/lib/python3*/_sysconfig_vars_*.json; do
	[ -f "${f}" ] && sed -i 's|"userbase": "[^"]*"|"userbase": "/home/pionix/.local"|' "${f}"
done

echo "Pionix: post-build done (kernel ${KREL}, ${BUILD_DATE})"
