#!/bin/sh
set -eu

ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT_DIR"

if [ ! -f .env ]; then
    echo "Run scripts/init-server-env.sh first." >&2
    exit 1
fi

if [ "$(uname -s)" = "Darwin" ]; then
    if ! command -v colima >/dev/null 2>&1; then
        echo "Install Colima on macOS so hawkBit runs in the same VM as QEMU." >&2
        exit 1
    fi
    export LIMA_HOME="${HOME}/.colima/_lima"
    COLIMA_CPUS=${REMOTE_OTA_COLIMA_CPUS:-4}
    COLIMA_MEMORY=${REMOTE_OTA_COLIMA_MEMORY:-8}
    COLIMA_DISK=${REMOTE_OTA_COLIMA_DISK:-100}
    colima start --cpu "$COLIMA_CPUS" --memory "$COLIMA_MEMORY" --disk "$COLIMA_DISK" --runtime docker
    if ! colima ssh -- docker compose version >/dev/null 2>&1; then
        echo "Docker Compose is unavailable inside the Colima VM." >&2
        exit 1
    fi
    colima ssh -- docker compose --project-directory "$ROOT_DIR" \
        --env-file "$ROOT_DIR/.env" -f "$ROOT_DIR/compose.yaml" config --quiet
    colima ssh -- docker compose --project-directory "$ROOT_DIR" \
        --env-file "$ROOT_DIR/.env" -f "$ROOT_DIR/compose.yaml" up -d --build --quiet-pull
elif docker compose version >/dev/null 2>&1; then
    docker compose config --quiet
    docker compose up -d --build --quiet-pull
else
    echo "Docker Compose is unavailable. Install it or run this project on macOS with Colima." >&2
    exit 1
fi
echo "hawkBit is starting. Open http://localhost:8080/swagger-ui/index.html"
echo "Default administrator name is admin. The generated password is in the private .env file."
