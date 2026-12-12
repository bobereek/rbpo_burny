import json
import sys
from pathlib import Path


def summarize(root, service):
    report = json.loads((root / f"{service}-trivy.json").read_text())
    sbom = json.loads((root / f"{service}.cdx.json").read_text())
    image = (root / f"{service}-image.txt").read_text().strip()
    packages = {p["Name"] for target in report["Results"] for p in target.get("Packages", [])}
    components = {component["name"] for component in sbom["components"]}
    required = "wildburny" if service == "app" else "musl"
    if sbom["bomFormat"] != "CycloneDX" or required not in packages & components:
        raise ValueError(f"Incomplete {service} inventory")
    items = {
        (
            issue["Severity"],
            issue["VulnerabilityID"],
            issue["PkgName"],
            issue["InstalledVersion"],
            issue.get("FixedVersion", ""),
            issue.get("Status", ""),
        )
        for target in report["Results"]
        for issue in target.get("Vulnerabilities", [])
    }
    print(service, image, "components", len(sbom["components"]), "signals", len(items))
    for item in sorted(items):
        print(service, *item)
    keys = ("severity", "id", "package", "version", "fix", "status")
    return {
        "image": image,
        "os": report["Metadata"]["OS"],
        "components": len(sbom["components"]),
        "signals": [dict(zip(keys, row, strict=True)) for row in sorted(items)],
    }


if __name__ == "__main__":
    root = Path(sys.argv[1])
    summary = {service: summarize(root, service) for service in ("app", "db")}
    (root / "image-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
