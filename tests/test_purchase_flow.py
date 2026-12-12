from datetime import UTC, datetime, timedelta
from secrets import token_hex

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from wildburny.auth import hash_password
from wildburny.main import create_app
from wildburny.schema import departments, history, requests, users

URL = "/api/requests"
CONTENTS = {
    "title": "Монитор",
    "description": "Для графических задач",
    "quantity": 1,
    "amount_kopecks": 2480099,
    "justification": "Рабочее место",
}


@pytest.fixture
def accounts(tmp_path):
    app = create_app(database_path=tmp_path / "roles.sqlite3", jwt_secret=token_hex(48))
    with TestClient(app) as client:
        credentials = {}
        with app.state.db_engine.begin() as conn:
            conn.execute(departments.insert(), [{"id": 1, "name": "A"}, {"id": 2, "name": "B"}])
            for role in ("employee", "manager", "buyer"):
                for department in [1] if role == "buyer" else [1, 2]:
                    username = f"{role}{department}"
                    credentials[username] = token_hex(24)
                    conn.execute(
                        users.insert().values(
                            username=username,
                            display_name=username,
                            password_hash=hash_password(credentials[username]),
                            role=role,
                            department_id=department,
                        )
                    )
        headers = {}
        for username, password in credentials.items():
            login = client.post("/api/login", json={"username": username, "password": password})
            assert login.status_code == 200
            headers[username] = {"Authorization": f"Bearer {login.json()['access_token']}"}
        yield client, headers


def test_access_and_history_at_every_step_in_two_departments(accounts):
    client, headers = accounts
    buyer = headers["buyer1"]
    expected_for_buyer = set()

    def check_reads(path, status, visible, actions):
        for name, account in headers.items():
            listings = client.get(URL, headers=account, params={"status": status, "role": "buyer"})
            assert listings.status_code == 200
            paths = {f"{URL}/{row['id']}" for row in listings.json()}
            if name == "buyer1":
                assert paths == expected_for_buyer
            item = client.get(path, headers=account)
            events = client.get(path + "/history", headers=account)
            if name in visible:
                assert path in paths
                assert item.status_code == events.status_code == 200
                assert item.json()["status"] == status
                assert item.json()["version"] == len(actions)
                assert [e["action"] for e in events.json()] == actions
                assert events.json()[-1]["to_status"] == status
                for field, expected in CONTENTS.items():
                    assert item.json()[field] == expected
            else:
                assert path not in paths
                assert item.status_code == events.status_code == 404
                assert item.json() == events.json() == {"detail": "Request not found"}

    for department in (1, 2):
        employee = f"employee{department}"
        manager = f"manager{department}"
        own_team = {employee, manager}
        for decision in ("reject", "approve"):
            submitted = client.post(URL, headers=headers[employee], json=CONTENTS)
            assert submitted.status_code == 201
            path = f"{URL}/{submitted.json()['id']}"
            actions = ["SUBMIT"]
            check_reads(path, "SUBMITTED", own_team, actions)
            for actor, code in (
                (employee, 403),
                (f"manager{3 - department}", 404),
                ("buyer1", 404),
            ):
                assert client.post(path + "/approve", headers=headers[actor]).status_code == code
            if decision == "reject":
                result = client.post(
                    path + "/reject", headers=headers[manager], json={"reason": "Нет бюджета"}
                )
                assert result.status_code == 200
                check_reads(path, "REJECTED", own_team, [*actions, "REJECT"])
                events = client.get(path + "/history", headers=headers[employee]).json()
                assert events[-1]["reason"] == "Нет бюджета"
                continue
            assert client.post(path + "/approve", headers=headers[manager]).status_code == 200
            expected_for_buyer.add(path)
            visible = own_team | {"buyer1"}
            actions.append("APPROVE")
            check_reads(path, "APPROVED", visible, actions)
            order = {"order_number": f"PO-{department}"}
            for actor in (employee, manager):
                assert (
                    client.post(path + "/order", headers=headers[actor], json=order).status_code
                    == 403
                )
            assert client.post(path + "/order", headers=buyer, json=order).status_code == 200
            assert client.post(path + "/order", headers=buyer, json=order).status_code == 409
            actions.append("PLACE_ORDER")
            check_reads(path, "ORDERED", visible, actions)
            assert client.post(path + "/complete", headers=buyer).status_code == 200
            check_reads(path, "COMPLETED", visible, [*actions, "COMPLETE"])
            assert client.get(path, headers=buyer).json()["order_number"] == order["order_number"]


def test_all_commands_require_a_valid_account(accounts):
    client, headers = accounts
    item = client.post(URL, json=CONTENTS, headers=headers["employee1"]).json()
    path = f"{URL}/{item['id']}"
    expired = jwt.encode(
        {
            "sub": "1",
            "iss": "wildburny",
            "aud": "wildburny-api",
            "exp": datetime.now(UTC) - timedelta(minutes=1),
        },
        client.app.state.jwt_secret,
        algorithm="HS256",
    )
    for command, body in [
        ("approve", {}),
        ("reject", {"reason": "Нет бюджета"}),
        ("order", {"order_number": "PO-123"}),
        ("complete", {}),
    ]:
        for auth in (
            {},
            {"Authorization": "Bearer invalid"},
            {"Authorization": f"Bearer {expired}"},
        ):
            result = client.post(f"{path}/{command}", headers=auth, json=body)
            assert result.status_code == 401
            assert CONTENTS["title"] not in result.text
    with client.app.state.db_engine.connect() as conn:
        assert conn.execute(select(requests.c.status)).scalar_one() == "SUBMITTED"
        assert conn.execute(select(history.c.action)).scalar_one() == "SUBMIT"


def test_existing_token_follows_department_and_role_changes(accounts):
    client, headers = accounts
    manager = headers["manager1"]
    employee = headers["employee1"]
    item = client.post(URL, headers=employee, json=CONTENTS).json()
    path = f"{URL}/{item['id']}"
    assert client.get(path, headers=manager).json() == item

    def reassign(role, department):
        with client.app.state.db_engine.begin() as conn:
            conn.execute(
                users.update()
                .where(users.c.username == "manager1")
                .values(role=role, department_id=department)
            )

    reassign("manager", 2)
    assert client.get(URL, headers=manager).json() == []
    assert client.get(path, headers=manager).status_code == 404
    assert client.get(path + "/history", headers=manager).status_code == 404
    assert client.post(path + "/approve", headers=manager).status_code == 404
    assert client.get(path, headers=employee).json() == item
    assert len(client.get(path + "/history", headers=employee).json()) == 1

    reassign("manager", 1)
    approved = client.post(path + "/approve", headers=manager)
    assert approved.status_code == 200
    reassign("buyer", 2)
    assert client.get(path, headers=manager).json() == approved.json()
    assert client.post(path + "/reject", headers=manager, json={"reason": "Нет"}).status_code == 403
    assert client.get(path, headers=employee).json() == approved.json()
    events = client.get(path + "/history", headers=employee).json()
    assert [event["action"] for event in events] == ["SUBMIT", "APPROVE"]
