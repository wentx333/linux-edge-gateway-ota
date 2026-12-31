#!/bin/sh
set -eu

ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
VERSION=${1:-}

case "$VERSION" in
    ''|*[!A-Za-z0-9._+-]*)
        echo "Usage: scripts/build-bundle.sh VERSION" >&2
        echo "Version may contain letters, digits, dot, underscore, plus and hyphen." >&2
        exit 2
        ;;
esac

mkdir -p "$ROOT_DIR/build"
cat > "$ROOT_DIR/build/ota-version.yml" <<EOF
header:
  version: 14

local_conf_header:
  ota-release: |
    OTA_BUNDLE_VERSION = "$VERSION"
EOF

"$ROOT_DIR/scripts/yocto-build.sh" build \
    "kas-rauc-qemu.yml:build/ota-version.yml" \
    --target qemu-demo-bundle

ARTIFACT_DIR="$ROOT_DIR/build/artifacts/qemux86-64"
VERSIONED_BUNDLE="$ARTIFACT_DIR/qemu-demo-bundle-qemux86-64-${VERSION}.raucb"
cp -f "$ARTIFACT_DIR/qemu-demo-bundle-qemux86-64.raucb" "$VERSIONED_BUNDLE"
printf 'Built signed bundle for version %s at %s\n' "$VERSION" "$VERSIONED_BUNDLE"
