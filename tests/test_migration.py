from pathlib import Path
from secrets import token_hex

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, func, select

from wildburny.import_sqlite import TABLES, import_sqlite
from wildburny.migrations import upgrade
from wildburny.schema import departments, history, metadata, requests, users


def test_migration_matches_models_and_is_repeatable(db_engine):
    with db_engine.begin() as conn:
        conn.execute(departments.insert().values(name="A"))
    upgrade(db_engine)
    with db_engine.connect() as conn:
        assert compare_metadata(MigrationContext.configure(conn), metadata) == []
        assert conn.scalar(select(departments.c.name)) == "A"


@pytest.fixture
def legacy(tmp_path: Path):
    path = tmp_path / "legacy.sqlite3"
    engine = create_engine(f"sqlite:///{path}")
    metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(departments.insert().values(id=4, name="Снабжение"))
        conn.execute(
            users.insert().values(
                id=5,
                username="employee",
                display_name="Сотрудник",
                password_hash=token_hex(24),
                role="employee",
                department_id=4,
            )
        )
        conn.execute(
            requests.insert().values(
                id="4a89e54c-f635-4176-9fd0-28b343b0d12d",
                author_id=5,
                department_id=4,
                title="Оборудование",
                description="Для офиса",
                justification="Обновление",
                quantity=2**31,
                amount_kopecks=2**53 - 1,
                created_at="2026-01-01T00:00:00+00:00",
                status="SUBMITTED",
                version=1,
            )
        )
        conn.execute(
            history.insert().values(
                id=12,
                request_id="4a89e54c-f635-4176-9fd0-28b343b0d12d",
                actor_id=5,
                action="SUBMIT",
                to_status="SUBMITTED",
                occurred_at="2026-01-01T00:00:00+00:00",
            )
        )
    try:
        yield path, engine
    finally:
        engine.dispose()


def test_import_matches_source_resets_sequences_and_refuses_overwrite(legacy, db_engine):
    path, source = legacy
    original = path.read_bytes()
    assert import_sqlite(path, db_engine) == {table.name: 1 for table in TABLES}
    with pytest.raises(ValueError, match="пустую"):
        import_sqlite(path, db_engine)
    with source.connect() as old, db_engine.begin() as new:
        for table in TABLES:
            assert old.execute(select(table)).all() == new.execute(select(table)).all()
        for table in (departments, users, history):
            sequence = func.pg_get_serial_sequence(table.name, "id")
            assert new.scalar(select(func.nextval(sequence))) == new.scalar(select(table.c.id)) + 1
    assert path.read_bytes() == original


def test_incomplete_history_rolls_back_whole_import(legacy, db_engine):
    path, source = legacy
    with source.begin() as conn:
        conn.execute(history.delete())
    with pytest.raises(ValueError, match="историей"):
        import_sqlite(path, db_engine)
    with db_engine.connect() as conn:
        for table in TABLES:
            assert not conn.execute(select(table)).first()
