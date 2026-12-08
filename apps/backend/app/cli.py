"""Local maintenance commands until the desktop UI exists.
Usage: python -m app.cli {migrate|seed|collect|batch|jobs|cancel|retry|recover}"""
import argparse
import asyncio
import sys
from dataclasses import asdict
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from app.config.settings import CONFIG_DIR, ConfigurationError, Settings, load_settings
from app.dto.registry_seed import RegistrySeed
from app.exceptions.collection import CollectionError
from app.exceptions.jobs import JobError
from app.infrastructure.database.engine import create_session_factory, create_sqlite_engine
from app.infrastructure.database.migrations import upgrade_to_head
from app.infrastructure.scrapers.elibrary.adapter import ElibraryScraper
from app.infrastructure.scrapers.lawphil.adapter import LawphilScraper
from app.infrastructure.storage.raw_store import RawArtifactStore
from app.infrastructure.storage.runner_lock import RunnerBusyError, runner_lock
from app.interfaces.scraper import Scraper
from app.repositories.registry import RegistryRepository
from app.services.collection.collect_document import CollectDocumentService
from app.services.registry.seed import RegistrySeedService
from app.services.scraping.jobs import ScrapingJobService
from app.services.scraping.recovery import RecoveryService



def main(argv: list[str] | None = None, scraper: Scraper | None = None, fallback_scraper: Scraper | None = None) -> int:
    """`scraper` (Lawphil) and `fallback_scraper` (E-Library) are injectable so tests can run `collect` without the
    network; with an injected `scraper` the fallback is only what the test passes."""
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("migrate", help="apply database migrations")
    seed = commands.add_parser("seed", help="insert missing registry entries and amendment links")
    seed.add_argument("--registry", type=Path, default=CONFIG_DIR / "law_registry.json")
    seed.add_argument("--links", type=Path, default=CONFIG_DIR / "amendment_links.json")
    collect = commands.add_parser("collect", help="collect one registry entry from Lawphil")
    collect.add_argument("identifier", help='registry identifier, e.g. "G.R. No. 180046"')
    batch = commands.add_parser("batch", help="collect several registry entries as one job")
    batch.add_argument("identifiers", nargs="+", help="registry identifiers, in collection order")
    jobs = commands.add_parser("jobs", help="list jobs, or show one job's items")
    jobs.add_argument("job_id", nargs="?", type=int)
    commands.add_parser("cancel", help="stop a running job before its next item").add_argument("job_id", type=int)
    commands.add_parser("retry", help="new job for a job's failed, cancelled and interrupted items").add_argument(
        "job_id", type=int
    )
    commands.add_parser("recover", help="mark crashed jobs interrupted and remove unreferenced raw files")
    args = parser.parse_args(argv)

    try:
        settings = load_settings()
    except ConfigurationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    engine = create_sqlite_engine(settings.database_path)
    try:
        session_factory = create_session_factory(engine)
        if args.command == "migrate":
            upgrade_to_head(engine)
            print(f"migrated {settings.database_path}")
        elif args.command == "seed":
            report = RegistrySeedService(session_factory).seed(RegistrySeed.load(args.registry, args.links))
            print(" ".join(f"{key}={value}" for key, value in asdict(report).items()))
        elif args.command in ("collect", "batch", "retry"):
            if scraper is not None:
                return _run_with_scraper(args, settings, session_factory, scraper, fallback_scraper)
            lawphil = LawphilScraper.create()
            try:
                elibrary = ElibraryScraper.create()
                try:
                    return _run_with_scraper(args, settings, session_factory, lawphil, elibrary)
                finally:
                    elibrary.close()
            finally:
                lawphil.close()
        else:
            return _jobs_command(args, settings, session_factory)
    except (JobError, RunnerBusyError) as exc:
        print(f"error: {exc.code}: {exc}", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    return 0


def _run_with_scraper(
    args, settings: Settings, session_factory: sessionmaker[Session], scraper: Scraper, fallback: Scraper | None
) -> int:
    collector = CollectDocumentService(
        session_factory, scraper, RawArtifactStore(settings.raw_dir), fallback_scraper=fallback
    )
    if args.command == "collect":
        return _collect(args.identifier, session_factory, collector)
    jobs = ScrapingJobService(session_factory, collector)
    with runner_lock(settings.runner_lock_path):
        _print_recovery(RecoveryService(session_factory, settings.raw_dir).recover(), quiet=True)
        if args.command == "retry":
            job_id = jobs.retry_job(args.job_id)
        else:
            registry_ids = [_registry_id(identifier, session_factory) for identifier in args.identifiers]
            job_id = jobs.create_job(registry_ids)
        print(f"job {job_id} started; stop it with: python -m app.cli cancel {job_id}")
        progress = asyncio.run(jobs.run_job(job_id))
    _print_items(jobs, job_id)
    print(_summary(progress))
    return 0 if progress.status == "completed" else 1


def _jobs_command(args, settings: Settings, session_factory: sessionmaker[Session]) -> int:
    jobs = ScrapingJobService(session_factory, collector=None)  # read-only commands never collect
    if args.command == "recover":
        with runner_lock(settings.runner_lock_path):
            _print_recovery(RecoveryService(session_factory, settings.raw_dir).recover(), quiet=False)
    elif args.command == "cancel":
        jobs.request_cancel(args.job_id)
        print(f"job {args.job_id}: cancel requested; the item in progress finishes first")
    elif args.job_id is None:
        for progress in jobs.list_jobs():
            print(_summary(progress))
    else:
        _print_items(jobs, args.job_id)
        print(_summary(jobs.progress(args.job_id)))
    return 0


def _registry_id(identifier: str, session_factory: sessionmaker[Session]) -> int:
    with session_factory() as session:
        ids = RegistryRepository(session).entry_ids_by_identifier(identifier)
    if len(ids) != 1:
        raise JobError("unknown_registry_entry", f"{len(ids)} registry entries named {identifier!r}")
    return ids[0]


def _summary(progress) -> str:
    counts = " ".join(f"{status}={count}" for status, count in sorted(progress.by_status.items()))
    return f"job {progress.job_id} {progress.status}: {progress.done}/{progress.total} done, {progress.succeeded} succeeded ({counts})"


def _print_items(jobs: ScrapingJobService, job_id: int) -> None:
    for item in jobs.items(job_id):
        error = f" {item.error_code}: {item.error_message}" if item.error_code else ""
        print(f"  {item.identifier}: {item.status}{error}")


def _print_recovery(report, quiet: bool) -> None:
    if report.changed_anything or not quiet:
        print(
            f"recovery: {report.jobs_interrupted} job(s) and {report.items_interrupted} item(s) interrupted, "
            f"{report.orphan_files_removed} unreferenced and {report.temp_files_removed} temporary raw file(s) removed, "
            f"{report.missing_files} referenced raw file(s) missing"
        )


def _collect(identifier: str, session_factory: sessionmaker[Session], service: CollectDocumentService) -> int:
    with session_factory() as session:
        ids = RegistryRepository(session).entry_ids_by_identifier(identifier)
    if len(ids) != 1:
        print(f"error: {len(ids)} registry entries named {identifier!r}", file=sys.stderr)
        return 1
    try:
        result = asyncio.run(service.collect(ids[0]))
    except CollectionError as exc:
        print(f"error: {exc.code}: {exc}", file=sys.stderr)
        return 1
    print(" ".join(f"{key}={value}" for key, value in asdict(result).items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
