"""docs/07 error envelope for every failure, with a per-request id; never a stack trace."""
import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.dto.common import ErrorResponse
from app.exceptions.api import ApiError
from app.exceptions.jobs import JobError

log = logging.getLogger(__name__)

# JobError codes are business outcomes; map each to its docs/07 status.
JOB_ERROR_STATUS = {
    "job_not_found": 404,
    "job_active": 409,
    "job_not_active": 409,
    "job_not_runnable": 409,
}


def install(app: FastAPI) -> None:
    @app.middleware("http")
    async def request_id(request: Request, call_next):
        request.state.request_id = uuid.uuid4().hex
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        return response

    @app.exception_handler(ApiError)
    async def api_error(request: Request, exc: ApiError):
        return _envelope(request, exc.status, exc.code, str(exc), exc.details)

    @app.exception_handler(JobError)
    async def job_error(request: Request, exc: JobError):
        return _envelope(request, JOB_ERROR_STATUS.get(exc.code, 400), exc.code, str(exc))

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        fields = [{"location": list(e["loc"]), "message": e["msg"]} for e in exc.errors()]
        return _envelope(request, 422, "invalid_request", "request does not match the schema", {"fields": fields})

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "http_error")
        return _envelope(request, exc.status_code, code, str(exc.detail))

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception):
        log.exception("unexpected error on %s %s", request.method, request.url.path)
        return _envelope(request, 500, "internal_error", "unexpected error; see the backend log")


def _envelope(request: Request, status: int, code: str, message: str, details: dict | None = None) -> JSONResponse:
    request_id = getattr(request.state, "request_id", "") or uuid.uuid4().hex
    body = ErrorResponse(code=code, message=message, details=details or {}, request_id=request_id)
    return JSONResponse(status_code=status, content=body.model_dump(), headers={"X-Request-ID": request_id})
