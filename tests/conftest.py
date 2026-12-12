import os
from collections.abc import Iterator
from uuid import uuid4

import pytest
from sqlalchemy import URL, Engine
from sqlalchemy.schema import CreateSchema, DropSchema

from wildburny.database import create_database_engine, resolve_database_url
from wildburny.migrations import upgrade


@pytest.fixture(scope="session")
def test_server() -> Iterator[Engine]:
    raw = os.getenv("WILDBURNY_TEST_DATABASE_URL")
    if not raw:
        pytest.fail("WILDBURNY_TEST_DATABASE_URL is required for database tests")
    url = resolve_database_url(raw)
    if os.getenv("WILDBURNY_DATABASE_URL"):
        production = resolve_database_url()
        if (url.host, url.port or 5432, url.database) == (
            production.host,
            production.port or 5432,
            production.database,
        ):
            pytest.fail("Use a separate test database")
    engine = create_database_engine(url)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def empty_database_url(test_server: Engine) -> Iterator[URL]:
    schema = "wb_test_" + uuid4().hex
    with test_server.begin() as conn:
        conn.execute(CreateSchema(schema))
    try:
        yield test_server.url.update_query_dict({"options": f"-csearch_path={schema}"})
    finally:
        with test_server.begin() as conn:
            conn.execute(DropSchema(schema, cascade=True))


@pytest.fixture
def db_engine(empty_database_url: URL) -> Iterator[Engine]:
    engine = create_database_engine(empty_database_url)
    try:
        upgrade(engine)
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def database_url(db_engine: Engine) -> URL:
    return db_engine.url
