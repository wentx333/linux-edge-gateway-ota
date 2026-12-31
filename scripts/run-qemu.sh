#!/bin/sh
set -eu

ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
BOOT_IMAGE="$ROOT_DIR/build/artifacts/qemux86-64/core-image-minimal-qemux86-64.wic"
if [ ! -r "$BOOT_IMAGE" ]; then
    echo "Build the initial image first with scripts/build-image.sh." >&2
    exit 1
fi

if [ "$(uname -s)" = "Darwin" ] && command -v colima >/dev/null 2>&1; then
    export LIMA_HOME="${HOME}/.colima/_lima"
    if colima ssh -- sh -lc 'ss -ltn | grep -qE "[:.]2222[[:space:]]"' >/dev/null 2>&1; then
        echo "SSH port 2222 is already in use inside Colima. Stop the other QEMU instance first." >&2
        exit 1
    fi
elif [ "$(uname -s)" = "Linux" ] && command -v ss >/dev/null 2>&1; then
    if ss -ltn | grep -qE '[:.]2222[[:space:]]'; then
        echo "SSH port 2222 is already in use. Stop the other QEMU instance first." >&2
        exit 1
    fi
fi

RUNTIME_DIR="$ROOT_DIR/build/runtime/$(date +%Y%m%d%H%M%S)-$$"
mkdir -p "$RUNTIME_DIR"
RUNTIME_IMAGE="$RUNTIME_DIR/core-image-minimal-qemux86-64.wic"
cp "$BOOT_IMAGE" "$RUNTIME_IMAGE"

QEMU_CPU_OVERRIDE=
case "$(uname -m)" in
    arm64|aarch64)
        # On Apple Silicon, Colima runs QEMU under an ARM Linux VM. The
        # qemux86-64 machine is therefore TCG-emulated, and Yocto's default
        # IvyBridge CPU requests features that this TCG host cannot provide.
        QEMU_CPU_OVERRIDE="qemuparams='-cpu max -smp 1'"
        ;;
esac

exec "$ROOT_DIR/scripts/yocto-build.sh" shell kas-rauc-qemu.yml \
    -c "runqemu '$RUNTIME_IMAGE' qemux86-64 nographic ovmf slirp $QEMU_CPU_OVERRIDE"
