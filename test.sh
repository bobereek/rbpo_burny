#!/bin/sh
set -eu
cd "$(dirname "$0")"
export POSTGRES_PASSWORD="$(openssl rand -hex 32)"
test -n "$POSTGRES_PASSWORD"
if [ "${GITHUB_ACTIONS:-}" = true ]; then
    printf '::add-mask::%s\n' "$POSTGRES_PASSWORD"
fi
db=$(docker run --rm -d -e POSTGRES_PASSWORD -e POSTGRES_USER=wb_test -e POSTGRES_DB=wb_test \
    --tmpfs /var/lib/postgresql/data:rw -p 127.0.0.1::5432 \
    postgres:17-alpine@sha256:69bacad2d537e24ac7f3e54cf875c3f0c2e8a985a40db3f63d27ab777748cd67)
trap 'docker stop "$db" >/dev/null' EXIT
trap 'exit 1' INT TERM
attempt=0
until docker exec "$db" pg_isready -q -h 127.0.0.1 -U wb_test -d wb_test; do
    attempt=$((attempt + 1))
    if [ "$attempt" -ge 60 ]; then
        echo 'PostgreSQL не отвечает' >&2
        exit 1
    fi
    sleep 1
done
port=$(docker port "$db" 5432/tcp | cut -d: -f2)
export WILDBURNY_TEST_DATABASE_URL="postgresql+psycopg://wb_test:$POSTGRES_PASSWORD@127.0.0.1:$port/wb_test"
unset POSTGRES_PASSWORD WILDBURNY_DATABASE_URL WILDBURNY_JWT_SECRET
python -m pytest "$@"
