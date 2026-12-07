import asyncio
import subprocess
import sys

import pytest

from app.exceptions.jobs import JobError
from app.infrastructure.storage.runner_lock import RunnerBusyError, runner_lock
from app.models import ScrapingJob, ScrapingJobItem
from app.services.scraping.jobs import ScrapingJobService
from app.services.scraping.recovery import RecoveryService

GR = ["G.R. No. 148263", "G.R. No. 173931", "G.R. No. 180046"]


def crashed_job(session_factory, collector, decisions) -> tuple[ScrapingJobService, int]:
    """Job whose first item finished, second was `running` when the process died, third still queued."""
    service = ScrapingJobService(session_factory, collector)
    job_id = service.create_job([decisions[g] for g in GR])
    asyncio.run(collector.collect(decisions[GR[0]]))
    with session_factory.begin() as session:
        session.get(ScrapingJob, job_id).status = "running"
        first, second, _ = session.query(ScrapingJobItem).filter_by(job_id=job_id).order_by(ScrapingJobItem.id)
        first.status = "collected"
        second.status, second.attempt_count = "running", 1
    return service, job_id


def test_stale_running_job_is_interrupted_and_finished_items_kept(session_factory, settings, collector, decisions):
    service, job_id = crashed_job(session_factory, collector, decisions)

    report = RecoveryService(session_factory, settings.raw_dir).recover()

    assert (report.jobs_interrupted, report.items_interrupted) == (1, 2)
    progress = service.progress(job_id)
    assert (progress.status, progress.done, progress.succeeded) == ("interrupted", 3, 1)
    assert progress.finished_at is not None
    assert [i.status for i in service.items(job_id)] == ["collected", "interrupted", "interrupted"]


def test_recovery_with_nothing_to_do_changes_nothing(session_factory, settings, collector, decisions):
    service = ScrapingJobService(session_factory, collector)
    job_id = service.create_job([decisions[GR[0]]])
    asyncio.run(service.run_job(job_id))

    report = RecoveryService(session_factory, settings.raw_dir).recover()

    assert not report.changed_anything
    assert service.progress(job_id).status == "completed"


def test_raw_reconciliation_removes_only_unreferenced_files_this_app_wrote(session_factory, settings, collector, decisions):
    asyncio.run(collector.collect(decisions[GR[0]]))
    referenced = list(settings.raw_dir.glob("*/*.html"))
    assert len(referenced) == 1
    orphan = settings.raw_dir / "ab" / ("ab" + "0" * 62 + ".html")  # crash between file write and commit
    temp = settings.raw_dir / "ab" / ".tmp-x1y2z3.html"  # crash during the write itself
    foreign = settings.raw_dir / "ab" / "notes.txt"  # not ours: never touched
    orphan.parent.mkdir(parents=True, exist_ok=True)
    for path in (orphan, temp, foreign):
        path.write_bytes(b"x")

    report = RecoveryService(session_factory, settings.raw_dir).recover()

    assert (report.orphan_files_removed, report.temp_files_removed, report.missing_files) == (1, 1, 0)
    assert referenced[0].exists() and foreign.exists()
    assert not orphan.exists() and not temp.exists()


def test_missing_referenced_file_is_reported_not_repaired(session_factory, settings, collector, decisions):
    asyncio.run(collector.collect(decisions[GR[0]]))
    next(settings.raw_dir.glob("*/*.html")).unlink()

    report = RecoveryService(session_factory, settings.raw_dir).recover()

    assert report.missing_files == 1 and report.changed_anything


def test_recovery_without_raw_dir(session_factory, settings):
    assert not RecoveryService(session_factory, settings.raw_dir).recover().changed_anything


# -- retry ------------------------------------------------------------------------------------


def test_retry_after_crash_runs_only_unfinished_items(session_factory, settings, collector, decisions, lawphil):
    service, job_id = crashed_job(session_factory, collector, decisions)
    RecoveryService(session_factory, settings.raw_dir).recover()
    lawphil.requested.clear()

    retry_id = service.retry_job(job_id)
    progress = asyncio.run(service.run_job(retry_id))

    assert retry_id != job_id
    assert (progress.status, progress.total, progress.succeeded) == ("completed", 2, 2)
    assert [i.identifier for i in service.items(retry_id)] == GR[1:]
    assert len(lawphil.requested) == 2
    assert service.progress(job_id).status == "interrupted"  # history kept as it was


def test_retry_picks_failed_and_cancelled_items(session_factory, collector, decisions, lawphil):
    lawphil.fail["gr_148263_2009.html"] = 404
    service = ScrapingJobService(session_factory, collector)
    job_id = service.create_job([decisions[g] for g in GR])
    asyncio.run(service.run_job(job_id))
    with session_factory.begin() as session:  # pretend the last item had been cancelled
        session.query(ScrapingJobItem).filter_by(job_id=job_id, registry_id=decisions[GR[2]]).one().status = "cancelled"

    retry_id = service.retry_job(job_id)

    assert [i.identifier for i in service.items(retry_id)] == [GR[0], GR[2]]


def test_retry_refused_when_nothing_to_retry_or_job_unknown_or_job_active(session_factory, collector, decisions, lawphil):
    service = ScrapingJobService(session_factory, collector)
    done = service.create_job([decisions[GR[0]]])
    asyncio.run(service.run_job(done))
    lawphil.fail["gr_173931_2009.html"] = 404
    failed = service.create_job([decisions[GR[1]]])
    asyncio.run(service.run_job(failed))
    for target, code in ((done, "nothing_to_retry"), (9999, "job_not_found")):
        with pytest.raises(JobError) as error:
            service.retry_job(target)
        assert error.value.code == code

    crashed_job(session_factory, collector, decisions)  # still running: not recovered yet
    with pytest.raises(JobError) as error:
        service.retry_job(failed)
    assert error.value.code == "job_active"


# -- runner lock ------------------------------------------------------------------------------

HOLD_LOCK = """
import sys, time
from pathlib import Path
from app.infrastructure.storage.runner_lock import runner_lock
with runner_lock(Path(sys.argv[1])):
    print("locked", flush=True)
    time.sleep(60)
"""


def test_lock_is_held_by_a_live_runner_and_freed_when_it_dies(settings):
    child = subprocess.Popen(
        [sys.executable, "-c", HOLD_LOCK, str(settings.runner_lock_path)], stdout=subprocess.PIPE, text=True
    )
    try:
        assert child.stdout.readline().strip() == "locked"
        with pytest.raises(RunnerBusyError):
            with runner_lock(settings.runner_lock_path):
                pass
    finally:
        child.kill()  # a crash: no cleanup code runs
        child.wait()

    with runner_lock(settings.runner_lock_path):
        pass  # the OS released the dead process's lock
