"""FastAPI application (docs/02, docs/07). Started by the desktop launcher with TXDS_DATA_DIR and TXDS_API_TOKEN in
its environment, bound to 127.0.0.1. Startup migrates the database, takes the runner lock (one runner per data
directory), recovers interrupted work and starts the job runner."""
import logging
from contextlib import AsyncExitStack, asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.config.settings import Settings, load_api_token, load_settings
from app.controllers import documents, errors, exports, health, jobs, registry, summary, system
from app.dependencies.api import require_token
from app.infrastructure.database.engine import create_session_factory, create_sqlite_engine
from app.infrastructure.database.migrations import upgrade_to_head
from app.infrastructure.scrapers.elibrary.adapter import ElibraryScraper
from app.infrastructure.scrapers.lawphil.adapter import LawphilScraper
from app.infrastructure.storage.raw_store import RawArtifactStore
from app.infrastructure.storage.runner_lock import runner_lock
from app.interfaces.scraper import Scraper
from app.services.catalog.queries import CatalogService
from app.services.collection.collect_document import CollectDocumentService
from app.services.export.exports import ExportService
from app.services.registry.entries import RegistryEntryService
from app.services.review.bulk import BulkReviewService
from app.services.review.reviews import ReviewService
from app.services.scraping.jobs import ScrapingJobService
from app.services.scraping.recovery import RecoveryService
from app.services.scraping.runner import JobRunner

API_PREFIX = "/api/v1"
# Tauri 2 webview origins (Linux/macOS, Windows) and the Vite dev server Tauri loads in development (docs/11).
ALLOWED_ORIGINS = ["tauri://localhost", "http://tauri.localhost", "http://localhost:1420"]
SHUTDOWN_GRACE_SECONDS = 10.0

log = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    api_token: str | None = None,
    scraper: Scraper | None = None,
    shutdown_grace_seconds: float = SHUTDOWN_GRACE_SECONDS,
    fallback_scraper: Scraper | None = None,
) -> FastAPI:
    """Arguments are for tests; the launcher configures everything through the environment."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        resolved = settings or load_settings()
        app.state.api_token = api_token or load_api_token()
        engine = create_sqlite_engine(resolved.database_path)
        async with AsyncExitStack() as stack:
            stack.callback(engine.dispose)
            upgrade_to_head(engine)
            stack.enter_context(runner_lock(resolved.runner_lock_path))
            session_factory = create_session_factory(engine)
            report = RecoveryService(session_factory, resolved.raw_dir).recover()
            if report.changed_anything:
                log.warning("startup recovery: %s", report)
            app.state.exports = ExportService(session_factory, resolved.exports_dir)
            if interrupted := app.state.exports.recover():
                log.warning("startup recovery: %d interrupted export(s) marked failed", interrupted)
            lawphil, elibrary = scraper, fallback_scraper
            if lawphil is None:  # an injected Lawphil (tests) comes with only the fallback the test passes
                lawphil = LawphilScraper.create()
                stack.callback(lawphil.close)
                elibrary = ElibraryScraper.create()
                stack.callback(elibrary.close)
            raw_store = RawArtifactStore(resolved.raw_dir)
            collector = CollectDocumentService(session_factory, lawphil, raw_store, fallback_scraper=elibrary)
            app.state.catalog = CatalogService(session_factory, raw_store)
            app.state.registry_entries = RegistryEntryService(session_factory)
            app.state.reviews = ReviewService(session_factory)
            app.state.bulk_reviews = BulkReviewService(session_factory)
            app.state.settings = resolved
            app.state.session_factory = session_factory
            app.state.jobs = ScrapingJobService(session_factory, collector)
            app.state.runner = JobRunner(app.state.jobs)
            app.state.runner.start()
            stack.push_async_callback(app.state.runner.stop, shutdown_grace_seconds)
            yield

    # No /docs, /redoc or /openapi.json: nothing but /health answers without the token (docs/11).
    app = FastAPI(
        title="TX Dataset Scraper", version=__version__, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None
    )
    app.state.api_token = ""  # until startup; require_token refuses an empty expected token
    app.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_ORIGINS,
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["X-Request-ID"],
    )
    errors.install(app)
    app.include_router(health.router, prefix=API_PREFIX)
    protected = [Depends(require_token)]
    for module in (jobs, registry, documents, summary, exports, system):
        app.include_router(module.router, prefix=API_PREFIX, dependencies=protected)
    return app


app = create_app()
