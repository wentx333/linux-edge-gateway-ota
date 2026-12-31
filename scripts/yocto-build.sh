#!/bin/sh
set -eu

ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT_DIR"

copy_delivery_metadata() {
    deploy_root=$1
    image_dir=$2
    artifact_dir=$3

    for license_dir in "$deploy_root"/licenses/*/core-image-minimal*; do
        if [ -d "$license_dir" ]; then
            mkdir -p "$artifact_dir/licenses"
            cp -R "$license_dir" "$artifact_dir/licenses/"
        fi
    done
    for sbom in "$image_dir"/core-image-minimal*.spdx*; do
        if [ -f "$sbom" ]; then
            cp -p "$sbom" "$artifact_dir/"
        fi
    done
}

copy_initial_image() {
    deploy_dir=$1
    artifact_dir=$2
    stable_image="$artifact_dir/core-image-minimal-qemux86-64.wic"

    for image in \
        "$deploy_dir/core-image-minimal-qemux86-64.rootfs.wic" \
        "$deploy_dir/core-image-minimal-qemux86-64.wic" \
        "$deploy_dir"/core-image-minimal-qemux86-64*.wic; do
        if [ -f "$image" ]; then
            cp -f "$image" "$stable_image"
            return 0
        fi
    done

    echo "No qemux86-64 core-image-minimal WIC image was found in $deploy_dir." >&2
    return 1
}

if [ "$#" -lt 1 ]; then
    echo "Usage: scripts/yocto-build.sh KAS_COMMAND [ARGUMENT ...]" >&2
    exit 2
fi

if [ "$(uname -s)" = "Linux" ]; then
    command -v kas >/dev/null 2>&1 || {
        echo "kas is required. Install it in this Linux environment first." >&2
        exit 1
    }
    if [ "$#" -lt 2 ]; then
        echo "A KAS command and configuration file are required." >&2
        exit 2
    fi
    KAS_COMMAND=$1
    KAS_CONFIG=$2
    shift 2
    kas "$KAS_COMMAND" "$KAS_CONFIG" "$@"

    if [ "$KAS_COMMAND" = "build" ]; then
        deploy_dir="$ROOT_DIR/build/tmp/deploy/images/qemux86-64"
        artifact_dir="$ROOT_DIR/build/artifacts/qemux86-64"
        mkdir -p "$artifact_dir"
        bundle="$deploy_dir/qemu-demo-bundle-qemux86-64.raucb"
        if [ -f "$bundle" ]; then
            cp -f "$bundle" "$artifact_dir/"
        fi
        if [ "$#" -eq 0 ]; then
            copy_initial_image "$deploy_dir" "$artifact_dir"
        fi
        copy_delivery_metadata "$ROOT_DIR/build/tmp/deploy" "$deploy_dir" "$artifact_dir"
    fi
    exit 0
fi

if [ "$(uname -s)" != "Darwin" ] || ! command -v colima >/dev/null 2>&1; then
    echo "Use Linux, or install Colima on macOS to build this Yocto project." >&2
    exit 1
fi

# The desktop build environment may export LIMA_HOME for a separate VM. Point
# Colima explicitly at its own managed VM state directory.
export LIMA_HOME="${HOME}/.colima/_lima"
COLIMA_CPUS=${REMOTE_OTA_COLIMA_CPUS:-4}
COLIMA_MEMORY=${REMOTE_OTA_COLIMA_MEMORY:-8}
COLIMA_DISK=${REMOTE_OTA_COLIMA_DISK:-100}
colima start --cpu "$COLIMA_CPUS" --memory "$COLIMA_MEMORY" --disk "$COLIMA_DISK" --runtime docker

if [ "$#" -lt 2 ]; then
    echo "A KAS command and configuration file are required." >&2
    exit 2
fi

mkdir -p "$ROOT_DIR/build"
cat > "$ROOT_DIR/build/colima-tmp.yml" <<'EOF'
header:
  version: 14

local_conf_header:
  colima-native-tmp: |
    TMPDIR = "/mnt/lima-colima/remote-ota-build/tmp"
    SSTATE_DIR = "/mnt/lima-colima/remote-ota-build/sstate-cache"
    # Prefer stable HTTP/1.1 Git transfers on networks that interrupt large
    # HTTP/2 streams. Keep shallow history for pinned recipe revisions.
    FETCHCMD_git = "git -c http.version=HTTP/1.1 -c gc.autoDetach=false -c core.pager=cat -c safe.bareRepository=all"
    BB_GIT_SHALLOW = "1"
    BB_GIT_SHALLOW_DEPTH = "1"
    BB_GENERATE_SHALLOW_TARBALLS = "1"
EOF

KAS_COMMAND=$1
KAS_CONFIG=$2
shift 2
KAS_CONFIG=${KAS_CONFIG}:build/colima-tmp.yml

colima ssh -- bash -lc '
    set -eu
    PROJECT_DIR=$1
    shift
    KAS_COMMAND=$1
    KAS_CONFIG=$2
    shift 2

    copy_delivery_metadata() {
        deploy_root=$1
        image_dir=$2
        artifact_dir=$3

        for license_dir in "$deploy_root"/licenses/*/core-image-minimal*; do
            if [ -d "$license_dir" ]; then
                mkdir -p "$artifact_dir/licenses"
                cp -R "$license_dir" "$artifact_dir/licenses/"
            fi
        done
        for sbom in "$image_dir"/core-image-minimal*.spdx*; do
            if [ -f "$sbom" ]; then
                cp -p "$sbom" "$artifact_dir/"
            fi
        done
    }

    copy_initial_image() {
        deploy_dir=$1
        artifact_dir=$2
        stable_image="$artifact_dir/core-image-minimal-qemux86-64.wic"

        for image in \
            "$deploy_dir/core-image-minimal-qemux86-64.rootfs.wic" \
            "$deploy_dir/core-image-minimal-qemux86-64.wic" \
            "$deploy_dir"/core-image-minimal-qemux86-64*.wic; do
            if [ -f "$image" ]; then
                cp -f "$image" "$stable_image"
                return 0
            fi
        done

        echo "No qemux86-64 core-image-minimal WIC image was found in $deploy_dir." >&2
        return 1
    }

    if [ ! -f "$HOME/.cache/remote-ota/yocto-deps-v1" ]; then
        sudo apt-get update
        sudo DEBIAN_FRONTEND=noninteractive apt-get install -y \
            build-essential chrpath cpio debianutils diffstat file gawk gcc git \
            iputils-ping libacl1 liblz4-tool locales make python3 python3-git \
            python3-jinja2 python3-pexpect python3-pip python3-subunit python3-venv \
            socat texinfo unzip wget xz-utils zstd qemu-system-x86 ovmf
        sudo locale-gen en_US.UTF-8
        mkdir -p "$HOME/.cache/remote-ota"
        touch "$HOME/.cache/remote-ota/yocto-deps-v1"
    fi

    if [ ! -x "$HOME/.venvs/kas/bin/kas" ]; then
        python3 -m venv "$HOME/.venvs/kas"
        "$HOME/.venvs/kas/bin/pip" install --upgrade pip "kas==5.5"
    fi
    if ! "$HOME/.venvs/kas/bin/kas" --version 2>/dev/null | grep -q "^kas 5\\.5 "; then
        "$HOME/.venvs/kas/bin/pip" install --upgrade "kas==5.5"
    fi

    if [ ! -d /mnt/lima-colima/remote-ota-build ]; then
        sudo mkdir -p /mnt/lima-colima/remote-ota-build
        sudo chown "$(id -u):$(id -g)" /mnt/lima-colima/remote-ota-build
    fi

    cd "$PROJECT_DIR"
    export LANG=en_US.UTF-8

    apparmor_userns_setting=/proc/sys/kernel/apparmor_restrict_unprivileged_userns
    restore_apparmor_userns=0
    if [ -r "$apparmor_userns_setting" ] && [ "$(cat "$apparmor_userns_setting")" = 1 ]; then
        sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0
        restore_apparmor_userns=1
    fi
    restore_userns_setting() {
        if [ "$restore_apparmor_userns" -eq 1 ]; then
            sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=1 >/dev/null
        fi
    }
    trap restore_userns_setting EXIT HUP INT TERM

    "$HOME/.venvs/kas/bin/kas" "$KAS_COMMAND" "$KAS_CONFIG" "$@"

    if [ "$KAS_COMMAND" = build ]; then
        deploy_dir=/mnt/lima-colima/remote-ota-build/tmp/deploy/images/qemux86-64
        artifact_dir="$PROJECT_DIR/build/artifacts/qemux86-64"
        mkdir -p "$artifact_dir"
        bundle="$deploy_dir/qemu-demo-bundle-qemux86-64.raucb"
        if [ -f "$bundle" ]; then
            cp -f "$bundle" "$artifact_dir/"
        fi

        # A bundle-only build also refreshes its image dependency. Keep the
        # first boot image stable so it still boots the earlier demo version.
        if [ "$#" -eq 0 ]; then
            copy_initial_image "$deploy_dir" "$artifact_dir"
        fi
        copy_delivery_metadata /mnt/lima-colima/remote-ota-build/tmp/deploy \
            "$deploy_dir" "$artifact_dir"
    fi
' sh "$ROOT_DIR" "$KAS_COMMAND" "$KAS_CONFIG" "$@"
