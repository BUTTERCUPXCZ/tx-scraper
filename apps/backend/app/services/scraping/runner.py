"""The API process's single job runner (docs/02): queued jobs run one at a time, in creation order, on the event
loop; the network fetch itself runs in the adapter's worker thread."""
import asyncio
import logging

from app.services.scraping.jobs import ScrapingJobService

log = logging.getLogger(__name__)


class JobRunner:
    def __init__(self, jobs: ScrapingJobService) -> None:
        self._jobs = jobs
        self._wake = asyncio.Event()
        self._stopping = False
        self._task: asyncio.Task | None = None
        self._loop_ref: asyncio.AbstractEventLoop | None = None

    def start(self) -> None:
        self._loop_ref = asyncio.get_running_loop()
        self._task = asyncio.create_task(self._loop(), name="job-runner")
        self._wake.set()

    def notify(self) -> None:
        """A job was queued. Safe from any thread (sync routes run in FastAPI's threadpool)."""
        if self._loop_ref is not None:
            self._loop_ref.call_soon_threadsafe(self._wake.set)

    async def stop(self, grace_seconds: float) -> None:
        """Ask the active job to cancel (it finishes its current item), wait up to `grace_seconds`, then stop.
        A job still running after that stays `running` and is marked interrupted by the next startup's recovery."""
        self._stopping = True
        for job_id in self._jobs.active_job_ids():
            self._jobs.request_cancel(job_id)
        self._wake.set()
        if self._task is None:
            return
        done, _ = await asyncio.wait({self._task}, timeout=grace_seconds)
        if not done:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)

    async def _loop(self) -> None:
        while not self._stopping:
            await self._wake.wait()
            self._wake.clear()
            while not self._stopping and (job_id := self._jobs.oldest_queued_job_id()) is not None:
                try:
                    await self._jobs.run_job(job_id)
                except Exception:
                    # run_job records item failures itself; this is a fault around it. End that job so it cannot be
                    # picked up again in a hot loop or block new jobs, then keep serving.
                    log.exception("job %s stopped unexpectedly", job_id)
                    try:
                        self._jobs.abort_job(job_id)
                    except Exception:
                        log.exception("could not mark job %s failed; waiting for the next job", job_id)
                        break
