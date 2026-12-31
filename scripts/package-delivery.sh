#!/bin/sh
set -eu

ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
VERSION=${1:-1.0.5}
ARTIFACT_DIR="$ROOT_DIR/build/artifacts/qemux86-64"
WIC_IMAGE="$ARTIFACT_DIR/core-image-minimal-qemux86-64.wic"
RAUC_BUNDLE="$ARTIFACT_DIR/qemu-demo-bundle-qemux86-64-${VERSION}.raucb"

case "$VERSION" in
    ''|*[!A-Za-z0-9._+-]*)
        echo "Usage: scripts/package-delivery.sh VERSION" >&2
        exit 2
        ;;
esac

if [ ! -r "$WIC_IMAGE" ] || [ ! -r "$RAUC_BUNDLE" ]; then
    echo "Build the initial image and requested versioned bundle before packaging." >&2
    echo "Missing one of: $WIC_IMAGE or $RAUC_BUNDLE" >&2
    exit 1
fi

DIST_DIR="$ROOT_DIR/dist"
ARCHIVE="$DIST_DIR/Linux边缘网关远程OTA-${VERSION}.zip"
CHECKSUM="$ARCHIVE.sha256"
if [ -e "$ARCHIVE" ] || [ -e "$CHECKSUM" ]; then
    echo "Refusing to overwrite existing archive or checksum for $ARCHIVE" >&2
    exit 1
fi

mkdir -p "$DIST_DIR"
STAGE="$ROOT_DIR/build/package-stage.$$"
TEMP_ARCHIVE="$ARCHIVE.tmp.$$"
TEMP_CHECKSUM="$CHECKSUM.tmp.$$"
trap 'rm -rf "$STAGE"; rm -f "$TEMP_ARCHIVE" "$TEMP_CHECKSUM"' EXIT HUP INT TERM

PROJECT="$STAGE/Linux边缘网关远程OTA"
mkdir -p "$PROJECT"
for file in README.md LICENSE .env.example .gitignore .dockerignore \
    Dockerfile.hawkbit compose.yaml kas-rauc-qemu.yml; do
    cp "$ROOT_DIR/$file" "$PROJECT/"
done
for directory in docs meta-remote-ota scripts tests; do
    cp -R "$ROOT_DIR/$directory" "$PROJECT/"
done

PACKAGE_ARTIFACT_DIR="$PROJECT/build/artifacts/qemux86-64"
mkdir -p "$PACKAGE_ARTIFACT_DIR"
cp -p "$WIC_IMAGE" "$RAUC_BUNDLE" "$PACKAGE_ARTIFACT_DIR/"

if [ -r "$ARTIFACT_DIR/core-image-minimal-qemux86-64.manifest" ]; then
    cp -p "$ARTIFACT_DIR/core-image-minimal-qemux86-64.manifest" "$PACKAGE_ARTIFACT_DIR/"
fi
for metadata in "$ARTIFACT_DIR"/*.spdx*; do
    if [ -f "$metadata" ]; then
        cp -p "$metadata" "$PACKAGE_ARTIFACT_DIR/"
    fi
done
if [ -d "$ARTIFACT_DIR/licenses" ]; then
    cp -R "$ARTIFACT_DIR/licenses" "$PACKAGE_ARTIFACT_DIR/"
fi
if [ -r "$ARTIFACT_DIR/acceptance-results.md" ]; then
    cp -p "$ARTIFACT_DIR/acceptance-results.md" "$PACKAGE_ARTIFACT_DIR/"
fi

if command -v shasum >/dev/null 2>&1; then
    (cd "$PACKAGE_ARTIFACT_DIR" && shasum -a 256 *.wic *.raucb > SHA256SUMS)
else
    (cd "$PACKAGE_ARTIFACT_DIR" && sha256sum *.wic *.raucb > SHA256SUMS)
fi

find "$PROJECT" -type d -name __pycache__ -prune -exec rm -rf {} +
find "$PROJECT" -type f -name '*.pyc' -delete
SENSITIVE_FILES=$(find "$PROJECT" -type f \( \
    -name '.env' \
    -o \( -name '.env.*' ! -name '.env.example' \) \
    -o -iname '*token*' \
    -o -name '*.pem' \
    -o -name '*.key' \
    -o -name '*.p12' \
    -o -name '*.pfx' \
    -o -name 'id_rsa*' \
    -o -name 'id_ed25519*' \
\) -print)
if [ -n "$SENSITIVE_FILES" ]; then
    echo "Sensitive files found in the staged package:" >&2
    printf '%s\n' "$SENSITIVE_FILES" >&2
    exit 1
fi

python3 - "$STAGE" "$TEMP_ARCHIVE" <<'PY'
from pathlib import Path
import sys
import zipfile

root = Path(sys.argv[1])
destination = Path(sys.argv[2])
with zipfile.ZipFile(destination, "w", allowZip64=True) as archive:
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(root)
        compression = zipfile.ZIP_STORED if path.suffix == ".raucb" else zipfile.ZIP_DEFLATED
        archive.write(path, relative.as_posix(), compress_type=compression, compresslevel=6)
PY

if command -v shasum >/dev/null 2>&1; then
    ARCHIVE_SHA256=$(shasum -a 256 "$TEMP_ARCHIVE" | awk '{print $1}')
else
    ARCHIVE_SHA256=$(sha256sum "$TEMP_ARCHIVE" | awk '{print $1}')
fi
printf '%s  %s\n' "$ARCHIVE_SHA256" "$(basename "$ARCHIVE")" > "$TEMP_CHECKSUM"
mv "$TEMP_ARCHIVE" "$ARCHIVE"
mv "$TEMP_CHECKSUM" "$CHECKSUM"
printf 'Created delivery archive %s\n' "$ARCHIVE"
printf 'SHA-256 %s\n' "$ARCHIVE_SHA256"
du -h "$ARCHIVE"
