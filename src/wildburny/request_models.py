from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from wildburny.domain import RequestAction, RequestStatus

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
