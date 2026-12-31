#!/bin/sh
set -eu

ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
if [ ! -f "$ROOT_DIR/.env" ]; then
    echo "Run scripts/init-server-env.sh first." >&2
    exit 1
fi

set -a
. "$ROOT_DIR/.env"
set +a
cd "$ROOT_DIR"
exec python3 "$ROOT_DIR/scripts/hawkbit.py" "$@"
