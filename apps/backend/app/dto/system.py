from pydantic import BaseModel


class SystemInfo(BaseModel):
    """Behind the token: where this backend keeps its data, so the UI can show which folder is in use."""

    version: str
    data_dir: str
    seconds_per_page: float
    registry_entries: int


class SeedResult(BaseModel):
    sources_added: int
    entries_added: int
    entries_kept: int
    links_added: int
    links_kept: int
