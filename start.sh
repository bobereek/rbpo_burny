#!/bin/sh
set -eu
cd "$(dirname "$0")"
umask 077
if [ ! -e .env ]; then
    tmp=$(mktemp .env.XXXXXXXX)
    trap 'rm -f "$tmp"' EXIT
    for name in POSTGRES_PASSWORD WILDBURNY_DB_PASSWORD WILDBURNY_JWT_SECRET; do
        value=$(openssl rand -hex 32)
        printf '%s=%s\n' "$name" "$value"
    done > "$tmp"
    ln "$tmp" .env
fi
docker compose up --build -d --wait
