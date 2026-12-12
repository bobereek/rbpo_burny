from dataclasses import dataclass

from sqlalchemy import Connection

from wildburny.domain import HistoryEvent
from wildburny.schema import history


@dataclass(frozen=True, slots=True)
class Actor:
    id: int
    username: str
    display_name: str
    role: str
    department_id: int


def append_event(conn: Connection, event: HistoryEvent) -> None:
    conn.execute(
        history.insert().values(
            request_id=str(event.request_id),
            actor_id=event.actor_id,
            action=event.action.value,
            from_status=event.from_status.value if event.from_status else None,
            to_status=event.to_status.value,
            occurred_at=event.occurred_at.isoformat(),
            reason=event.reason,
            order_number=event.order_number,
        )
    )
