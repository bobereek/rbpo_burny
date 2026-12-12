from alembic.util.exc import CommandError
from sqlalchemy.exc import SQLAlchemyError

from wildburny.database import create_database_engine
from wildburny.migrations import upgrade


def main() -> None:
    try:
        engine = create_database_engine()
        try:
            upgrade(engine)
        finally:
            engine.dispose()
    except (ValueError, CommandError, SQLAlchemyError):
        raise SystemExit(
            "Не удалось применить миграции PostgreSQL. Проверьте конфигурацию и доступ."
        ) from None
    print("Схема PostgreSQL актуальна.")


if __name__ == "__main__":
    main()
