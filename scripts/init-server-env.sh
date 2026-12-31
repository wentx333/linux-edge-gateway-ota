#!/bin/sh
set -eu

ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
ENV_FILE=${ROOT_DIR}/.env

if [ -e "$ENV_FILE" ]; then
    echo "Refusing to overwrite existing .env" >&2
    exit 1
fi
if ! command -v openssl >/dev/null 2>&1; then
    echo "openssl is required to generate local passwords." >&2
    exit 1
fi

umask 077
MYSQL_ROOT_PASSWORD=$(openssl rand -hex 24)
HAWKBIT_DB_PASSWORD=$(openssl rand -hex 24)
HAWKBIT_ADMIN_PASSWORD=$(openssl rand -hex 24)

cat > "$ENV_FILE" <<EOF
HAWKBIT_PORT=8080
MYSQL_ROOT_PASSWORD=${MYSQL_ROOT_PASSWORD}
HAWKBIT_DB_PASSWORD=${HAWKBIT_DB_PASSWORD}
HAWKBIT_ADMIN_PASSWORD=${HAWKBIT_ADMIN_PASSWORD}
EOF

chmod 0600 "$ENV_FILE"
echo "Generated local HawkBit credentials in ${ENV_FILE}. Keep this file private."
