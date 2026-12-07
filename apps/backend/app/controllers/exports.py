"""Exports of approved versions (docs/07, docs/10). The API takes version IDs and a format, never a path."""
from fastapi import APIRouter, BackgroundTasks, Depends, Path, Request, status

from app.dependencies.api import Pagination, pagination
from app.dto.common import Page
from app.dto.exports import EXPORT_ID_PATTERN, ExportCreated, ExportRequest, ExportView

router = APIRouter(prefix="/exports", tags=["exports"])


@router.post("", status_code=status.HTTP_202_ACCEPTED, response_model=ExportCreated)
def create_export(body: ExportRequest, request: Request, background: BackgroundTasks) -> ExportCreated:
    export_id = request.app.state.exports.start(body.version_ids, body.format)
    background.add_task(request.app.state.exports.run, export_id)  # sync: runs in the thread pool after the response
    return ExportCreated(export_id=export_id)


@router.get("", response_model=Page[ExportView])
def list_exports(request: Request, page: Pagination = Depends(pagination)) -> Page[ExportView]:
    items, total = request.app.state.exports.page(page.limit, page.offset)
    return Page(items=items, total=total, limit=page.limit, offset=page.offset)


@router.get("/{export_id}", response_model=ExportView)
def get_export(request: Request, export_id: str = Path(pattern=EXPORT_ID_PATTERN)) -> ExportView:
    return request.app.state.exports.get(export_id)
