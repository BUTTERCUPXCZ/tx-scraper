import asyncio

import pytest
from sqlalchemy import func, select

from app.exceptions.jobs import JobError
from app.models import ScrapingJob, ScrapingJobItem
from app.services.scraping.jobs import ScrapingJobService

GR = ["G.R. No. 148263", "G.R. No. 173931", "G.R. No. 180046", "G.R. No. 183905", "G.R. No. 211972"]


def ids(decisions, *identifiers) -> list[int]:
    return [decisions[i] for i in identifiers]


def job_count(session_factory) -> int:
    with session_factory() as session:
        return session.scalar(select(func.count()).select_from(ScrapingJob))


def item_statuses(service, job_id) -> list[tuple[str, str]]:
    return [(item.identifier, item.status) for item in service.items(job_id)]


# -- creating ---------------------------------------------------------------------------------


def test_job_and_items_are_persisted_queued_before_anything_runs(session_factory, collector, decisions, lawphil):
    service = ScrapingJobService(session_factory, collector)

    job_id = service.create_job(ids(decisions, *GR))

    progress = service.progress(job_id)
    assert (progress.status, progress.total, progress.done, progress.succeeded) == ("queued", 5, 0, 0)
    assert item_statuses(service, job_id) == [(g, "queued") for g in GR]
    assert lawphil.requested == []


@pytest.mark.parametrize(
    "selection, code",
    [
        (lambda d: [], "empty_selection"),
        (lambda d: [d["G.R. No. 180046"], d["G.R. No. 180046"]], "duplicate_selection"),
        (lambda d: [d["G.R. No. 180046"], 9999], "unknown_registry_entry"),
    ],
)
def test_bad_selections_are_rejected_and_write_nothing(session_factory, collector, decisions, selection, code):
    with pytest.raises(JobError) as error:
        ScrapingJobService(session_factory, collector).create_job(selection(decisions))
    assert error.value.code == code
    assert job_count(session_factory) == 0


def test_disabled_entry_is_rejected(session_factory, collector, decisions):
    from app.models import LawRegistry

    with session_factory.begin() as session:
        session.get(LawRegistry, decisions["G.R. No. 180046"]).enabled = False

    with pytest.raises(JobError) as error:
        ScrapingJobService(session_factory, collector).create_job(ids(decisions, "G.R. No. 180046"))
    assert error.value.code == "registry_entry_disabled"


def test_second_job_is_refused_while_one_is_active(session_factory, collector, decisions):
    service = ScrapingJobService(session_factory, collector)
    service.create_job(ids(decisions, "G.R. No. 180046"))

    with pytest.raises(JobError) as error:
        service.create_job(ids(decisions, "G.R. No. 173931"))
    assert error.value.code == "job_active"
    assert job_count(session_factory) == 1


# -- running ----------------------------------------------------------------------------------


def test_batch_runs_every_item_in_order_and_completes(session_factory, collector, decisions, lawphil):
    service = ScrapingJobService(session_factory, collector)
    job_id = service.create_job(ids(decisions, *GR))

    progress = asyncio.run(service.run_job(job_id))

    assert (progress.status, progress.done, progress.succeeded) == ("completed", 5, 5)
    assert progress.started_at is not None and progress.finished_at is not None
    assert [url.rsplit("/", 1)[-1] for url in lawphil.requested] == [
        "gr_148263_2009.html", "gr_173931_2009.html", "gr_180046_2009.html", "gr_183905_2009.html", "gr_211972_2015.html",
    ]
    items = service.items(job_id)
    assert all(item.version_id is not None and item.attempt_count == 1 for item in items)


def test_failures_are_recorded_per_item_and_the_batch_continues(session_factory, collector, decisions, lawphil):
    lawphil.fail["gr_173931_2009.html"] = 404
    service = ScrapingJobService(session_factory, collector)
    job_id = service.create_job(ids(decisions, *GR))

    progress = asyncio.run(service.run_job(job_id))

    assert (progress.status, progress.done, progress.succeeded) == ("partial_failed", 5, 4)
    failed = [item for item in service.items(job_id) if item.status == "failed"]
    assert [(f.identifier, f.error_code) for f in failed] == [("G.R. No. 173931", "not_found")]


def test_all_items_failing_fails_the_job(session_factory, collector, decisions, lawphil):
    lawphil.fail["gr_180046_2009.html"] = 404
    lawphil.fail["ra_10863_2016.html"] = 503
    service = ScrapingJobService(session_factory, collector)
    job_id = service.create_job(ids(decisions, "G.R. No. 180046", "RA 10863"))

    progress = asyncio.run(service.run_job(job_id))

    assert progress.status == "failed"
    assert {i.error_code for i in service.items(job_id)} == {"not_found", "source_unavailable"}


def test_second_collection_of_same_pages_is_unchanged(session_factory, collector, decisions):
    service = ScrapingJobService(session_factory, collector)
    asyncio.run(service.run_job(service.create_job(ids(decisions, "G.R. No. 180046"))))

    second = asyncio.run(service.run_job(service.create_job(ids(decisions, "G.R. No. 180046"))))

    assert (second.status, second.by_status) == ("completed", {"unchanged": 1})


class CancelAfterFirst:
    """Wraps the real collector; asks for cancellation (as another process would) once the first item is done."""

    def __init__(self, inner, service_ref: list) -> None:
        self._inner = inner
        self._service_ref = service_ref
        self.calls = 0

    async def collect(self, registry_id):
        self.calls += 1
        result = await self._inner.collect(registry_id)
        if self.calls == 1:
            self._service_ref[0].request_cancel(self._service_ref[0].job_id)
        return result


def test_cancel_keeps_finished_items_and_starts_no_new_ones(session_factory, collector, decisions, lawphil):
    ref: list = []
    service = ScrapingJobService(session_factory, CancelAfterFirst(collector, ref))
    ref.append(service)
    service.job_id = service.create_job(ids(decisions, *GR))

    progress = asyncio.run(service.run_job(service.job_id))

    assert progress.status == "cancelled"
    assert progress.cancel_requested
    assert item_statuses(service, service.job_id) == [(GR[0], "collected")] + [(g, "cancelled") for g in GR[1:]]
    assert len(lawphil.requested) == 1


def test_cancel_before_start_runs_nothing(session_factory, collector, decisions, lawphil):
    service = ScrapingJobService(session_factory, collector)
    job_id = service.create_job(ids(decisions, *GR))
    service.request_cancel(job_id)

    progress = asyncio.run(service.run_job(job_id))

    assert (progress.status, progress.by_status) == ("cancelled", {"cancelled": 5})
    assert lawphil.requested == []


def test_cancel_after_last_item_reports_the_real_outcome(session_factory, collector, decisions):
    ref: list = []
    service = ScrapingJobService(session_factory, CancelAfterFirst(collector, ref))
    ref.append(service)
    service.job_id = service.create_job(ids(decisions, "G.R. No. 180046"))

    progress = asyncio.run(service.run_job(service.job_id))

    assert progress.status == "completed"


def test_cancel_of_finished_or_unknown_job_is_refused(session_factory, collector, decisions):
    service = ScrapingJobService(session_factory, collector)
    job_id = service.create_job(ids(decisions, "G.R. No. 180046"))
    asyncio.run(service.run_job(job_id))

    for target, code in ((job_id, "job_not_active"), (9999, "job_not_found")):
        with pytest.raises(JobError) as error:
            service.request_cancel(target)
        assert error.value.code == code


class Explodes:
    """First collect succeeds, second hits an unexpected fault (e.g. disk full)."""

    def __init__(self, inner) -> None:
        self._inner = inner
        self.calls = 0

    async def collect(self, registry_id):
        self.calls += 1
        if self.calls == 2:
            raise OSError("No space left on device")
        return await self._inner.collect(registry_id)


def test_unexpected_fault_stops_the_job(session_factory, collector, decisions, caplog):
    service = ScrapingJobService(session_factory, Explodes(collector))
    job_id = service.create_job(ids(decisions, *GR))

    progress = asyncio.run(service.run_job(job_id))

    assert progress.status == "failed"
    items = service.items(job_id)
    assert [i.status for i in items] == ["collected", "failed", "cancelled", "cancelled", "cancelled"]
    assert (items[1].error_code, items[1].error_message) == ("internal_error", "unexpected error; see logs")
    assert "No space left on device" in caplog.text  # details in the log, not in the stored message


def test_a_job_runs_only_once(session_factory, collector, decisions):
    service = ScrapingJobService(session_factory, collector)
    job_id = service.create_job(ids(decisions, "G.R. No. 180046"))
    asyncio.run(service.run_job(job_id))

    with pytest.raises(JobError) as error:
        asyncio.run(service.run_job(job_id))
    assert error.value.code == "job_not_runnable"


def test_list_jobs_newest_first(session_factory, collector, decisions):
    service = ScrapingJobService(session_factory, collector)
    first = service.create_job(ids(decisions, "G.R. No. 180046"))
    asyncio.run(service.run_job(first))
    second = service.create_job(ids(decisions, "G.R. No. 173931"))

    assert [job.job_id for job in service.list_jobs()] == [second, first]
    assert [job.job_id for job in service.list_jobs(limit=1, offset=1)] == [first]
