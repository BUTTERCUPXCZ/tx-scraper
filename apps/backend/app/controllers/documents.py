"""Collected documents, their immutable versions, ordered sections, check results and a text-only raw preview."""
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request

from app.dependencies.api import Pagination, pagination
from app.dto.catalog import DocumentView, RawPreview, SectionView, ValidationView, VersionView
from app.dto.common import Page
from app.dto.review import (
    BulkReviewPlan, BulkReviewRequest, BulkReviewResult, BulkScope, LegalStatusRequest, ReviewHistory, ReviewRequest,
)
from app.services.catalog.queries import MAX_PREVIEW_CHARACTERS

router = APIRouter(tags=["documents"])


@router.get("/documents", response_model=Page[DocumentView])
def documents(
    request: Request,
    page: Pagination = Depends(pagination),
    document_type: str | None = None,
    category: str | None = None,
    q: str | None = Query(None, max_length=100),
    review_status: Literal["pending", "approved", "rejected"] | None = None,
) -> Page[DocumentView]:
    filters = {"document_type": document_type, "category": category, "q": q, "review_status": review_status}
    items, total = request.app.state.catalog.documents(filters, page.limit, page.offset)
    return Page(items=items, total=total, limit=page.limit, offset=page.offset)


@router.get("/documents/{document_id}", response_model=DocumentView)
def document(document_id: int, request: Request) -> DocumentView:
    return request.app.state.catalog.document(document_id)


@router.get("/documents/{document_id}/versions", response_model=list[VersionView])
def versions(document_id: int, request: Request) -> list[VersionView]:
    return request.app.state.catalog.versions(document_id)


@router.get("/versions/{version_id}", response_model=VersionView)
def version(version_id: int, request: Request) -> VersionView:
    return request.app.state.catalog.version(version_id)


@router.get("/versions/{version_id}/sections", response_model=Page[SectionView])
def sections(version_id: int, request: Request, page: Pagination = Depends(pagination)) -> Page[SectionView]:
    items, total = request.app.state.catalog.sections(version_id, page.limit, page.offset)
    return Page(items=items, total=total, limit=page.limit, offset=page.offset)


@router.get("/versions/{version_id}/validations", response_model=list[ValidationView])
def validations(version_id: int, request: Request) -> list[ValidationView]:
    return request.app.state.catalog.validations(version_id)


@router.get("/versions/{version_id}/raw", response_model=RawPreview)
def raw(
    version_id: int,
    request: Request,
    start: int = Query(0, ge=0),
    length: int = Query(50_000, ge=1, le=MAX_PREVIEW_CHARACTERS),
) -> RawPreview:
    """The stored page source as JSON text; the UI shows it as text, never renders it (docs/09, docs/11)."""
    return request.app.state.catalog.raw_preview(version_id, start, length)


@router.post("/versions/{version_id}/review", response_model=VersionView)
def review(version_id: int, body: ReviewRequest, request: Request) -> VersionView:
    """Approve or reject this exact version's extraction (docs/08). Not a legal certification."""
    request.app.state.reviews.review(version_id, body)
    return request.app.state.catalog.version(version_id)


@router.post("/versions/{version_id}/legal-status", response_model=VersionView)
def legal_status(version_id: int, body: LegalStatusRequest, request: Request) -> VersionView:
    request.app.state.reviews.record_legal_status(version_id, body)
    return request.app.state.catalog.version(version_id)


@router.get("/versions/{version_id}/reviews", response_model=ReviewHistory)
def review_history(version_id: int, request: Request) -> ReviewHistory:
    return request.app.state.reviews.history(version_id)


@router.post("/reviews/bulk/preview", response_model=BulkReviewPlan)
def bulk_preview(scope: BulkScope, request: Request) -> BulkReviewPlan:
    """What a bulk approval would do now; the approval itself decides again."""
    return request.app.state.bulk_reviews.preview(scope)


@router.post("/reviews/bulk", response_model=BulkReviewResult)
def bulk_approve(body: BulkReviewRequest, request: Request) -> BulkReviewResult:
    return request.app.state.bulk_reviews.approve(body)
