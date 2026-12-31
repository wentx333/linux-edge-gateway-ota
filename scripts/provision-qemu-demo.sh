#!/bin/sh
set -eu

ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
TARGET=${1:-}
TOKEN_FILE=${2:-}
case "$TARGET" in
    ''|*[!A-Za-z0-9._-]*)
        echo "Usage: scripts/provision-qemu-demo.sh TARGET_ID [TOKEN_FILE]" >&2
        exit 2
        ;;
esac

if [ -z "$TOKEN_FILE" ]; then
    TOKEN_FILE="build/${TARGET}-token.txt"
fi
case "$TOKEN_FILE" in
    /*) ;;
    *) TOKEN_FILE="$ROOT_DIR/$TOKEN_FILE" ;;
esac
if [ ! -r "$TOKEN_FILE" ]; then
    echo "Create this hawkBit target first with scripts/hawkbit.sh create-target." >&2
    echo "Expected private token file at $TOKEN_FILE" >&2
    exit 1
fi

if [ "$(uname -s)" = "Darwin" ]; then
    if ! command -v colima >/dev/null 2>&1; then
        echo "Install Colima on macOS before provisioning the QEMU demo." >&2
        exit 1
    fi
    export LIMA_HOME="${HOME}/.colima/_lima"
    TARGET_ID_B64=$(printf '%s' "$TARGET" | base64 | tr -d '\n')
    TOKEN_FILE_B64=$(printf '%s' "$TOKEN_FILE" | base64 | tr -d '\n')
    {
        printf "target_id_b64='%s'\n" "$TARGET_ID_B64"
        printf "token_file_b64='%s'\n" "$TOKEN_FILE_B64"
        cat <<'REMOTE_SCRIPT'
        set -eu
        target_id=$(printf '%s' "$target_id_b64" | base64 -d)
        token_file=$(printf '%s' "$token_file_b64" | base64 -d)
        qemu_ssh() {
            ssh -p 2222 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
                -o ConnectTimeout=3 root@127.0.0.1 "$@"
        }

        printf "Waiting for the QEMU SSH forward on port 2222"
        attempt=0
        while ! qemu_ssh true >/dev/null 2>&1; do
            attempt=$((attempt + 1))
            if [ "$attempt" -ge 45 ]; then
                echo
                echo "Could not reach the QEMU target. Start it with scripts/run-qemu.sh first." >&2
                exit 1
            fi
            printf "."
            sleep 2
        done
        echo

        scp -P 2222 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
            "$token_file" root@127.0.0.1:/tmp/qemu-target-token.txt
        provision_status=0
        qemu_ssh "remote-ota-provision --server 10.0.2.2:8080 --target $target_id \
            --token-file /tmp/qemu-target-token.txt --insecure-demo; \
            provision_status=\$?; unlink /tmp/qemu-target-token.txt || true; \
            exit \$provision_status" || provision_status=$?
        exit "$provision_status"
REMOTE_SCRIPT
    } | colima ssh -- bash -lc 'bash -s'
elif [ "$(uname -s)" = "Linux" ]; then
    if ! command -v ssh >/dev/null 2>&1 || ! command -v scp >/dev/null 2>&1; then
        echo "OpenSSH client commands ssh and scp are required." >&2
        exit 1
    fi
    qemu_ssh() {
        ssh -p 2222 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
            -o ConnectTimeout=3 root@127.0.0.1 "$@"
    }
    printf "Waiting for the QEMU SSH forward on port 2222"
    attempt=0
    while ! qemu_ssh true >/dev/null 2>&1; do
        attempt=$((attempt + 1))
        if [ "$attempt" -ge 45 ]; then
            echo
            echo "Could not reach the QEMU target. Start it with scripts/run-qemu.sh first." >&2
            exit 1
        fi
        printf "."
        sleep 2
    done
    echo
    scp -P 2222 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
        "$TOKEN_FILE" root@127.0.0.1:/tmp/qemu-target-token.txt
    provision_status=0
    qemu_ssh "remote-ota-provision --server 10.0.2.2:8080 --target $TARGET \
        --token-file /tmp/qemu-target-token.txt --insecure-demo; \
        provision_status=\$?; unlink /tmp/qemu-target-token.txt || true; \
        exit \$provision_status" || provision_status=$?
    printf "QEMU provisioning SSH exit status %s\n" "$provision_status" >&2
    exit "$provision_status"
else
    echo "Use Linux, or macOS with Colima, for the QEMU demo." >&2
    exit 1
fi
