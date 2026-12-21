#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# =============================================================================
#  Pionix OS - development tests in the emulator, in one command
#
#  Usage: scripts/dev-tests.sh [all|quick|verify|boot|gui|mem] [IMAGE.img]
#    quick   verify + boot (raspi3b, raspi4b)                       ~25 min
#    all     verify + boot + gui + mem 1G                (default)  ~1h30
#    verify  offline checks of the image (needs the Buildroot output)
#    boot    boot test in QEMU raspi3b and raspi4b (real kernel and DTB)
#    gui     desktop, browser, sound, SSH, USB, managers (QEMU virt)
#    mem     RAM measurement, 1 GB (PIONIX_MEM_SIZES="1G 4G" for both)
#
#  Environment: PIONIX_BUILD_DIR (default ~/pionix-build, or
#  /var/tmp/pionix-build when only that one has the build), PIONIX_OUT_DIR (where the
#  image is; default: repository root, then <build>/deliver).
#
#  Nothing is written to physical disks: every test boots a temporary copy of
#  the image file. Logs go to <build>/logs/dev-tests-<date>/; the end of the
#  run prints a summary with the result of each test.
# =============================================================================
set -u

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WHAT="${1:-all}"
IMG="${2:-}"

case "${WHAT}" in
all | quick | verify | boot | gui | mem) ;;
-h | --help | help) sed -n '3,21p' "$0"; exit 0 ;;
*) echo "unknown test '${WHAT}' (all, quick, verify, boot, gui, mem)"; exit 2 ;;
esac

. "${ROOT}/external/pionix.version"
VER="${PIONIX_VERSION}"
STAGE="${PIONIX_STAGE:-Alpha}"

if [ -n "${PIONIX_BUILD_DIR:-}" ]; then
	BUILD="${PIONIX_BUILD_DIR}"
else
	# build.sh's default, unless only /var/tmp/pionix-build has the current
	# target's output (builds moved there when the home disk is small)
	BUILD="${HOME}/pionix-build"
	if [ ! -d "${BUILD}/output/rpi_arm64" ] && [ -d /var/tmp/pionix-build/output/rpi_arm64 ]; then
		BUILD=/var/tmp/pionix-build
	fi
fi
O_DIR="${BUILD}/output/rpi_arm64"
KERNEL="${BUILD}/qemu-kernel/Image"
LOGS="${BUILD}/logs/dev-tests-$(date +%Y%m%d-%H%M%S)"
mkdir -p "${LOGS}"

say() { printf '\033[1;36m[dev-tests]\033[0m %s\n' "$*"; }
RESULTS=()
result() { RESULTS+=("$(printf '%-8s %-7s %s' "$1" "$2" "$3")"); }

wants() { [ "${WHAT}" = all ] || [ "${WHAT}" = "$1" ] || { [ "${WHAT}" = quick ] && { [ "$1" = verify ] || [ "$1" = boot ]; }; }; }

# ---------------------------------------------------------------- image
NAME="PionixOS-${VER}-${STAGE}-ARM64.img"
if [ -z "${IMG}" ]; then
	for d in "${PIONIX_OUT_DIR:-}" "${ROOT}" "${BUILD}/deliver" "${BUILD}/test-image"; do
		[ -n "${d}" ] && [ -f "${d}/${NAME}" ] && { IMG="${d}/${NAME}"; break; }
	done
fi
if [ -z "${IMG}" ]; then
	for d in "${PIONIX_OUT_DIR:-}" "${ROOT}" "${BUILD}/deliver"; do
		if [ -n "${d}" ] && [ -f "${d}/${NAME}.xz" ]; then
			say "Decompressing ${d}/${NAME}.xz to ${BUILD}/test-image/ (the .xz is kept)"
			mkdir -p "${BUILD}/test-image"
			xz -dkc "${d}/${NAME}.xz" > "${BUILD}/test-image/${NAME}" && IMG="${BUILD}/test-image/${NAME}"
			break
		fi
	done
fi
[ -n "${IMG}" ] && [ -f "${IMG}" ] || { echo "No ${NAME}(.xz) found. Build it (./build.sh) or pass the path: $0 ${WHAT} /path/to/image.img"; exit 1; }
say "Image: ${IMG}"
say "Logs:  ${LOGS}"

# ---------------------------------------------------------------- tools
missing=""
for t in python3 qemu-system-aarch64 xz; do command -v "${t}" >/dev/null || missing="${missing} ${t}"; done
[ -z "${missing}" ] || { echo "Missing on this Linux:${missing} (sudo apt-get install -y python3 qemu-system-arm xz-utils)"; exit 1; }

summary_of() { grep -a "SUMMARY" "$1" 2>/dev/null | tail -n 1 | sed 's/^SUMMARY: //'; }

# ---------------------------------------------------------------- verify
if wants verify; then
	if [ -d "${O_DIR}/target" ]; then
		say "verify: offline checks of the image"
		"${ROOT}/scripts/verify-image.sh" "${IMG}" "${O_DIR}" > "${LOGS}/verify.log" 2>&1
		rc=$?
		s="$(summary_of "${LOGS}/verify.log")"
		result verify "$([ ${rc} -eq 0 ] && echo OK || echo FAIL)" "${s:-exit ${rc}} (verify.log)"
	else
		result verify SKIP "needs the Buildroot output ${O_DIR} (run ./build.sh)"
	fi
fi

# ---------------------------------------------------------------- boot
if wants boot; then
	export PIONIX_FDTOVERLAY="${PIONIX_FDTOVERLAY:-${O_DIR}/build/linux-custom/scripts/dtc/fdtoverlay}"
	[ -x "${PIONIX_FDTOVERLAY}" ] || PIONIX_FDTOVERLAY="$(command -v fdtoverlay || true)"
	[ -n "${PIONIX_FDTOVERLAY}" ] || unset PIONIX_FDTOVERLAY
	for m in raspi3b raspi4b; do
		say "boot: QEMU ${m} (two boots, ~10 min)"
		PIONIX_QEMU_MACHINE="${m}" python3 -I "${ROOT}/scripts/qemu-boot-test.py" "${IMG}" "${LOGS}/${m}" \
			> "${LOGS}/${m}-console.txt" 2>&1
		rc=$?
		s="$(summary_of "${LOGS}/${m}-console.txt")"
		result "${m}" "$([ ${rc} -eq 0 ] && echo OK || echo FAIL)" "${s:-exit ${rc}} (${m}-console.txt)"
	done
fi

# ---------------------------------------------------------------- gui / mem
need_kernel() {
	[ -f "${KERNEL}" ] && return 0
	say "Test kernel ${KERNEL} missing: building it (scripts/qemu/build-virt-kernel.sh, 10-30 min)"
	PIONIX_BUILD_DIR="${BUILD}" bash "${ROOT}/scripts/qemu/build-virt-kernel.sh" > "${LOGS}/virt-kernel.log" 2>&1
	[ -f "${KERNEL}" ]
}

if wants gui; then
	if need_kernel; then
		say "gui: desktop, browser (real sites), sound, SSH/SFTP, USB, managers (~45 min)"
		python3 -I "${ROOT}/scripts/qemu/gui-test.py" "${IMG}" "${KERNEL}" "${LOGS}/gui" > "${LOGS}/gui-console.txt" 2>&1
		rc=$?
		s="$(summary_of "${LOGS}/gui-console.txt")"
		result gui "$([ ${rc} -eq 0 ] && echo OK || echo FAIL)" "${s:-exit ${rc}} (gui-results.txt, gui-shots/)"
	else
		result gui FAIL "test kernel could not be built (virt-kernel.log)"
	fi
fi

if wants mem; then
	if need_kernel; then
		for ram in ${PIONIX_MEM_SIZES:-1G}; do
			say "mem: RAM measurement with ${ram} (idle, page, YouTube, after closing; ~20 min)"
			python3 -I "${ROOT}/scripts/qemu/mem-test.py" "${IMG}" "${KERNEL}" "${LOGS}/mem-${ram}" "${ram}" \
				> "${LOGS}/mem-${ram}-console.txt" 2>&1
			rc=$?
			used="$(grep -a 'used (Total-Available)' "${LOGS}/mem-${ram}-console.txt" | sed 's/.*used (Total-Available) \([0-9]*\) MiB.*/\1/' | tr '\n' ' ')"
			result "mem-${ram}" "$([ ${rc} -eq 0 ] && echo OK || echo FAIL)" "MiB in use per point: ${used:-?}(mem-${ram}-summary.txt)"
		done
	else
		result mem FAIL "test kernel could not be built (virt-kernel.log)"
	fi
fi

# ---------------------------------------------------------------- summary
{
	echo "Pionix OS ${VER} ${STAGE} - development tests ($(date -u +%Y-%m-%dT%H:%M:%SZ))"
	echo "image: ${IMG}"
	printf '%s\n' "${RESULTS[@]}"
} | tee "${LOGS}/SUMMARY.txt"
say "Logs in ${LOGS}"
printf '%s\n' "${RESULTS[@]}" | grep -q " FAIL " && exit 1
exit 0
