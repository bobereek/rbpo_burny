from datetime import UTC, datetime, timedelta
from secrets import token_hex

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from wildburny.auth import current_user, hash_password
from wildburny.main import create_app
from wildburny.schema import departments, history, requests, users
from wildburny.shared import Actor, append_event

BODY = {
    "title": "Сканер",
    "description": "Для документов А4",
    "quantity": 2,
    "amount_kopecks": 1599000,
    "justification": "Оцифровка архива",
}
URL = "/api/requests"


def test_submit_and_read_after_restart_with_real_tokens(tmp_path, monkeypatch):
    secret = token_hex(32)
    password = token_hex(24)
    monkeypatch.setenv("WILDBURNY_JWT_SECRET", secret)
    path = tmp_path / "restart.sqlite3"
    app = create_app(database_path=path)
    with TestClient(app) as client:
        with app.state.db_engine.begin() as conn:
            conn.execute(departments.insert().values(id=1, name="Архив"))
            conn.execute(
                users.insert().values(
                    id=1,
                    username="user",
                    display_name="Сотрудник",
                    department_id=1,
                    role="employee",
                    password_hash=hash_password(password),
                )
            )
        login = client.post("/api/login", json={"username": "user", "password": password})
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        response = client.post(URL, json=BODY, headers=headers)
        assert response.status_code == 201
        created = response.json()
        assert created["author_id"] == 1
        assert created["department_id"] == 1

    with TestClient(create_app(database_path=path)) as client:
        uri = f"{URL}/{created['id']}"
        assert client.get(uri, headers=headers).json() == created
        assert client.get(URL, headers=headers).json() == [created]
        expected = client.get(uri + "/history", headers=headers).json()
        assert len(expected) == 1
        assert expected[0]["action"] == "SUBMIT"
        assert expected[0]["actor_id"] == 1

        expired = jwt.encode(
            {
                "sub": "1",
                "exp": datetime.now(UTC) - timedelta(minutes=5),
                "iss": "wildburny",
                "aud": "wildburny-api",
            },
            secret,
            algorithm="HS256",
        )
        for authorization in (
            {},
            {"Authorization": "Bearer invalid"},
            {"Authorization": f"Bearer {expired}"},
        ):
            for target in (URL, uri, uri + "/history"):
                denied = client.get(target, headers=authorization)
                assert denied.status_code == 401
                assert BODY["title"] not in denied.text
            assert client.post(URL, json=BODY, headers=authorization).status_code == 401
        assert client.get(URL, headers=headers).json() == [created]
        assert client.get(uri + "/history", headers=headers).json() == expected

        bad = client.post(URL, json={**BODY, "title": "", "token": token}, headers=headers)
        assert bad.status_code == 422
        assert token not in bad.text
        assert BODY["description"] not in bad.text


@pytest.mark.parametrize("after_event", [False, True])
def test_failure_at_submission_is_sanitized_and_rolled_back(tmp_path, monkeypatch, after_event):
    app = create_app(database_path=tmp_path / "rollback.sqlite3")
    app.dependency_overrides[current_user] = lambda: Actor(
        1, "employee", "Сотрудник", "employee", 1
    )
    marker = token_hex(18)

    def fail(conn, event):
        assert conn.scalar(select(requests.c.id)) == str(event.request_id)
        if after_event:
            append_event(conn, event)
        raise SQLAlchemyError(marker)

    with TestClient(app) as client:
        with app.state.db_engine.begin() as conn:
            conn.execute(departments.insert().values(id=1, name="Архив"))
            conn.execute(
                users.insert().values(
                    id=1,
                    username="employee",
                    display_name="Сотрудник",
                    password_hash="unused",
                    department_id=1,
                    role="employee",
                )
            )
        monkeypatch.setattr("wildburny.requests.append_event", fail)
        response = client.post(URL, json=BODY)
        assert response.status_code == 503
        assert marker not in response.text
        assert BODY["title"] not in response.text
        app.state.db_engine.dispose()
        with app.state.db_engine.connect() as conn:
            assert conn.execute(select(requests)).first() is None
            assert conn.execute(select(history)).first() is None
