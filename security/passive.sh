#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
umask 077
out=${1:-ci-results/security}
mkdir -p "$out"
out=$(cd "$out" && pwd)
probe="$PWD/security/passive.py"
tool=ghcr.io/zaproxy/zaproxy:stable@sha256:d0fa70b1d435b883ed66ab97f8b50a5406dc75e9fbaeef80a8884293c8f9437c
unset COMPOSE_FILE COMPOSE_ENV_FILES POSTGRES_PASSWORD WILDBURNY_DB_PASSWORD WILDBURNY_JWT_SECRET
CHECK_KEY=$(openssl rand -hex 32)
suffix=$(openssl rand -hex 8)
export CHECK_KEY COMPOSE_PROJECT_NAME="wbpassive$suffix" WILDBURNY_PORT=0
temp=$(mktemp -d)
zap=
cleanup() {
    if [ -n "$zap" ]; then docker stop -t 5 "$zap" >/dev/null || true; fi
    if [ -f "$temp/.env" ]; then
        (cd "$temp" && docker compose down --volumes --rmi local)
    fi
    rm -rf "$temp"
}
trap cleanup EXIT
git rev-parse HEAD > "$out/zap-commit.txt"
git archive HEAD | tar -xf - -C "$temp"
cd "$temp"
./start.sh
app=$(docker compose ps -q app)
test -n "$app"
docker inspect --format '{{.Image}}' "$app" > "$out/zap-app.txt"
zap=$(docker run --rm -d --network "container:$app" -e CHECK_KEY "$tool" sh -ec \
    'exec zap.sh -daemon -host 127.0.0.1 -port 18091 -silent -config api.key="$CHECK_KEY" -config mode=safe')
docker compose exec -T -e CHECK_KEY -e WILDBURNY_EMPTY_TEST_STAND=1 app python - < "$probe" > "$temp/report.json"
cp "$temp/report.json" "$out/zap.json"
