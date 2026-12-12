from fastapi import HTTPException
from sqlalchemy import ColumnElement, false

from wildburny.domain.requests import RequestAction, RequestStatus
from wildburny.schema import requests
from wildburny.shared import Actor

_allowed_actions = {
    "employee": {RequestAction.SUBMIT},
    "manager": {RequestAction.APPROVE, RequestAction.REJECT},
    "buyer": {RequestAction.PLACE_ORDER, RequestAction.COMPLETE},
}


def visible_clause(actor: Actor) -> ColumnElement[bool]:
    match actor.role:
        case "employee":
            return requests.c.author_id == actor.id
        case "manager":
            return requests.c.department_id == actor.department_id
        case "buyer":
            return requests.c.status.in_(
                (RequestStatus.APPROVED, RequestStatus.ORDERED, RequestStatus.COMPLETED)
            )
        case _:
            return false()


def require_action(actor: Actor, action: RequestAction) -> None:
    if action not in _allowed_actions.get(actor.role, ()):
        raise HTTPException(status_code=403, detail="Forbidden")
