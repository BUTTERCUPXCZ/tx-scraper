"""App facts for the UI and the first-run registry load (docs/05). Local only; nothing here reaches the network."""
from dataclasses import asdict

from fastapi import APIRouter, Request
from sqlalchemy import func, select

from app import __version__
from app.config.settings import CONFIG_DIR
from app.dto.registry_seed import RegistrySeed
from app.dto.system import SeedResult, SystemInfo
from app.infrastructure.scrapers.lawphil.adapter import MIN_INTERVAL_SECONDS
from app.models import LawRegistry
from app.services.registry.seed import RegistrySeedService

router = APIRouter(tags=["system"])


@router.get("/system/info", response_model=SystemInfo)
def info(request: Request) -> SystemInfo:
    with request.app.state.session_factory() as session:
        entries = session.scalar(select(func.count()).select_from(LawRegistry))
    return SystemInfo(
        version=__version__, data_dir=str(request.app.state.settings.data_dir),
        seconds_per_page=MIN_INTERVAL_SECONDS, registry_entries=entries,
    )


@router.post("/registry/seed", response_model=SeedResult)
def seed(request: Request) -> SeedResult:
    """Loads the bundled list (37 Acts, amendment links). Idempotent: existing entries and reviews are kept."""
    seed_file = RegistrySeed.load(CONFIG_DIR / "law_registry.json", CONFIG_DIR / "amendment_links.json")
    return SeedResult(**asdict(RegistrySeedService(request.app.state.session_factory).seed(seed_file)))
