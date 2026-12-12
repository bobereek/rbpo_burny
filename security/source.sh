#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
out=${1:-ci-results/security}
mkdir -p "$out"
export SEMGREP_SEND_METRICS=off SEMGREP_ENABLE_VERSION_CHECK=0
git rev-parse HEAD > "$out/checked-commit.txt"
bandit --version > "$out/versions.txt"
pip-audit --version >> "$out/versions.txt"
semgrep --version --disable-version-check >> "$out/versions.txt"
bandit -q -r src/wildburny --exit-zero -f json -o "$out/bandit.json"
semgrep scan --metrics=off --disable-version-check --config security/client.yml --strict \
  --json-output "$out/semgrep.json" --quiet src/wildburny/web
for name in requirements requirements-dev; do
    code=0
    pip-audit --strict --no-deps --disable-pip -r "$name.lock" --progress-spinner off \
        --format json -o "$out/$name.json" || code=$?
    python - "$out/$name.json" "$code" <<'PY'
import json
import sys
from pathlib import Path

report = json.loads(Path(sys.argv[1]).read_text())
deps = report["dependencies"]
issues = sum(len(dep["vulns"]) for dep in deps)
if not deps or int(sys.argv[2]) != int(issues > 0) or any("skip_reason" in d for d in deps):
    raise SystemExit("Incomplete dependency check")
print(Path(sys.argv[1]).name, "packages", len(deps), "signals", issues)
PY
done
