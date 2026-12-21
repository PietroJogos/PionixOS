#!/bin/bash
# Build the QEMU virt TEST kernel from the Raspberry Pi kernel source used by
# the image (see virt-kernel.fragment). Output: <build>/qemu-kernel/Image
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
BUILD_DIR="${PIONIX_BUILD_DIR:-${HOME}/pionix-build}"
SRC_O="${1:-${BUILD_DIR}/output/rpi_arm64}"
SRC="${SRC_O}/build/linux-custom"
OUT="${BUILD_DIR}/qemu-kernel"
CC_PREFIX="$(ls "${SRC_O}"/host/bin/aarch64-*linux*-gcc | sed -n 1p)"
CC_PREFIX="${CC_PREFIX%gcc}"
[ -f "${SRC}/Makefile" ] || { echo "kernel source not found in ${SRC}" >&2; exit 1; }
export KBUILD_BUILD_USER=pionix KBUILD_BUILD_HOST=pionix-build TZ=UTC
# Host tools (extract-cert, sign-file) link against Buildroot's host OpenSSL
KHOST=(HOSTCFLAGS="-I${SRC_O}/host/include" HOSTLDFLAGS="-L${SRC_O}/host/lib -Wl,-rpath,${SRC_O}/host/lib")
mkdir -p "${OUT}"
rsync -a --delete --exclude '.config' --exclude '*.o' --exclude '*.cmd' --exclude '.tmp*' \
	"${SRC}/" "${OUT}/src/"
# Buildroot builds in-tree: clean the copied source before an O= build
make -C "${OUT}/src" ARCH=arm64 mrproper >/dev/null
make -C "${OUT}/src" O="${OUT}/obj" ARCH=arm64 CROSS_COMPILE="${CC_PREFIX}" defconfig >/dev/null
"${OUT}/src/scripts/kconfig/merge_config.sh" -m -O "${OUT}/obj" "${OUT}/obj/.config" "${HERE}/virt-kernel.fragment" >/dev/null
make -C "${OUT}/src" O="${OUT}/obj" ARCH=arm64 CROSS_COMPILE="${CC_PREFIX}" olddefconfig >/dev/null
for o in DRM_VIRTIO_GPU VIRTIO_BLK VIRTIO_INPUT DEVTMPFS_MOUNT EXT4_FS SERIAL_AMBA_PL011_CONSOLE ZRAM USER_NS SECCOMP_FILTER USB_XHCI_PCI USB_STORAGE SND_USB_AUDIO LRU_GEN ZRAM_BACKEND_ZSTD ZRAM_BACKEND_LZ4; do
	grep -q "^CONFIG_${o}=y" "${OUT}/obj/.config" || { echo "CONFIG_${o} not built in" >&2; exit 1; }
done
make -C "${OUT}/src" O="${OUT}/obj" ARCH=arm64 CROSS_COMPILE="${CC_PREFIX}" "${KHOST[@]}" -j"$(nproc)" Image
cp -f "${OUT}/obj/arch/arm64/boot/Image" "${OUT}/Image"
strings "${OUT}/Image" | sed -n "/Linux version/{p;q}" || true
