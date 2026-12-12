#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
umask 077
out=${1:-ci-results/security}
mkdir -p "$out"
out=$(cd "$out" && pwd)
image=zricethezav/gitleaks:v8.30.1@sha256:c00b6bd0aeb3071cbcb79009cb16a60dd9e0a7c60e2be9ab65d25e6bc8abbb7f
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
test "$(git rev-parse --is-shallow-repository)" = false
mkdir "$tmp/tree" "$tmp/redacted"
git clone -q --no-local --mirror . "$tmp/tree/.git"
git --git-dir="$tmp/tree/.git" config core.bare false
git -C "$tmp/tree" checkout -q --detach "$(git rev-parse HEAD)"
test "$(git -C "$tmp/tree" rev-list --all --count)" = "$(git rev-list --all --count)"
git rev-parse HEAD > "$out/checked-commit.txt"
git rev-list --all --count > "$out/reachable-commits.txt"
git rev-list --all --parents | sort > "$out/history.txt"
scan() {
    kind=$1
    shift
    docker run --rm --network none -e GIT_CONFIG_COUNT=1 -e GIT_CONFIG_KEY_0=safe.directory \
        -e GIT_CONFIG_VALUE_0=/repo -v "$tmp/tree:/repo:ro" -v "$tmp/redacted:/work" \
        "$image" "$kind" --no-banner --no-color --redact=100 --exit-code 0 \
        --report-format json --report-path "/work/$kind.json" "$@" /repo
    python - "$tmp/redacted/$kind.json" "$out/gitleaks-$kind.json" <<'PY'
import json
import sys
from pathlib import Path

signals = json.loads(Path(sys.argv[1]).read_text())
fields = ("RuleID", "File", "StartLine", "EndLine", "Commit", "Fingerprint")
report = [{key: row.get(key) for key in fields} for row in signals]
Path(sys.argv[2]).write_text(json.dumps(report, indent=2) + "\n")
print("Gitleaks signals:", len(report))
PY
}
scan git --log-opts="--all --full-history --diff-merges=first-parent"
scan dir
