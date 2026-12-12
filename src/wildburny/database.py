import os
import sqlite3
from pathlib import Path

from sqlalchemy import URL, Engine, create_engine, event


def resolve_database_path(database_path: str | Path | None = None) -> Path:
    if database_path is None:
        database_path = os.environ.get("WILDBURNY_DB_PATH", "var/wildburny.sqlite3")
    return Path(database_path).expanduser().resolve()


def create_database_engine(database_path: Path) -> Engine:
    database_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        URL.create("sqlite", database=str(database_path)),
        connect_args={"check_same_thread": False},
        hide_parameters=True,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection: sqlite3.Connection, _record: object) -> None:
        connection.execute("PRAGMA foreign_keys = ON")

    return engine
