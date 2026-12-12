from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select

from wildburny.domain.requests import RequestAction, RequestStatus
from wildburny.policy import require_action, visible_clause
from wildburny.schema import departments, metadata, requests, users
from wildburny.shared import Actor


def actor(role: str) -> Actor:
    return Actor(id=1, username="alex", display_name="Алексей", role=role, department_id=1)


@pytest.mark.parametrize(
    ("role", "allowed"),
    [
        ("employee", {"SUBMIT"}),
        ("manager", {"APPROVE", "REJECT"}),
        ("buyer", {"PLACE_ORDER", "COMPLETE"}),
        ("unknown", set()),
    ],
)
def test_permissions_for_visible_requests(role: str, allowed: set[str]) -> None:
    for action in RequestAction:
        if action in allowed:
            require_action(actor(role), action)
        else:
            with pytest.raises(HTTPException) as error:
                require_action(actor(role), action)
            assert error.value.status_code == 403


def test_visibility_across_departments_and_statuses() -> None:
    engine = create_engine("sqlite://")
    metadata.create_all(engine)
    with engine.begin() as db:
        db.execute(departments.insert(), [{"id": 1, "name": "A"}, {"id": 2, "name": "B"}])
        for author, department in [(1, 1), (2, 1), (3, 2)]:
            db.execute(
                users.insert().values(
                    id=author,
                    username=f"employee{author}",
                    display_name=f"Employee {author}",
                    role="employee",
                    password_hash="unused",
                    department_id=department,
                )
            )
            for status in RequestStatus:
                ordered = status in {"ORDERED", "COMPLETED"}
                db.execute(
                    requests.insert().values(
                        id=str(uuid4()),
                        title="Paper",
                        description="A4",
                        quantity=1,
                        amount_kopecks=100,
                        justification="Reports",
                        author_id=author,
                        department_id=department,
                        status=status,
                        order_number="A-1" if ordered else None,
                        version=1,
                        created_at="2026-01-01T10:00:00+00:00",
                    )
                )

        def visible(role: str) -> set:
            query = select(requests.c.author_id, requests.c.status).where(
                visible_clause(actor(role))
            )
            return set(db.execute(query))

        assert visible("employee") == {(1, status) for status in RequestStatus}
        assert visible("manager") == {
            (author, status) for author in [1, 2] for status in RequestStatus
        }
        assert visible("buyer") == {
            (author, status)
            for author in [1, 2, 3]
            for status in ["APPROVED", "ORDERED", "COMPLETED"]
        }
        assert visible("unknown") == set()
