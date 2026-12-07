from typing import Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    """One page of a list endpoint (docs/07): stable order, explicit totals."""

    items: list[T]
    total: int
    limit: int
    offset: int


class ErrorResponse(BaseModel):
    """Every error body (docs/07). `details` never holds stack traces."""

    code: str
    message: str
    details: dict = Field(default_factory=dict)
    request_id: str
