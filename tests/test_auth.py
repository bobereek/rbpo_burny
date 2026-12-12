import logging
from collections.abc import Iterator
from secrets import token_hex
from time import time

import jwt
import pytest
from fastapi.testclient import TestClient

from wildburny.auth import hash_password
from wildburny.main import create_app
from wildburny.schema import departments, users

SECRET = token_hex(32)
PASSWORD = token_hex(16)
USER = {
    "id": 1,
    "username": "alex",
    "display_name": "Алексей",
    "role": "employee",
    "department_id": 1,
}


@pytest.fixture(scope="module")
def password_hash() -> str:
    return hash_password(PASSWORD)


@pytest.fixture
def client(database_url, password_hash: str) -> Iterator[TestClient]:
    app = create_app(database_url=database_url, jwt_secret=SECRET)
    with TestClient(app) as client:
        with app.state.db_engine.begin() as connection:
            connection.execute(
                departments.insert(), [{"id": 1, "name": "A"}, {"id": 2, "name": "B"}]
            )
            connection.execute(users.insert().values(**USER, password_hash=password_hash))
        yield client


def claims() -> dict:
    return {"sub": "1", "iss": "wildburny", "aud": "wildburny-api", "exp": int(time()) + 900}


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_login_and_current_user(
    client: TestClient, password_hash: str, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    assert password_hash.startswith("$argon2id$")
    start = int(time())
    response = client.post("/api/login", json={"username": "alex", "password": PASSWORD})
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    token = response.json()["access_token"]
    assert response.json() == {"access_token": token, "token_type": "bearer", "user": USER}
    payload = jwt.decode(
        token, SECRET, algorithms=["HS256"], audience="wildburny-api", issuer="wildburny"
    )
    assert start + 900 <= payload["exp"] <= int(time()) + 900
    assert payload == {**claims(), "exp": payload["exp"]}
    headers = bearer(token)
    assert client.get("/api/me", headers=headers).json() == USER
    with client.app.state.db_engine.begin() as connection:
        connection.execute(users.update().values(role="manager", department_id=2))
    assert client.get("/api/me", headers=headers).json() == {
        **USER,
        "role": "manager",
        "department_id": 2,
    }
    with client.app.state.db_engine.begin() as connection:
        connection.execute(users.delete())
    assert client.get("/api/me", headers=headers).status_code == 401
    for private in (PASSWORD, password_hash, SECRET, token):
        assert private not in caplog.text


def test_wrong_login_and_wrong_password_are_indistinguishable(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    wrong = token_hex(16)
    missing = client.post("/api/login", json={"username": "missing", "password": wrong})
    incorrect = client.post("/api/login", json={"username": "alex", "password": wrong})
    assert missing.status_code == incorrect.status_code == 401
    assert missing.json() == incorrect.json()
    for private in ("missing", "alex", wrong, SECRET):
        assert private not in missing.text + caplog.text


def test_login_rejects_extra_fields_without_echoing_input(client: TestClient) -> None:
    data = {"username": "alex", "password": PASSWORD, "role": "manager"}
    response = client.post("/api/login", json=data)
    assert response.status_code == 422
    assert PASSWORD not in response.text


@pytest.mark.parametrize("secret", [None, "", "  ", token_hex(8)])
def test_unconfigured_secret_denies_access(client: TestClient, secret: str | None) -> None:
    client.app.state.jwt_secret = secret
    response = client.post("/api/login", json={"username": "alex", "password": PASSWORD})
    assert response.status_code == 503
    assert PASSWORD not in response.text
    token = jwt.encode(claims(), SECRET, algorithm="HS256")
    assert client.get("/api/me", headers=bearer(token)).status_code == 401


@pytest.mark.parametrize("field", ["sub", "exp", "iss", "aud"])
def test_missing_claim(client: TestClient, field: str) -> None:
    payload = claims()
    del payload[field]
    token = jwt.encode(payload, SECRET, algorithm="HS256")
    assert client.get("/api/me", headers=bearer(token)).status_code == 401


@pytest.mark.parametrize(
    "change",
    [
        {"iss": "other"},
        {"aud": "other"},
        {"exp": 1},
        {"exp": []},
        {"sub": 1},
        {"sub": "01"},
        {"sub": "0"},
        {"sub": "unknown"},
        {"sub": "2"},
        {"sub": str(2**63)},
    ],
)
def test_invalid_claims(client: TestClient, change: dict) -> None:
    token = jwt.encode(claims() | change, SECRET, algorithm="HS256")
    assert client.get("/api/me", headers=bearer(token)).status_code == 401


def test_missing_invalid_or_untrusted_credentials(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    assert client.get("/api/me").status_code == 401
    for authorization in [
        "Basic malformed",
        "Bearer invalid.token.value",
        "Bearer " + jwt.encode(claims(), token_hex(32), algorithm="HS256"),
        "Bearer " + jwt.encode(claims(), SECRET, algorithm="HS512"),
    ]:
        response = client.get("/api/me", headers={"Authorization": authorization})
        assert response.status_code == 401
        assert authorization.split()[1] not in response.text + caplog.text
        assert USER["display_name"] not in response.text


def test_embedded_permissions_are_ignored(client: TestClient) -> None:
    payload = claims() | {"role": "buyer", "department_id": 2}
    token = jwt.encode(payload, SECRET, algorithm="HS256")
    assert client.get("/api/me", headers=bearer(token)).json() == USER


def test_null_byte_in_username(client):
    response = client.post("/api/login", json={"username": "a\x00b", "password": PASSWORD})
    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid request"}
