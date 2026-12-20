# Pionix OS - shared shell helpers (sourced by init scripts and tools)
# shellcheck shell=sh

PIONIX_LOG_DIR=/var/log/pionix
PIONIX_LIB_DIR=/var/lib/pionix
PIONIX_BOOT_LOG="${PIONIX_LOG_DIR}/boot.log"

[ -r /etc/pionix-release ] && . /etc/pionix-release

pionix_uptime() {
	cut -d' ' -f1 /proc/uptime 2>/dev/null || echo "?"
}

# pionix_log <message> : append a timestamped line to the boot log
pionix_log() {
	mkdir -p "${PIONIX_LOG_DIR}" 2>/dev/null
	printf '[%8ss] %s\n' "$(pionix_uptime)" "$*" >> "${PIONIX_BOOT_LOG}" 2>/dev/null
}

pionix_bootcount() {
	cat "${PIONIX_LIB_DIR}/bootcount" 2>/dev/null || echo 0
}

pionix_board_model() {
	if [ -r /proc/device-tree/model ]; then
		tr -d '\000' < /proc/device-tree/model
	else
		sed -n 's/^Model[[:space:]]*:[[:space:]]*//p' /proc/cpuinfo | head -n1
	fi
}

pionix_arch_label() {
	case "$(uname -m)" in
	aarch64|arm64) echo "ARM64" ;;
	armv7*|armv6*) echo "ARM32" ;;
	x86_64) echo "x64" ;;
	i?86) echo "x86" ;;
	*) uname -m ;;
	esac
}

# --- Boot device discovery -----------------------------------------------------
# The image boots from the SD card on the Pi 3 (mmcblk0), the SD card on the
# Pi 4 (mmcblk0 or mmcblk1 depending on the kernel) or a USB drive on the Pi 4
# (sda). Nothing is hard-coded: the disk is the one holding the root filesystem.

# pionix_root_part : kernel name of the partition mounted on / (e.g. mmcblk0p2)
pionix_root_part() {
	majmin=$(awk '$5 == "/" { m = $3 } END { print m }' /proc/self/mountinfo 2>/dev/null)
	[ -n "${majmin}" ] || return 1
	p=$(readlink -f "/sys/dev/block/${majmin}" 2>/dev/null) || return 1
	[ -f "${p}/partition" ] || return 1
	basename "${p}"
}

# pionix_disk_of PART : disk holding partition PART (mmcblk0p2 -> mmcblk0)
pionix_disk_of() {
	p=$(readlink -f "/sys/class/block/$1" 2>/dev/null) || return 1
	[ -f "${p}/partition" ] || return 1
	basename "$(dirname "${p}")"
}

# pionix_part_of DISK N : kernel name of partition number N of DISK, if any
pionix_part_of() {
	for p in /sys/block/"$1"/"$1"*; do
		[ "$(cat "${p}/partition" 2>/dev/null)" = "$2" ] && { basename "${p}"; return 0; }
	done
	return 1
}

# pionix_boot_part : FAT boot partition (partition 1 of the root disk)
pionix_boot_part() {
	r=$(pionix_root_part) && d=$(pionix_disk_of "${r}") && pionix_part_of "${d}" 1
}
