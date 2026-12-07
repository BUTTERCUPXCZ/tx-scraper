import asyncio

from app.services.scraping.jobs import ScrapingJobService
from app.services.scraping.runner import JobRunner


class Slow:
    def __init__(self, inner, seconds: float) -> None:
        self._inner, self._seconds = inner, seconds

    async def collect(self, registry_id):
        await asyncio.sleep(self._seconds)
        return await self._inner.collect(registry_id)


def test_shutdown_cancels_the_running_job_after_its_current_item(session_factory, collector, decisions):
    async def scenario():
        jobs = ScrapingJobService(session_factory, Slow(collector, 0.05))
        job_id = jobs.create_job([decisions[g] for g in ("G.R. No. 148263", "G.R. No. 173931", "G.R. No. 180046")])
        runner = JobRunner(jobs)
        runner.start()
        await asyncio.sleep(0.02)  # first item in progress
        await runner.stop(grace_seconds=5)
        return jobs.progress(job_id)

    progress = asyncio.run(scenario())
    assert progress.status == "cancelled"
    assert progress.by_status == {"collected": 1, "cancelled": 2}


def test_shutdown_past_the_grace_period_leaves_the_job_for_recovery(session_factory, collector, decisions):
    async def scenario():
        jobs = ScrapingJobService(session_factory, Slow(collector, 5))
        job_id = jobs.create_job([decisions["G.R. No. 148263"]])
        runner = JobRunner(jobs)
        runner.start()
        await asyncio.sleep(0.02)
        await runner.stop(grace_seconds=0.05)
        return jobs.progress(job_id)

    assert asyncio.run(scenario()).status == "running"  # next startup's recovery marks it interrupted


def test_a_fault_around_a_job_fails_that_job_and_the_runner_keeps_serving(session_factory, collector, decisions, monkeypatch):
    async def scenario():
        jobs = ScrapingJobService(session_factory, collector)
        real_run = jobs.run_job
        calls = []

        async def flaky(job_id):
            calls.append(job_id)
            if len(calls) == 1:
                raise RuntimeError("database briefly unavailable")
            return await real_run(job_id)

        monkeypatch.setattr(jobs, "run_job", flaky)
        first = jobs.create_job([decisions["G.R. No. 148263"]])
        runner = JobRunner(jobs)
        runner.start()
        await asyncio.sleep(0.05)
        second = jobs.create_job([decisions["G.R. No. 173931"]])  # not refused: the faulty job is no longer active
        runner.notify()
        for _ in range(200):
            if jobs.progress(second).status == "completed":
                break
            await asyncio.sleep(0.01)
        await runner.stop(grace_seconds=1)
        return jobs.progress(first), jobs.progress(second).status, calls

    first, second, calls = asyncio.run(scenario())
    assert (first.status, first.by_status) == ("failed", {"cancelled": 1})
    assert second == "completed" and len(calls) == 2  # no hot retry of the faulty job
