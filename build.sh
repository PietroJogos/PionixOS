#!/usr/bin/env bash
# =============================================================================
#  Pionix OS - automated build system
#  Builds the Pionix OS SD card image with Buildroot (pinned LTS release).
#
#  Usage: ./build.sh [command] [options]
#
#  Commands:
#    all          check + fetch + configure + build + package + verify (default)
#    check        verify host dependencies only
#    fetch        download/verify the pinned Buildroot tree
#    configure    apply the Pionix defconfig
#    build        compile toolchain setup, kernel, rootfs and image
#    package      copy/compress the image and write SHA256SUMS.txt
#    verify       inspect the produced image (partitions, files, filesystems)
#    qemu-test    boot the image in QEMU (raspi3b) and run automated checks
#    legal-info   collect licenses and source manifests of all components
#    menuconfig   open Buildroot menuconfig for the selected target
#    br ARGS...   run a raw Buildroot make target (e.g. br linux-rebuild)
#    clean        remove the build output of the selected target
#
#  Options / environment:
#    --target NAME         build target (default: rpi_arm64)
#    PIONIX_BUILD_DIR      work directory (default: $HOME/pionix-build)
#    PIONIX_OUT_DIR        where final artifacts go (default: repository root)
#
#  This script never writes to physical disks: it only produces image files.
# =============================================================================
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=external/pionix.version
. "${ROOT_DIR}/external/pionix.version"

BR_VERSION="2026.02.3"                                   # Buildroot LTS
BR_COMMIT="679b9ead7620bbf193620d1ebf56f53c1764d37a"
BR_GIT_URL="https://gitlab.com/buildroot.org/buildroot.git"

TARGET="rpi_arm64"
BUILD_DIR="${PIONIX_BUILD_DIR:-${HOME}/pionix-build}"
OUT_DIR="${PIONIX_OUT_DIR:-${ROOT_DIR}}"
CMD="all"
BR_ARGS=()

while [ $# -gt 0 ]; do
	case "$1" in
	--target) TARGET="$2"; shift 2 ;;
	--target=*) TARGET="${1#*=}"; shift ;;
	-h | --help) sed -n '2,29p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
	-*) echo "Unknown option: $1" >&2; exit 2 ;;
	*) CMD="$1"; shift; [ "${CMD}" = br ] && { BR_ARGS=("$@"); break; } ;;
	esac
done

DEFCONFIG="pionix_${TARGET}_defconfig"
BR_DIR="${BUILD_DIR}/buildroot-${BR_VERSION}"
EXT_STAGE="${BUILD_DIR}/external"
O_DIR="${BUILD_DIR}/output/${TARGET}"
LOG_DIR="${BUILD_DIR}/logs"
STAMP="$(date -u +%Y%m%d-%H%M%S)"
IMG_NAME="PionixOS-${PIONIX_VERSION}-${PIONIX_STAGE}-${PIONIX_ARCH_LABEL}.img"

export PIONIX_BUILDROOT_VERSION="${BR_VERSION}"
# Do not embed the local user name / machine name in the kernel version string
export KBUILD_BUILD_USER="pionix" KBUILD_BUILD_HOST="pionix-build"
export TZ=UTC

mkdir -p "${LOG_DIR}"

log()  { printf '\033[1;36m[pionix]\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[pionix] WARNING:\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[1;31m[pionix] ERROR:\033[0m %s\n' "$*" >&2; exit 1; }
trap 'die "command failed at line ${LINENO}: ${BASH_COMMAND}"' ERR

# Buildroot refuses a PATH with spaces/relative entries; WSL appends Windows
# paths such as "/mnt/c/Program Files/...". Keep only clean absolute entries.
sanitize_path() {
	local p new="" IFS=:
	local extra="${HOME}/.local/pionix-hosttools/root/usr/bin"
	[ -d "${extra}" ] && new="${extra}"
	for p in ${PATH}; do
		case "${p}" in
		"" | . | *" "* | /mnt/[a-z]/*) continue ;;
		/*) new="${new:+${new}:}${p}" ;;
		esac
	done
	export PATH="${new}"
	unset LD_LIBRARY_PATH PERL_MM_OPT || true
}

cmd_check() {
	log "Checking host dependencies"
	"${ROOT_DIR}/scripts/check-deps.sh"
}

cmd_fetch() {
	if [ ! -d "${BR_DIR}/.git" ]; then
		log "Fetching Buildroot ${BR_VERSION}"
		git clone --quiet --depth 1 --branch "${BR_VERSION}" "${BR_GIT_URL}" "${BR_DIR}"
	fi
	local head
	head="$(git -C "${BR_DIR}" rev-parse HEAD)"
	[ "${head}" = "${BR_COMMIT}" ] || die "Buildroot commit mismatch: ${head} (expected ${BR_COMMIT})"
	log "Buildroot ${BR_VERSION} verified at ${BR_COMMIT}"
}

# Copy the external tree to a native Linux filesystem with sane permissions
# (the repository may live on NTFS/drvfs where every file looks executable).
stage_external() {
	log "Staging external tree -> ${EXT_STAGE}"
	if grep -rlI $'\r' "${ROOT_DIR}/external" >/dev/null 2>&1; then
		grep -rlI $'\r' "${ROOT_DIR}/external" >&2
		die "CRLF line endings found in the files above (use LF; see .gitattributes)"
	fi
	mkdir -p "${EXT_STAGE}"
	rsync -a --delete --chmod=D755,F644 "${ROOT_DIR}/external/" "${EXT_STAGE}/"
	find "${EXT_STAGE}" -name '*.sh' -exec chmod 0755 {} +
	find "${EXT_STAGE}/board/common/overlay/etc/init.d" \
		"${EXT_STAGE}/board/common/overlay/usr/sbin" \
		"${EXT_STAGE}/board/common/overlay/usr/bin" \
		"${EXT_STAGE}/board/common/overlay/usr/libexec/pionix" \
		-type f ! -name 'functions.sh' ! -name '*.py' -exec chmod 0755 {} +
	chmod 0644 "${EXT_STAGE}/board/common/overlay/usr/libexec/pionix/functions.sh"
}

br_make() {
	make -C "${BR_DIR}" O="${O_DIR}" BR2_EXTERNAL="${EXT_STAGE}" "$@"
}

cmd_configure() {
	stage_external
	log "Configuring ${DEFCONFIG}"
	br_make "${DEFCONFIG}"
}

cmd_build() {
	stage_external
	[ -f "${O_DIR}/.config" ] || br_make "${DEFCONFIG}"
	local blog="${LOG_DIR}/build-${TARGET}-${STAMP}.log"
	log "Building (log: ${blog}) - first build takes 30-90 min"
	local t0=${SECONDS}
	# WebKitGTK needs up to ~3.7 GB of RAM per compile job (measured: WebCore
	# unified sources, GCC 14): build it alone, with the parallelism limited by
	# the host memory (PIONIX_WEBKIT_JOBS overrides), then the rest at full speed.
	if grep -q '^BR2_PACKAGE_WEBKITGTK=y' "${O_DIR}/.config" && [ ! -e "${O_DIR}/build/webkitgtk-"*/.stamp_target_installed ]; then
		local mem_gb wk_jobs
		mem_gb=$(awk '/^MemTotal:/ { m = $2 } /^SwapTotal:/ { s = $2 } END { print int((m + s / 2) / 1048576) }' /proc/meminfo)
		wk_jobs=${PIONIX_WEBKIT_JOBS:-$(( mem_gb / 4 ))}; [ "${wk_jobs}" -ge 1 ] || wk_jobs=1
		[ "${wk_jobs}" -le "$(nproc)" ] || wk_jobs=$(nproc)
		log "Building the WebKitGTK dependencies, then WebKitGTK with ${wk_jobs} jobs (${mem_gb} GB RAM)"
		br_make webkitgtk-depends 2>&1 | tee "${blog}"
		br_make webkitgtk BR2_JLEVEL="${wk_jobs}" 2>&1 | tee -a "${blog}"
	fi
	br_make 2>&1 | tee -a "${blog}"
	log "Build finished in $(( (SECONDS - t0) / 60 )) min $(( (SECONDS - t0) % 60 )) s"
	[ -f "${O_DIR}/images/sdcard.img" ] || die "sdcard.img was not produced"
}

cmd_package() {
	local src="${O_DIR}/images/sdcard.img"
	[ -f "${src}" ] || die "no image at ${src}; run ./build.sh build"
	mkdir -p "${OUT_DIR}"
	log "Packaging ${IMG_NAME}"
	cp -f "${src}" "${OUT_DIR}/${IMG_NAME}"
	rm -f "${OUT_DIR}/${IMG_NAME}.xz"
	xz -T0 -6 -k -f "${OUT_DIR}/${IMG_NAME}"
	( cd "${OUT_DIR}" && sha256sum "${IMG_NAME}" "${IMG_NAME}.xz" > SHA256SUMS.txt )
	cat "${OUT_DIR}/SHA256SUMS.txt"
	write_build_info
}

write_build_info() {
	local info="${LOG_DIR}/build-info-${TARGET}.txt" tcgcc tcver=""
	tcgcc="$(ls "${O_DIR}"/host/bin/aarch64-*linux*-gcc 2>/dev/null | sed -n 1p || true)"
	[ -n "${tcgcc}" ] && tcver="$("${tcgcc}" --version 2>/dev/null | sed -n 1p || true)"
	{
		echo "Pionix OS ${PIONIX_VERSION} ${PIONIX_STAGE} - build information"
		echo "date_utc: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
		echo "target: ${TARGET} (${DEFCONFIG})"
		echo "buildroot: ${BR_VERSION} ${BR_COMMIT}"
		echo "kernel_release: $(ls "${O_DIR}/target/lib/modules" 2>/dev/null | sed -n 1p)"
		echo "toolchain: ${tcver:-unknown} (${tcgcc##*/})"
		echo "host: $(uname -srm); $(. /etc/os-release && echo "${PRETTY_NAME}")"
		echo "host_gcc: $(gcc --version | sed -n 1p)"
		echo "image: ${IMG_NAME} $(stat -c %s "${OUT_DIR}/${IMG_NAME}") bytes"
		echo "image_xz: ${IMG_NAME}.xz $(stat -c %s "${OUT_DIR}/${IMG_NAME}.xz") bytes"
	} > "${info}"
	log "Build info: ${info}"
}

cmd_verify() {
	local img="${OUT_DIR}/${IMG_NAME}"
	[ -f "${img}" ] || img="${O_DIR}/images/sdcard.img"
	"${ROOT_DIR}/scripts/verify-image.sh" "${img}" "${O_DIR}" 2>&1 | tee "${LOG_DIR}/verify-${TARGET}-${STAMP}.log"
}

cmd_qemu_test() {
	local img="${OUT_DIR}/${IMG_NAME}"
	[ -f "${img}" ] || die "no image at ${img}; run ./build.sh first"
	export PIONIX_FDTOVERLAY="${PIONIX_FDTOVERLAY:-${O_DIR}/build/linux-custom/scripts/dtc/fdtoverlay}"
	[ -x "${PIONIX_FDTOVERLAY}" ] || unset PIONIX_FDTOVERLAY
	python3 -I "${ROOT_DIR}/scripts/qemu-boot-test.py" "${img}" "${LOG_DIR}/qemu-${TARGET}-${STAMP}"
}

cmd_legal_info() {
	stage_external
	br_make legal-info
	local L="${O_DIR}/legal-info" src_tar
	src_tar="${OUT_DIR}/PionixOS-${PIONIX_VERSION}-${PIONIX_STAGE}-all-sources.tar"
	log "Legal info: ${L}"

	# Repository copy: manifest + license texts (buildroot.config is NOT copied:
	# it contains absolute paths of the build machine).
	rm -rf "${ROOT_DIR}/legal/licenses"
	mkdir -p "${ROOT_DIR}/legal"
	cp -f "${L}/manifest.csv" "${ROOT_DIR}/legal/manifest.csv"
	cp -rf "${L}/licenses" "${ROOT_DIR}/legal/licenses"
	cp -f "${L}"/licenses/rpi-firmware-*/boot/LICENCE.broadcom "${ROOT_DIR}/legal/LICENCE.broadcom"

	# Corresponding source for the GPL/LGPL components in the image. The Pi GPU
	# firmware, the Wi-Fi/Bluetooth firmware blobs and the prebuilt toolchain
	# archive are binaries, so they are excluded (see THIRD_PARTY_NOTICES.md for
	# their upstream sources).
	log "Writing ${src_tar}"
	tar -C "${L}" -cf "${src_tar}" --owner=0 --group=0 --numeric-owner \
		--exclude='sources/rpi-firmware-*' --exclude='sources/toolchain-external-*' \
		--exclude='sources/linux-firmware-*' --exclude='sources/brcmfmac_sdio-firmware-rpi-*' \
		manifest.csv licenses sources
	tar -C "${ROOT_DIR}" -rf "${src_tar}" --owner=0 --group=0 --numeric-owner \
		--exclude='__pycache__' --exclude='*.pyc' \
		--transform 's#^#pionix-tree/#' build.sh external scripts
	( cd "${OUT_DIR}" && sha256sum "$(basename "${src_tar}")" > "$(basename "${src_tar}").sha256" )
	log "Sources archive: ${src_tar} ($(du -h "${src_tar}" | cut -f1))"
}

sanitize_path
case "${CMD}" in
all)
	cmd_check; cmd_fetch; cmd_configure; cmd_build; cmd_package; cmd_verify
	log "Done: ${OUT_DIR}/${IMG_NAME}"
	log "Optional emulator test: ./build.sh qemu-test"
	;;
check) cmd_check ;;
fetch) cmd_fetch ;;
configure) cmd_fetch; cmd_configure ;;
build) cmd_fetch; cmd_build ;;
package) cmd_package ;;
verify) cmd_verify ;;
qemu-test) cmd_qemu_test ;;
legal-info) cmd_fetch; cmd_legal_info ;;
menuconfig) stage_external; br_make menuconfig
	warn "menuconfig changes live in ${O_DIR}/.config; run 'make savedefconfig' to keep them" ;;
br) stage_external; br_make "${BR_ARGS[@]}" ;;
clean) rm -rf "${O_DIR}"; log "Removed ${O_DIR}" ;;
*) die "unknown command '${CMD}' (see ./build.sh --help)" ;;
esac
