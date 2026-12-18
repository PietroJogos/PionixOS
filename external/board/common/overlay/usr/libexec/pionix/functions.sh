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
