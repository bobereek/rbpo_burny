from datetime import UTC, datetime
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Connection, select

from wildburny.auth import current_user
from wildburny.domain import PurchaseRequest, RequestAction, RequestStatus
from wildburny.policy import require_action, visible_clause
from wildburny.schema import history, requests
from wildburny.shared import Actor, append_event

router = APIRouter(prefix="/api/requests")
CurrentUser = Annotated[Actor, Depends(current_user)]
PositiveInteger = Annotated[int, Field(gt=0, le=2**53 - 1)]


class RequestContent(BaseModel):
    title: str = Field(max_length=160)
    description: str = Field(max_length=2000)
    quantity: PositiveInteger
    amount_kopecks: PositiveInteger
    justification: str = Field(max_length=2000)


class CreateRequest(RequestContent):
    model_config = ConfigDict(
        strict=True, extra="forbid", str_strip_whitespace=True, str_min_length=1
    )


class RequestView(RequestContent):
    id: str
    author_id: int
    department_id: int
    status: RequestStatus
    order_number: str | None
    version: int
    created_at: str


class EventView(BaseModel):
    id: int
    request_id: str
    actor_id: int
    action: RequestAction
    from_status: RequestStatus | None
    to_status: RequestStatus
    occurred_at: str
    reason: str | None
    order_number: str | None


@router.post("", status_code=201)
def create_request(request: Request, body: CreateRequest, actor: CurrentUser) -> RequestView:
    require_action(actor, RequestAction.SUBMIT)
    purchase, event = PurchaseRequest.submit(
        request_id=uuid4(),
        author_id=actor.id,
        department_id=actor.department_id,
        occurred_at=datetime.now(UTC),
    )
    row = RequestView(
        **body.model_dump(),
        id=str(purchase.id),
        author_id=purchase.author_id,
        department_id=purchase.department_id,
        status=purchase.status,
        order_number=purchase.order_number,
        version=1,
        created_at=event.occurred_at.isoformat(),
    )
    with request.app.state.db_engine.begin() as conn:
        conn.execute(requests.insert(), row.model_dump(mode="json"))
        append_event(conn, event)
    return row


@router.get("")
def list_requests(request: Request, actor: CurrentUser) -> list[RequestView]:
    query = (
        select(requests)
        .where(visible_clause(actor))
        .order_by(requests.c.created_at.desc(), requests.c.id)
    )
    with request.app.state.db_engine.connect() as conn:
        return [RequestView.model_validate(row) for row in conn.execute(query).mappings()]


def _visible_request(conn: Connection, actor: Actor, request_id: str) -> RequestView:
    query = select(requests).where(requests.c.id == request_id, visible_clause(actor))
    row = conn.execute(query).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Request not found")
    return RequestView.model_validate(row)


@router.get("/{request_id}")
def get_request(request: Request, request_id: str, actor: CurrentUser) -> RequestView:
    with request.app.state.db_engine.connect() as conn:
        return _visible_request(conn, actor, request_id)


@router.get("/{request_id}/history")
def get_history(request: Request, request_id: str, actor: CurrentUser) -> list[EventView]:
    with request.app.state.db_engine.connect() as conn:
        purchase = _visible_request(conn, actor, request_id)
        query = select(history).where(history.c.request_id == purchase.id).order_by(history.c.id)
        return [EventView.model_validate(row) for row in conn.execute(query).mappings()]
