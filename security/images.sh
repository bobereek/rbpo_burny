#!/bin/sh
set -eu
out=${1:-ci-results/security}
mkdir -p "$out"
out=$(cd "$out" && pwd)
docker compose exec -T db postgres --version > "$out/postgres-version.txt"
docker compose exec -T app python --version > "$out/python-version.txt"
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
tool=aquasec/trivy:0.77.0@sha256:6c905f47039ccead7e05e9c452b9a880e02d5a410d7eb6b70fa71fd9f7f54a36
trivy() {
    docker run --rm --user "$(id -u):$(id -g)" -v "$temp:/data" -v "$out:/reports" "$tool" --cache-dir /data/cache "$@"
}
trivy image --download-db-only --no-progress --timeout 8m
trivy --version > "$out/trivy-version.txt"
for service in app db; do
    container=$(docker compose ps -q "$service")
    id=$(docker inspect --format '{{.Image}}' "$container")
    docker image inspect --format '{{.Id}} {{.Os}}/{{.Architecture}}' "$id" > "$out/$service-image.txt"
    docker image save -o "$temp/$service.tar" "$id"
    trivy image --skip-db-update --skip-java-db-update --offline-scan --scanners vuln \
        --no-progress --list-all-pkgs --format json --output "/reports/$service-trivy.json" \
        --input "/data/$service.tar"
    trivy convert --format cyclonedx --output "/reports/$service.cdx.json" "/reports/$service-trivy.json"
done
python "$(dirname "$0")/image_report.py" "$out"
