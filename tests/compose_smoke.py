import json
import os
from secrets import token_hex
from urllib.request import Request, urlopen

from sqlalchemy import text

from wildburny.database import create_database_engine
from wildburny.seed import ACCOUNTS, seed


def api(path, body=None, token=None):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = Request("http://127.0.0.1:8000/api" + path, data=data, headers=headers)
    with urlopen(request, timeout=10) as response:
        return json.load(response)


def main():
    if os.getenv("WILDBURNY_EMPTY_TEST_STAND") != "1":
        raise SystemExit("Требуется пустой тестовый стенд.")
    if os.getuid() == 0:
        raise SystemExit("API запущен от root.")
    credentials = {role: token_hex(24) for role, _, _ in ACCOUNTS}
    engine = create_database_engine()
    try:
        with engine.connect() as conn:
            assert conn.scalar(text("SHOW is_superuser")) == "off"
        seed(engine, credentials)
    finally:
        engine.dispose()
    tokens = {
        role: api("/login", {"username": role, "password": password})["access_token"]
        for role, password in credentials.items()
    }
    content = {
        "title": "Экран",
        "description": "Для переговорной",
        "quantity": 1,
        "amount_kopecks": 220000,
        "justification": "Презентации",
    }
    item = api("/requests", content, tokens["employee"])
    path = "/requests/" + item["id"]
    assert item["status"] == "SUBMITTED"
    assert api("/requests", token=tokens["buyer"]) == []
    assert api(path + "/approve", {}, tokens["manager"])["status"] == "APPROVED"
    order = api(path + "/order", {"order_number": "CI-1"}, tokens["buyer"])
    assert order["status"] == "ORDERED"
    assert api(path + "/complete", {}, tokens["buyer"])["status"] == "COMPLETED"
    events = api(path + "/history", token=tokens["employee"])
    assert [event["action"] for event in events] == ["SUBMIT", "APPROVE", "PLACE_ORDER", "COMPLETE"]
    print("Non-root API, restricted PostgreSQL role and purchase history OK")


if __name__ == "__main__":
    main()
