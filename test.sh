#!/bin/sh
set -eu
cd "$(dirname "$0")"
export POSTGRES_PASSWORD="$(openssl rand -hex 32)"
test -n "$POSTGRES_PASSWORD"
if [ "${GITHUB_ACTIONS:-}" = true ]; then
    printf '::add-mask::%s\n' "$POSTGRES_PASSWORD"
fi
image=$(docker build -q --target server ./docker)
db=$(docker run --rm -d -e POSTGRES_PASSWORD -e POSTGRES_USER=wb_test -e POSTGRES_DB=wb_test \
    --tmpfs /var/lib/postgresql/data:rw -p 127.0.0.1::5432 \
    -e PGDATA=/var/lib/postgresql/data/test "$image")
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
