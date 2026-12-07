"""Scraping job routes (docs/07). HTTP orchestration only; ScrapingJobService owns the workflow."""
from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, Field

from app.dependencies.api import Pagination, pagination
from app.dto.common import Page
from app.dto.jobs import JobItemView, JobProgress

router = APIRouter(prefix="/scraping/jobs", tags=["scraping"])


class CreateJobRequest(BaseModel):
    registry_ids: list[int] = Field(max_length=500)


class JobCreated(BaseModel):
    job_id: int


@router.post("", status_code=status.HTTP_202_ACCEPTED, response_model=JobCreated)
def create_job(body: CreateJobRequest, request: Request) -> JobCreated:
    job_id = request.app.state.jobs.create_job(body.registry_ids)
    request.app.state.runner.notify()
    return JobCreated(job_id=job_id)


@router.get("", response_model=Page[JobProgress])
def list_jobs(request: Request, page: Pagination = Depends(pagination)) -> Page[JobProgress]:
    jobs = request.app.state.jobs
    return Page(items=jobs.list_jobs(page.limit, page.offset), total=jobs.count_jobs(), limit=page.limit, offset=page.offset)


@router.get("/{job_id}", response_model=JobProgress)
def get_job(job_id: int, request: Request) -> JobProgress:
    return request.app.state.jobs.progress(job_id)


@router.get("/{job_id}/items", response_model=Page[JobItemView])
def job_items(job_id: int, request: Request, page: Pagination = Depends(pagination)) -> Page[JobItemView]:
    jobs = request.app.state.jobs
    total = jobs.count_items(job_id)
    return Page(items=jobs.items(job_id, page.limit, page.offset), total=total, limit=page.limit, offset=page.offset)


@router.post("/{job_id}/cancel", status_code=status.HTTP_202_ACCEPTED, response_model=JobProgress)
def cancel_job(job_id: int, request: Request) -> JobProgress:
    request.app.state.jobs.request_cancel(job_id)
    return request.app.state.jobs.progress(job_id)


@router.post("/{job_id}/retry", status_code=status.HTTP_202_ACCEPTED, response_model=JobCreated)
def retry_job(job_id: int, request: Request) -> JobCreated:
    new_id = request.app.state.jobs.retry_job(job_id)
    request.app.state.runner.notify()
    return JobCreated(job_id=new_id)
