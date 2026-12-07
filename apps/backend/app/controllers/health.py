from fastapi import APIRouter

from app import __version__
from app.dto.health import HealthResponse

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Readiness and version only; no paths, settings or other sensitive details (docs/07)."""
    return HealthResponse(status="ok", version=__version__)
