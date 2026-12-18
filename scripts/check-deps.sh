#!/usr/bin/env bash
# Pionix OS - host dependency check (Debian/Ubuntu/WSL2 build hosts)
set -uo pipefail

BUILD_DIR="${PIONIX_BUILD_DIR:-${HOME}/pionix-build}"
MIN_FREE_GB=20
missing=()
fail=0

# command -> Debian package
declare -A PKG=(
	[gcc]=build-essential [g++]=build-essential [make]=make [patch]=patch
	[perl]=perl [python3]=python3 [rsync]=rsync [cpio]=cpio [unzip]=unzip
	[bc]=bc [wget]=wget [file]=file [tar]=tar [which]=debianutils
	[sed]=sed [bzip2]=bzip2 [gzip]=gzip [xz]=xz-utils [git]=git
	[sha256sum]=coreutils [sfdisk]=fdisk [mcopy]=mtools [mdir]=mtools
	[e2fsck]=e2fsprogs [debugfs]=e2fsprogs [dumpe2fs]=e2fsprogs
)
# optional (only for ./build.sh qemu-test)
declare -A OPT=( [qemu-system-aarch64]=qemu-system-arm )

printf '%-22s %s\n' "tool" "status"
for c in "${!PKG[@]}"; do
	if p=$(command -v "$c" 2>/dev/null) || p=$(ls /sbin/"$c" /usr/sbin/"$c" 2>/dev/null | head -n1); [ -n "${p:-}" ]; then
		printf '%-22s ok (%s)\n' "$c" "$p"
	else
		printf '%-22s MISSING (package %s)\n' "$c" "${PKG[$c]}"
		missing+=("${PKG[$c]}")
		fail=1
	fi
	p=""
done | sort
for c in "${!OPT[@]}"; do
	command -v "$c" >/dev/null 2>&1 && printf '%-22s ok (optional)\n' "$c" \
		|| printf '%-22s missing (optional, package %s)\n' "$c" "${OPT[$c]}"
done

# The loop above runs in a subshell (pipe): recompute the missing list here.
missing=()
for c in "${!PKG[@]}"; do
	command -v "$c" >/dev/null 2>&1 || [ -x "/sbin/$c" ] || [ -x "/usr/sbin/$c" ] || missing+=("${PKG[$c]}")
done

if ! printf '#include <ncurses.h>\n' | gcc -E - >/dev/null 2>&1; then
	echo "note: ncurses headers missing (only needed for './build.sh menuconfig'; package libncurses-dev)"
fi

mkdir -p "${BUILD_DIR}"
free_kb=$(df -Pk "${BUILD_DIR}" | awk 'NR==2 {print $4}')
free_gb=$(( free_kb / 1024 / 1024 ))
if [ "${free_gb}" -lt "${MIN_FREE_GB}" ]; then
	echo "disk: only ${free_gb} GiB free in ${BUILD_DIR} (need >= ${MIN_FREE_GB} GiB)"
	fail=1
else
	echo "disk: ${free_gb} GiB free in ${BUILD_DIR}"
fi
case "${BUILD_DIR}" in
/mnt/[a-z]/*) echo "warning: ${BUILD_DIR} is on a Windows drive (drvfs); builds there are slow and may fail. Use a Linux path." ;;
esac
echo "cpus: $(nproc)  ram: $(awk '/MemTotal/ {printf "%.1f GiB", $2/1048576}' /proc/meminfo)"

if [ ${#missing[@]} -gt 0 ]; then
	uniq_pkgs=$(printf '%s\n' "${missing[@]}" | sort -u | tr '\n' ' ')
	echo
	echo "Missing packages. Install with:"
	echo "  sudo apt-get install -y ${uniq_pkgs}"
	echo "Without sudo (user-local copy of simple tools such as cpio):"
	echo "  ./scripts/fetch-hosttools-nosudo.sh ${uniq_pkgs}"
	exit 1
fi
[ "${fail}" -eq 0 ] || exit 1
echo "All required host dependencies are present."
