import json
import os
import sys
import time
from http.client import HTTPConnection
from secrets import token_hex
from urllib.parse import urlsplit

from wildburny.database import create_database_engine
from wildburny.seed import ACCOUNTS, seed

ORIGIN = "http://127.0.0.1:8000"
PROXY = ("127.0.0.1", 18091)
coverage = []


def zap(method):
    conn = HTTPConnection(*PROXY, timeout=10)
    try:
        conn.request("GET", "/JSON/" + method, headers={"X-ZAP-API-Key": os.environ["CHECK_KEY"]})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"ZAP {method} returned {response.status}")
        return json.load(response)
    finally:
        conn.close()


def main():
    if os.getenv("WILDBURNY_EMPTY_TEST_STAND") != "1":
        raise SystemExit("An isolated test stack is required")
    for _ in range(90):
        try:
            version = zap("core/view/version/")["version"]
            break
        except OSError:
            time.sleep(1)
    else:
        raise RuntimeError("Passive proxy was not ready")
    zap("core/action/setMode/?mode=safe")
    if zap("core/view/mode/")["mode"] != "safe":
        raise RuntimeError("Safe mode required")

    passwords = {role: token_hex(24) for role, _, _ in ACCOUNTS}
    engine = create_database_engine()
    try:
        seed(engine, passwords)
    finally:
        engine.dispose()

    tokens = {}

    def visit(path, role="public", body=None, expected=200):
        method = "POST" if body is not None else "GET"
        headers = {"Host": "127.0.0.1:8000", "Connection": "close"}
        if role in tokens:
            headers["Authorization"] = "Bearer " + tokens[role]
        if body is not None:
            headers["Content-Type"] = "application/json"
        conn = HTTPConnection(*PROXY, timeout=15)
        try:
            conn.request(
                method, ORIGIN + path, json.dumps(body) if body is not None else None, headers
            )
            response = conn.getresponse()
            data = response.read()
            if response.status != expected:
                raise RuntimeError(
                    f"{role} {method} {path}: expected {expected}, got {response.status}"
                )
            coverage.append({"role": role, "method": method, "path": path, "status": expected})
            if path.startswith("/api/"):
                assert response.getheader("Cache-Control") == "no-store"
                return json.loads(data)
        finally:
            conn.close()

    for path in ("/", "/health", "/assets/app.js", "/assets/ui.css"):
        visit(path)
    visit("/api/me", expected=401)
    for role, password in passwords.items():
        login = visit("/api/login", role, body={"username": role, "password": password})
        tokens[role] = login["access_token"]
        assert visit("/api/me", role)["role"] == role

    collection = "/api/requests"
    for title, decision in (("Paper", "reject"), ("Screen", "approve")):
        fields = {
            "title": title,
            "description": "Meeting room",
            "quantity": 1,
            "amount_kopecks": 1500,
            "justification": "Presentation",
        }
        item = visit(collection, "employee", fields, 201)
        path = collection + "/" + item["id"]
        assert item in visit(collection, "employee")
        assert item in visit(collection, "manager")
        assert item not in visit(collection, "buyer")
        assert visit(path, "manager")["status"] == "SUBMITTED"
        if decision == "reject":
            visit(path + "/reject", "manager", {"reason": "In stock"})
            assert visit(path, "employee")["status"] == "REJECTED"
            assert len(visit(path + "/history", "employee")) == 2
        else:
            approved = visit(path + "/approve", "manager", {})
            assert approved in visit(collection, "buyer")
            visit(path + "/order", "buyer", {"order_number": "TEST-100"})
            visit(path + "/complete", "buyer", {})
            assert len(visit(path + "/history", "buyer")) == 4
            assert visit(path, "employee")["status"] == "COMPLETED"
    idle = 0
    for _ in range(90):
        time.sleep(1)
        idle = idle + 1 if int(zap("pscan/view/recordsToScan/")["recordsToScan"]) == 0 else 0
        if idle >= 3:
            break
    else:
        raise RuntimeError("Passive analysis not finished")
    total = int(zap("core/view/numberOfMessages/")["numberOfMessages"])
    if total < len(coverage):
        raise RuntimeError("Incomplete HTTP history")
    alerts = []
    for row in zap("core/view/alerts/")["alerts"]:
        fields = {k: row[k] for k in ("pluginId", "alert", "risk", "confidence", "method")}
        fields["path"] = urlsplit(row["url"]).path
        alerts.append(fields)
    print(f"ZAP {version} safe, requests {len(coverage)}, alerts {len(alerts)}", file=sys.stderr)
    print(
        json.dumps(
            {
                "zap": version,
                "mode": "safe",
                "messages": total,
                "coverage": coverage,
                "alerts": alerts,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
