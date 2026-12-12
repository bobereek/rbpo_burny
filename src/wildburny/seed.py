from getpass import getpass

from sqlalchemy import Engine, select
from sqlalchemy.exc import SQLAlchemyError

from wildburny.auth import hash_password
from wildburny.database import create_database_engine
from wildburny.schema import departments, users

ACCOUNTS = (
    ("employee", "Сотрудник", 1),
    ("manager", "Руководитель", 1),
    ("buyer", "Закупщик", 2),
)


def seed(engine: Engine, passwords: dict[str, str]) -> None:
    if any(
        not 12 <= len(passwords.get(role, "")) <= 1024 or not passwords[role].strip()
        for role, _, _ in ACCOUNTS
    ):
        raise ValueError("Для каждой роли нужен пароль длиной от 12 до 1024 символов.")
    if len({passwords[role] for role, _, _ in ACCOUNTS}) != len(ACCOUNTS):
        raise ValueError("Используйте разные пароли для трёх ролей.")
    accounts = [
        {
            "username": role,
            "display_name": label,
            "department_id": department_id,
            "role": role,
            "password_hash": hash_password(passwords[role]),
        }
        for role, label, department_id in ACCOUNTS
    ]
    with engine.begin() as conn:
        if (
            conn.scalar(select(users.c.id).limit(1)) is not None
            or conn.scalar(select(departments.c.id).limit(1)) is not None
        ):
            raise ValueError("В базе уже есть пользователи или отделы. Данные сохранены.")
        ids = {
            key: conn.scalar(departments.insert().values(name=name).returning(departments.c.id))
            for key, name in [(1, "Проектный отдел"), (2, "Закупки")]
        }
        for account in accounts:
            account["department_id"] = ids[account["department_id"]]
        conn.execute(users.insert(), accounts)


def main() -> None:
    try:
        engine = create_database_engine()
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    try:
        credentials = {}
        for role, label, _ in ACCOUNTS:
            password = getpass(f"{label} ({role}), пароль от 12 символов: ")
            if password != getpass("Повторите пароль: "):
                raise SystemExit("Пароли не совпадают.")
            credentials[role] = password
        seed(engine, credentials)
        print("Созданы пользователи employee, manager и buyer.")
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    except SQLAlchemyError:
        raise SystemExit(
            "Не удалось создать пользователей. Проверьте подключение и миграции."
        ) from None
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
