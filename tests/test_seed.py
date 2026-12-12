from secrets import token_hex

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from wildburny.main import create_app
from wildburny.schema import departments, users
from wildburny.seed import ACCOUNTS, seed


def test_seeded_accounts_survive_restart_and_cannot_be_overwritten(tmp_path):
    credentials = {role: token_hex(16) for role, _, _ in ACCOUNTS}
    app = create_app(database_path=tmp_path / "demo.sqlite3", jwt_secret=token_hex(32))
    with TestClient(app):
        engine = app.state.db_engine
        with pytest.raises(ValueError):
            seed(engine, {})
        with pytest.raises(ValueError):
            seed(engine, dict.fromkeys(credentials, token_hex(16)))
        with engine.connect() as conn:
            assert not conn.execute(select(departments)).first()
        seed(engine, credentials)
        with pytest.raises(ValueError):
            seed(engine, {role: token_hex(16) for role in credentials})
        with engine.connect() as conn:
            assert len(conn.execute(select(users)).all()) == 3
            assert all(
                value.startswith("$argon2id$")
                for value in conn.scalars(select(users.c.password_hash))
            )

    with TestClient(app) as client:
        for role, _, department_id in ACCOUNTS:
            login = client.post(
                "/api/login", json={"username": role, "password": credentials[role]}
            )
            assert login.status_code == 200
            assert login.json()["user"]["role"] == role
            assert login.json()["user"]["department_id"] == department_id
