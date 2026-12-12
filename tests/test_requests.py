from datetime import datetime
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from wildburny.auth import current_user
from wildburny.requests import router
from wildburny.schema import departments, history, requests, users
from wildburny.shared import Actor

EMPLOYEE = Actor(1, "alice", "Alice", "employee", 1)
COLLEAGUE = Actor(2, "bob", "Bob", "employee", 1)
OTHER = Actor(3, "eve", "Eve", "employee", 2)
MANAGER = Actor(4, "maya", "Maya", "manager", 1)
BUYER = Actor(5, "ben", "Ben", "buyer", 2)
URL = "/api/requests"
BODY = {
    "title": "Бумага",
    "description": "Пачка А4",
    "quantity": 1,
    "amount_kopecks": 100,
    "justification": "Для печати",
}


@pytest.fixture
def client(db_engine):
    app = FastAPI()
    app.include_router(router)
    app.state.db_engine = db_engine
    with db_engine.begin() as conn:
        conn.execute(departments.insert(), [{"id": 1, "name": "A"}, {"id": 2, "name": "B"}])
        for actor in (EMPLOYEE, COLLEAGUE, OTHER, MANAGER, BUYER):
            conn.execute(
                users.insert().values(
                    id=actor.id,
                    username=actor.username,
                    display_name=actor.display_name,
                    password_hash="unused",
                    role=actor.role,
                    department_id=actor.department_id,
                )
            )
    app.state.actor = EMPLOYEE
    app.dependency_overrides[current_user] = lambda: app.state.actor
    with TestClient(app) as session:
        yield session


def assert_empty(client):
    with client.app.state.db_engine.connect() as conn:
        for table in (requests, history):
            assert conn.execute(select(table)).first() is None


def test_submit(client):
    body = {key: f"  {v}\t" if isinstance(v, str) else v for key, v in BODY.items()}
    response = client.post(URL, json=body)
    assert response.status_code == 201
    row = response.json()
    assert UUID(row["id"]).version == 4
    assert datetime.fromisoformat(row["created_at"]).tzinfo is not None
    assert row == {
        **BODY,
        "id": row["id"],
        "author_id": EMPLOYEE.id,
        "department_id": EMPLOYEE.department_id,
        "status": "SUBMITTED",
        "order_number": None,
        "version": 1,
        "created_at": row["created_at"],
    }
    path = f"{URL}/{row['id']}"
    assert client.get(path).json() == row
    events = client.get(f"{path}/history").json()
    assert events == [
        {
            "id": events[0]["id"],
            "request_id": row["id"],
            "actor_id": EMPLOYEE.id,
            "action": "SUBMIT",
            "from_status": None,
            "to_status": "SUBMITTED",
            "occurred_at": row["created_at"],
            "reason": None,
            "order_number": None,
        }
    ]
    for method in ("PATCH", "PUT", "DELETE"):
        assert client.request(method, path).status_code == 405
        assert client.request(method, f"{path}/history").status_code == 405
    assert client.get(path).json() == row
    assert client.get(f"{path}/history").json() == events


@pytest.mark.parametrize("field", ["quantity", "amount_kopecks"])
@pytest.mark.parametrize("value", [0, -1, 1.0, 0.1, "1", True, None, 2**53])
def test_invalid_number(client, field, value):
    assert client.post(URL, json={**BODY, field: value}).status_code == 422
    assert_empty(client)


@pytest.mark.parametrize("field", ["title", "description", "justification"])
@pytest.mark.parametrize("value", [None, 42, False, "", "a\x00b", " \n\t "])
def test_invalid_text(client, field, value):
    assert client.post(URL, json={**BODY, field: value}).status_code == 422
    assert_empty(client)


@pytest.mark.parametrize(
    "field,limit", [("title", 160), ("description", 2000), ("justification", 2000)]
)
def test_text_limits(client, field, limit):
    assert client.post(URL, json={**BODY, field: "я" * (limit + 1)}).status_code == 422
    assert_empty(client)
    assert client.post(URL, json={**BODY, field: "я" * limit}).status_code == 201


@pytest.mark.parametrize("field", BODY.keys())
def test_missing_field(client, field):
    body = BODY.copy()
    del body[field]
    assert client.post(URL, json=body).status_code == 422
    assert_empty(client)


@pytest.mark.parametrize(
    "extra",
    [
        {"author_id": OTHER.id},
        {"actor_id": OTHER.id},
        {"department_id": OTHER.department_id},
        {"role": "manager"},
        {"status": "APPROVED"},
        {"version": 2},
        {"order_number": "123"},
        {"occurred_at": "2025-01-01"},
        {"to_status": "APPROVED"},
    ],
)
def test_extra_field(client, extra):
    assert client.post(URL, json=BODY | extra).status_code == 422
    assert_empty(client)


@pytest.mark.parametrize("actor", [MANAGER, BUYER])
def test_forbidden_submit(client, actor):
    client.app.state.actor = actor
    assert client.post(URL, json=BODY).status_code == 403
    assert_empty(client)


def test_visibility(client):
    rows = []
    for actor in (EMPLOYEE, COLLEAGUE, OTHER, EMPLOYEE):
        client.app.state.actor = actor
        rows.append(client.post(URL, json=BODY).json())
    for actor, indices in [(EMPLOYEE, [3, 0]), (MANAGER, [3, 1, 0]), (BUYER, [])]:
        client.app.state.actor = actor
        response = client.get(URL, params={"department_id": 2, "author_id": 3, "role": "buyer"})
        assert response.json() == [rows[i] for i in indices]
        for i, row in enumerate(rows):
            path = f"{URL}/{row['id']}"
            if i in indices:
                assert client.get(path).json() == row
                events = client.get(f"{path}/history").json()
                assert [e["request_id"] for e in events] == [row["id"]]
            else:
                for suffix in ("", "/history"):
                    hidden = client.get(path + suffix)
                    missing = client.get(f"{URL}/{uuid4()}{suffix}")
                    assert hidden.status_code == missing.status_code == 404
                    assert hidden.json() == missing.json()


def test_safe_integer_limit_round_trip(client):
    body = {**BODY, "quantity": 2**53 - 1, "amount_kopecks": 2**53 - 1}
    created = client.post(URL, json=body)
    assert created.status_code == 201
    result = client.get(f"{URL}/{created.json()['id']}").json()
    assert result["quantity"] == result["amount_kopecks"] == 2**53 - 1


def test_invalid_request_id(client):
    for suffix in ("", "/history"):
        assert client.get(f"{URL}/bad%00id{suffix}").status_code == 422
