#!/bin/sh
# Build the second-stage payloads used by oneclick_flash.py.
set -eu

here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/.." && pwd)
if [ -n "${MW315R_TOOLCHAIN:-}" ]; then
    tools="$MW315R_TOOLCHAIN"
elif [ -d "$repo/ecos-repo/tools/mipsisa32-elf/bin" ]; then
    tools="$repo/ecos-repo/tools/mipsisa32-elf/bin"
elif [ -d "$repo/../mt7628-ecos-repeater/tools/mipsisa32-elf/bin" ]; then
    tools="$repo/../mt7628-ecos-repeater/tools/mipsisa32-elf/bin"
else
    echo "Set MW315R_TOOLCHAIN to a mipsisa32-elf bin directory (from the eCos repository)" >&2
    exit 1
fi
cc="$tools/mipsisa32-elf-gcc"
ld="$tools/mipsisa32-elf-ld"
objcopy="$tools/mipsisa32-elf-objcopy"

work="${TMPDIR:-/tmp}/mw315r-stage2-build-$$"
trap 'rm -rf "$work"' EXIT
mkdir -p "$work"

cflags="-EL -march=mips32 -mips16 -msoft-float -mabi=32 -O2 -G0 \
 -mno-abicalls -fno-pic -ffreestanding -fno-builtin -nostdlib"

build_one() {
    tag=$1
    extra=$2
    out=$3
    "$cc" $cflags $extra -c "$here/exploit_stage2.c" -o "$work/$tag.o"
    "$ld" -EL -T "$here/stage2.ld" -o "$work/$tag.elf" "$work/$tag.o"
    "$objcopy" -O binary "$work/$tag.elf" "$work/$tag.raw"
    python3 - "$work/$tag.raw" "$here/$out" <<'PY'
import sys
raw = open(sys.argv[1], 'rb').read()
open(sys.argv[2], 'wb').write(b'\x00' * 0x1c + raw)
PY
    size=$(wc -c < "$here/$out")
    echo "$out: $size bytes (raw $((size - 28)) bytes)"
}

build_one backup "" s2_backup.bin
build_one flash "-DSTAGE2_FLASH" s2_flash.bin
build_one flash1m "-DSTAGE2_FLASH -DSTAGE2_LAYOUT_1M" s2_flash_1m.bin
