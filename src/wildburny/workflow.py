import sqlite3
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Engine, RowMapping, select, update
from sqlalchemy.exc import OperationalError

from wildburny.auth import current_user
from wildburny.domain import (
    HistoryEvent,
    InvalidActionData,
    InvalidTransition,
    PurchaseRequest,
    RequestAction,
    RequestStatus,
)
from wildburny.policy import require_action, visible_clause
from wildburny.request_models import RequestView
from wildburny.schema import requests
from wildburny.shared import Actor, append_event

router = APIRouter(prefix="/api/requests")
CurrentUser = Annotated[Actor, Depends(current_user)]


class EmptyBody(BaseModel):
    model_config = ConfigDict(
        extra="forbid", strict=True, str_strip_whitespace=True, str_min_length=1
    )


class Rejection(EmptyBody):
    reason: str = Field(max_length=1000)


class Order(EmptyBody):
    order_number: str = Field(max_length=128)


async def empty_body(request: Request, body: EmptyBody | None = None) -> None:
    if body is None and await request.body():
        raise HTTPException(422, "Invalid request")


def _transition(
    row: RowMapping, actor: Actor, action: RequestAction, reason: str, order_number: str
) -> HistoryEvent:
    purchase = PurchaseRequest.restore(
        request_id=UUID(row["id"]),
        author_id=row["author_id"],
        department_id=row["department_id"],
        status=RequestStatus(row["status"]),
        order_number=row["order_number"],
    )
    now = datetime.now(UTC)
    match action:
        case RequestAction.APPROVE:
            return purchase.approve(actor_id=actor.id, occurred_at=now)
        case RequestAction.REJECT:
            return purchase.reject(actor_id=actor.id, occurred_at=now, reason=reason)
        case RequestAction.PLACE_ORDER:
            return purchase.place_order(
                actor_id=actor.id, occurred_at=now, order_number=order_number
            )
        case RequestAction.COMPLETE:
            return purchase.complete(actor_id=actor.id, occurred_at=now)
        case _:
            raise HTTPException(403, "Forbidden")


def apply_command(
    engine: Engine,
    actor: Actor,
    request_id: str,
    action: RequestAction,
    *,
    reason: str = "",
    order_number: str = "",
) -> RequestView:
    visible = select(requests).where(requests.c.id == request_id, visible_clause(actor))
    row = None
    try:
        with engine.begin() as conn:
            row = conn.execute(visible).mappings().one_or_none()
            if row is None:
                raise HTTPException(404, "Request not found")
            require_action(actor, action)
            event = _transition(row, actor, action, reason, order_number)
            changes = {
                "status": event.to_status.value,
                "order_number": event.order_number,
                "version": row["version"] + 1,
            }
            result = conn.execute(
                update(requests)
                .where(requests.c.id == request_id, requests.c.version == row["version"])
                .values(**changes)
            )
            if result.rowcount != 1:
                raise HTTPException(409, "Conflict")
            append_event(conn, event)
            return RequestView.model_validate({**row, **changes})
    except InvalidTransition:
        raise HTTPException(409, "Conflict") from None
    except InvalidActionData:
        raise HTTPException(422, "Invalid request") from None
    except OperationalError as error:
        code = getattr(error.orig, "sqlite_errorcode", 0) & 0xFF
        if row is not None and code in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
            with engine.connect() as conn:
                version = conn.scalar(visible.with_only_columns(requests.c.version))
            if version is not None and version != row["version"]:
                raise HTTPException(409, "Conflict") from None
        raise


@router.post("/{request_id}/approve", dependencies=[Depends(empty_body)])
def approve(request_id: str, request: Request, actor: CurrentUser) -> RequestView:
    return apply_command(request.app.state.db_engine, actor, request_id, RequestAction.APPROVE)


@router.post("/{request_id}/reject")
def reject(request_id: str, request: Request, actor: CurrentUser, body: Rejection) -> RequestView:
    return apply_command(
        request.app.state.db_engine, actor, request_id, RequestAction.REJECT, reason=body.reason
    )


@router.post("/{request_id}/order")
def order(request_id: str, request: Request, actor: CurrentUser, body: Order) -> RequestView:
    return apply_command(
        request.app.state.db_engine,
        actor,
        request_id,
        RequestAction.PLACE_ORDER,
        order_number=body.order_number,
    )


@router.post("/{request_id}/complete", dependencies=[Depends(empty_body)])
def complete(request_id: str, request: Request, actor: CurrentUser) -> RequestView:
    return apply_command(request.app.state.db_engine, actor, request_id, RequestAction.COMPLETE)
