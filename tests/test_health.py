from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect
from sqlalchemy.exc import SQLAlchemyError

from wildburny.database import resolve_database_url
from wildburny.main import create_app
from wildburny.schema import metadata


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "sqlite://",
        "postgresql://host/db",
        "postgresql+psycopg://user:secret@host:invalid/db",
        "postgresql+psycopg://host/",
    ],
)
def test_missing_or_invalid_url(monkeypatch, value):
    monkeypatch.delenv("WILDBURNY_DATABASE_URL", raising=False)
    with pytest.raises(ValueError, match="WILDBURNY_DATABASE_URL") as error:
        create_app(database_url=value)
    assert "secret" not in str(error.value)


def test_health_uses_configured_database(database_url, monkeypatch):
    monkeypatch.setenv("WILDBURNY_DATABASE_URL", database_url.render_as_string(hide_password=False))
    app = create_app()
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}
        tables = inspect(app.state.db_engine).get_table_names()
        assert set(metadata.tables).union({"alembic_version"}) <= set(tables)


def test_explicit_url_overrides_environment(database_url, monkeypatch):
    monkeypatch.setenv("WILDBURNY_DATABASE_URL", "invalid")
    assert resolve_database_url(database_url) == database_url


def test_api_does_not_initialize_missing_schema(empty_database_url):
    app = create_app(database_url=empty_database_url)
    with TestClient(app) as client:
        response = client.get("/health")
        assert response.status_code == 503
        assert response.json() == {"detail": "Service unavailable"}
        assert inspect(app.state.db_engine).get_table_names() == []


def test_health_returns_sanitized_error_and_recovers(
    database_url, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = create_app(database_url=database_url)

    def unavailable_connection():
        raise SQLAlchemyError("private connection details: host and password")

    with TestClient(app) as client:
        with monkeypatch.context() as database_failure:
            database_failure.setattr(app.state.db_engine, "connect", unavailable_connection)
            response = client.get("/health")

        assert response.status_code == 503
        assert response.json() == {"detail": "Service unavailable"}
        assert client.get("/health").json() == {"status": "ok"}


def test_database_engine_is_disposed_on_shutdown(
    database_url, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = create_app(database_url=database_url)

    with TestClient(app) as client:
        dispose = Mock(wraps=app.state.db_engine.dispose)
        monkeypatch.setattr(app.state.db_engine, "dispose", dispose)
        assert client.get("/health").status_code == 200
        dispose.assert_not_called()

    dispose.assert_called_once()
