from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

EXPORT_ID_PATTERN = r"^[0-9a-f]{32}$"


class ExportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version_ids: Annotated[list[int], Field(min_length=1, max_length=500)]
    format: Literal["jsonl", "json", "markdown"]


class ExportCreated(BaseModel):
    export_id: str


class ExportView(BaseModel):
    export_id: str
    status: str
    format: str
    version_ids: list[int]
    created_at: datetime
    completed_at: datetime | None
    error: str | None
    relative_path: str | None = Field(description="under the data directory; the API never takes paths")
    manifest: dict | None
