#!/usr/bin/env bash
# Pionix OS - offline image verification (no root, no loop devices, no disks)
# Usage: scripts/verify-image.sh <image.img> [buildroot-output-dir]
set -uo pipefail

IMG="${1:?usage: $0 <image.img> [buildroot-output-dir]}"
O_DIR="${2:-}"
PASS=0
FAIL=0
pass() { echo "PASS  $*"; PASS=$((PASS + 1)); }
fail() { echo "FAIL  $*"; FAIL=$((FAIL + 1)); }
info() { echo "      $*"; }
chk() { local d="$1"; shift; if "$@" >/dev/null 2>&1; then pass "$d"; else fail "$d"; fi; }

[ -f "${IMG}" ] || { echo "no such image: ${IMG}"; exit 2; }
TMP="$(mktemp -d)"
trap 'rm -rf "${TMP}"' EXIT
HOSTBIN="${O_DIR:+${O_DIR}/host/bin}"
HOSTSBIN="${O_DIR:+${O_DIR}/host/sbin}"

echo "== Image: ${IMG}"
size=$(stat -c %s "${IMG}")
info "size: ${size} bytes ($((size / 1048576)) MiB)"
[ "${size}" -lt 60000000000 ] && pass "image fits a 64 GB microSD card" || fail "image too large for a 64 GB card"
[ $((size % 512)) -eq 0 ] && pass "image size is a whole number of 512-byte sectors" || fail "image size not sector aligned"

echo "== Partition table"
dump="$(sfdisk -d "${IMG}" 2>/dev/null)"
echo "${dump}" | sed 's/^/      /'
echo "${dump}" | grep -q '^label: dos' && pass "MBR (dos) partition table" || fail "partition table is not MBR"
nparts=$(echo "${dump}" | grep -c 'start=')
[ "${nparts}" -eq 2 ] && pass "exactly 2 partitions" || fail "expected 2 partitions, found ${nparts}"
p() { echo "${dump}" | grep "${IMG}$1 " | sed -n "s/.*$2= *\([^,]*\).*/\1/p"; }
p1s=$(p 1 start); p1n=$(p 1 size); p1t=$(p 1 type)
p2s=$(p 2 start); p2n=$(p 2 size); p2t=$(p 2 type)
[ "${p1t}" = "c" ] && pass "p1 type 0x0C (FAT32 LBA)" || fail "p1 type is '${p1t}'"
echo "${dump}" | grep "${IMG}1 " | grep -q bootable && pass "p1 marked bootable" || fail "p1 not bootable"
[ "${p2t}" = "83" ] && pass "p2 type 0x83 (Linux)" || fail "p2 type is '${p2t}'"
[ $((p1s % 2048)) -eq 0 ] && [ $((p2s % 2048)) -eq 0 ] && pass "partitions aligned to 1 MiB" || fail "partitions not 1 MiB aligned"
[ $(( (p2s + p2n) * 512 )) -le "${size}" ] && pass "p2 ends inside the image" || fail "p2 exceeds image"

dd if="${IMG}" of="${TMP}/boot.vfat" bs=4M iflag=skip_bytes,count_bytes skip=$((p1s * 512)) count=$((p1n * 512)) status=none
dd if="${IMG}" of="${TMP}/root.ext4" bs=4M iflag=skip_bytes,count_bytes skip=$((p2s * 512)) count=$((p2n * 512)) status=none

echo "== Boot partition (FAT32)"
ftype="$(file -s "${TMP}/boot.vfat")"
info "${ftype#*: }"
echo "${ftype}" | grep -q 'FAT (32 bit)' && pass "boot filesystem is FAT32" || fail "boot filesystem is not FAT32"
echo "${ftype}" | grep -q 'PIONIXBOOT' && pass "boot volume label PIONIXBOOT" || fail "boot label missing"
if [ -x "${HOSTSBIN}/fsck.fat" ]; then
	chk "fsck.fat: boot filesystem consistent" "${HOSTSBIN}/fsck.fat" -n "${TMP}/boot.vfat"
fi
export MTOOLS_SKIP_CHECK=1
mdir -i "${TMP}/boot.vfat" -/ -b :: > "${TMP}/bootfiles" 2>/dev/null
info "$(grep -vc '/$' "${TMP}/bootfiles") entries"
for f in bootcode.bin start.elf fixup.dat config.txt cmdline.txt Image \
	bcm2710-rpi-3-b-plus.dtb bcm2710-rpi-3-b.dtb overlays/miniuart-bt.dtbo; do
	grep -qx "::/${f}" "${TMP}/bootfiles" && pass "boot file present: ${f}" || fail "boot file missing: ${f}"
done
mtype -i "${TMP}/boot.vfat" ::config.txt > "${TMP}/config.txt" 2>/dev/null
mtype -i "${TMP}/boot.vfat" ::cmdline.txt > "${TMP}/cmdline.txt" 2>/dev/null
grep -qx 'arm_64bit=1' "${TMP}/config.txt" && pass "config.txt: arm_64bit=1" || fail "config.txt: arm_64bit=1 missing"
grep -qx 'kernel=Image' "${TMP}/config.txt" && pass "config.txt: kernel=Image" || fail "config.txt: kernel=Image missing"
grep -qx 'hdmi_force_hotplug=1' "${TMP}/config.txt" && pass "config.txt: HDMI forced on" || fail "config.txt: hdmi_force_hotplug missing"
info "cmdline.txt: $(cat "${TMP}/cmdline.txt")"
grep -q 'root=/dev/mmcblk0p2' "${TMP}/cmdline.txt" && pass "cmdline: root=/dev/mmcblk0p2" || fail "cmdline: root= wrong"
grep -q 'console=tty1' "${TMP}/cmdline.txt" && pass "cmdline: HDMI console (tty1)" || fail "cmdline: no tty1 console"
[ "$(wc -l < "${TMP}/cmdline.txt")" -le 1 ] && pass "cmdline.txt is a single line" || fail "cmdline.txt has several lines"
mcopy -i "${TMP}/boot.vfat" ::Image "${TMP}/Image" 2>/dev/null
ktype="$(file -b "${TMP}/Image")"
info "kernel: ${ktype}"
echo "${ktype}" | grep -q 'ARM64 boot executable' && pass "kernel Image is ARM64" || fail "kernel Image is not ARM64"
kver="$(strings "${TMP}/Image" | grep -m1 '^Linux version ')"
info "${kver}"
echo "${kver}" | grep -q -- '-pionix' && pass "kernel release carries -pionix" || fail "kernel version string lacks -pionix"
mcopy -i "${TMP}/boot.vfat" ::bcm2710-rpi-3-b-plus.dtb "${TMP}/bp.dtb" 2>/dev/null
[ "$(head -c4 "${TMP}/bp.dtb" | od -An -tx1 | tr -d ' ')" = "d00dfeed" ] && pass "3B+ device tree blob valid (magic)" || fail "3B+ DTB invalid"
if [ -x "${HOSTBIN}/dtc" ]; then
	"${HOSTBIN}/dtc" -I dtb -O dts "${TMP}/bp.dtb" 2>/dev/null | grep -m1 'model = ' | sed 's/^\s*/      dtb /'
fi

echo "== Root partition (EXT4)"
e2fsck -fn "${TMP}/root.ext4" > "${TMP}/fsck.txt" 2>&1 && pass "e2fsck: root filesystem clean" || { fail "e2fsck reported problems"; sed 's/^/      /' "${TMP}/fsck.txt"; }
hdr="$(dumpe2fs -h "${TMP}/root.ext4" 2>/dev/null)"
echo "${hdr}" | grep -E '^(Filesystem volume name|Block count|Block size|Filesystem features)' | sed 's/^/      /'
echo "${hdr}" | grep -q 'volume name:.*pionix-root' && pass "root label pionix-root" || fail "root label missing"
echo "${hdr}" | grep -q 'features:.*extent' && pass "EXT4 extents enabled" || fail "not an EXT4 (no extents)"
echo "${hdr}" | grep -Eq 'features:.*(resize_inode|meta_bg)' && pass "online growth supported (resize_inode/meta_bg)" || fail "no resize_inode: online expansion limited"

dbg() { debugfs -R "$1" "${TMP}/root.ext4" 2>/dev/null; }
exists() { dbg "stat $1" | grep -q '^Inode:'; }
mode_of() { dbg "stat $1" | sed -n 's/.*Mode: *\([0-7]*\).*/\1/p' | head -n1; }

dbg "cat /usr/lib/os-release" > "${TMP}/os-release"
sed 's/^/      /' "${TMP}/os-release"
grep -q '^NAME="Pionix OS"' "${TMP}/os-release" && pass "os-release identifies Pionix OS" || fail "os-release is not Pionix"
grep -q 'VERSION="0.0.1 Alpha"' "${TMP}/os-release" && pass "os-release version 0.0.1 Alpha" || fail "os-release version wrong"
[ "$(dbg 'cat /etc/hostname')" = "pionix" ] && pass "hostname pionix" || fail "hostname not pionix"
dbg "cat /etc/inittab" > "${TMP}/inittab"
grep -q '^tty1::respawn:.*getty' "${TMP}/inittab" && pass "inittab: terminal on tty1 (HDMI)" || fail "inittab: no tty1 getty"
grep -q '^ttyAMA0::respawn:.*getty' "${TMP}/inittab" && pass "inittab: terminal on ttyAMA0 (serial)" || fail "inittab: no serial getty"

for f in /bin/busybox /sbin/init /sbin/poweroff /sbin/reboot /sbin/getty /bin/login \
	/etc/init.d/rcS /etc/init.d/S00pionix-early /etc/init.d/S11pionix-bootpart \
	/etc/init.d/S12pionix-expand /etc/init.d/S20pionix-keymap /etc/init.d/S98pionix-bootdiag \
	/etc/init.d/S99pionix-banner /usr/sbin/pionix-info /usr/sbin/pionix-diag \
	/usr/sbin/pionix-power /usr/sbin/pionix-keymap /usr/sbin/pionix-help \
	/usr/libexec/pionix/autologin /etc/init.d/S10mdev /etc/init.d/S01syslogd; do
	exists "$f" && pass "present: $f" || fail "missing: $f"
done
for f in /etc/init.d/rcS /etc/init.d/S12pionix-expand /etc/init.d/S99pionix-banner \
	/usr/sbin/pionix-diag /usr/sbin/pionix-power /usr/libexec/pionix/autologin; do
	m="$(mode_of "$f")"
	[ "${m}" = "0755" ] || [ "${m}" = "100755" ] && pass "mode 0755: $f" || fail "mode ${m:-?} (expected 0755): $f"
done
[ "$(mode_of /etc/inittab)" = "0644" ] || [ "$(mode_of /etc/inittab)" = "100644" ] && pass "mode 0644: /etc/inittab" || fail "/etc/inittab mode $(mode_of /etc/inittab)"
dbg "stat /var/log" | grep -q 'Type: directory' && pass "/var/log is persistent (directory on EXT4)" || fail "/var/log is not a real directory"
for alt in "/sbin/resize2fs /usr/sbin/resize2fs" "/sbin/sfdisk /usr/sbin/sfdisk" "/sbin/partx /usr/sbin/partx /usr/bin/partx" "/usr/bin/loadkeys /bin/loadkeys"; do
	found=""
	for f in ${alt}; do exists "$f" && found="$f" && break; done
	[ -n "${found}" ] && pass "present: ${found}" || fail "missing one of: ${alt}"
done
dbg "ls -p /lib/modules" | tr '/' '\n' | grep -m1 -- '-pionix' > "${TMP}/krel" || true
[ -s "${TMP}/krel" ] && pass "kernel modules installed: /lib/modules/$(cat "${TMP}/krel")" || fail "no /lib/modules/*-pionix"
km=$(dbg "ls -p /usr/share/keymaps/i386/qwerty" | tr '/' '\n' | grep -c 'br-abnt2')
[ "${km}" -gt 0 ] && pass "keymap br-abnt2 available" || fail "keymap br-abnt2 missing"
dbg "dump /bin/busybox ${TMP}/busybox"
btype="$(file -b "${TMP}/busybox")"
info "busybox: ${btype}"
echo "${btype}" | grep -q 'ARM aarch64' && pass "userland is ARM aarch64 (64-bit)" || fail "busybox is not aarch64"

if [ -n "${O_DIR}" ] && [ -f "${O_DIR}/build/linux-custom/.config" ]; then
	echo "== Kernel configuration"
	kc="${O_DIR}/build/linux-custom/.config"
	for o in CONFIG_LOCALVERSION=\"-pionix\" CONFIG_USB_DWCOTG=y CONFIG_USB_HID=y CONFIG_HID_GENERIC=y \
		CONFIG_FB_BCM2708=y CONFIG_FRAMEBUFFER_CONSOLE=y CONFIG_VT_CONSOLE=y CONFIG_VFAT_FS=y \
		CONFIG_EXT4_FS=y CONFIG_COMPAT=y CONFIG_ARM64_4K_PAGES=y CONFIG_IKCONFIG_PROC=y; do
		grep -qx "${o}" "${kc}" && pass "kernel ${o}" || fail "kernel ${o} not set ($(grep "^${o%%=*}=" "${kc}" || echo unset))"
	done
	grep -qx '# CONFIG_DEVPORT is not set' "${kc}" && pass "kernel CONFIG_DEVPORT disabled (no /dev/port on ARM64)" || fail "kernel CONFIG_DEVPORT still enabled"
fi

echo
echo "SUMMARY: ${PASS} passed, ${FAIL} failed"
[ "${FAIL}" -eq 0 ]
