import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

from sqlalchemy import Engine, func, select
from sqlalchemy.exc import SQLAlchemyError

from wildburny.database import create_database_engine
from wildburny.schema import departments, history, requests, users

TABLES = {
    departments: "SELECT * FROM departments ORDER BY id",
    users: "SELECT * FROM users ORDER BY id",
    requests: "SELECT * FROM requests ORDER BY id",
    history: "SELECT * FROM history ORDER BY id",
}


def import_sqlite(source: Path, engine: Engine) -> dict[str, int]:
    uri = source.resolve(strict=True).as_uri() + "?mode=ro"
    counts = {}
    with closing(sqlite3.connect(uri, uri=True)) as db, engine.begin() as conn:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN")
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("Проверка целостности SQLite не пройдена.")
        conn.exec_driver_sql("LOCK TABLE departments, users, requests, history IN EXCLUSIVE MODE")
        if any(conn.scalar(select(func.count()).select_from(table)) for table in TABLES):
            raise ValueError("Импорт возможен только в пустую базу. Данные сохранены.")
        for table, query in TABLES.items():
            records = [dict(row) for row in db.execute(query)]
            if records:
                conn.execute(table.insert(), records)
            saved = conn.execute(select(table).order_by(table.c.id)).mappings().all()
            if records != saved:
                raise ValueError("Не все данные совпали. Импорт отменён.")
            counts[table.name] = len(saved)
        events = select(func.count()).where(history.c.request_id == requests.c.id).scalar_subquery()
        if (
            conn.scalar(select(requests.c.id).where(requests.c.version != events).limit(1))
            is not None
        ):
            raise ValueError("Версия заявки расходится с историей. Импорт отменён.")
        for table in (departments, users, history):
            if counts[table.name]:
                seq = func.pg_get_serial_sequence(table.name, "id")
                conn.execute(select(func.setval(seq, func.max(table.c.id))))
    return counts


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    try:
        engine = create_database_engine()
        try:
            counts = import_sqlite(parser.parse_args().source, engine)
        finally:
            engine.dispose()
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    except (OSError, sqlite3.Error, SQLAlchemyError):
        raise SystemExit("Импорт не выполнен. Проверьте файл SQLite и схему PostgreSQL.") from None
    print("Импорт проверен.", counts)


if __name__ == "__main__":
    main()
