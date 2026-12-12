from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from wildburny.domain import RequestAction, RequestStatus

DatabaseText = Annotated[str, StringConstraints(pattern=r"^[^\x00]*$")]
RequestId = Annotated[DatabaseText, StringConstraints(max_length=36)]
PositiveInteger = Annotated[int, Field(gt=0, le=2**53 - 1)]


class RequestContent(BaseModel):
    title: DatabaseText = Field(max_length=160)
    description: DatabaseText = Field(max_length=2000)
    quantity: PositiveInteger
    amount_kopecks: PositiveInteger
    justification: DatabaseText = Field(max_length=2000)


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
