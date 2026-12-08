from datetime import datetime

from pydantic import BaseModel


class JobProgress(BaseModel):
    """Job state derived from its item rows (docs/07): progress is terminal items / total, not success."""

    job_id: int
    status: str
    total: int
    done: int  # items in a terminal state
    succeeded: int  # collected + unchanged
    by_status: dict[str, int]
    cancel_requested: bool
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class JobItemView(BaseModel):
    item_id: int
    registry_id: int
    identifier: str
    status: str
    attempt_count: int
    version_id: int | None
    source_key: str | None = None  # source of that version; None while the item has none
    error_code: str | None
    error_message: str | None
