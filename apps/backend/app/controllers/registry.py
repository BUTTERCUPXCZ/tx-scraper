"""Sources, registry entries and amendment links (docs/07). HTTP only; services own validation and persistence."""
from fastapi import APIRouter, Depends, Query, Request, status

from app.dependencies.api import Pagination, pagination
from app.dto.catalog import RegistryEntryCreate, RegistryEntryUpdate, RegistryEntryView, RegistryLinkView, SourceView
from app.dto.common import Page
from app.dto.review import VerifyLinkRequest

router = APIRouter(tags=["registry"])


@router.get("/sources", response_model=list[SourceView])
def sources(request: Request) -> list[SourceView]:
    return request.app.state.catalog.sources()


@router.get("/registry", response_model=Page[RegistryEntryView])
def registry(
    request: Request,
    page: Pagination = Depends(pagination),
    document_type: str | None = None,
    category: str | None = None,
    priority: str | None = None,
    enabled: bool | None = None,
    q: str | None = Query(None, max_length=100),
) -> Page[RegistryEntryView]:
    filters = {"document_type": document_type, "category": category, "priority": priority, "enabled": enabled, "q": q}
    items, total = request.app.state.catalog.registry(filters, page.limit, page.offset)
    return Page(items=items, total=total, limit=page.limit, offset=page.offset)


@router.get("/registry/links", response_model=list[RegistryLinkView])
def links(request: Request) -> list[RegistryLinkView]:
    return request.app.state.catalog.links()


@router.get("/registry/{registry_id}", response_model=RegistryEntryView)
def registry_entry(registry_id: int, request: Request) -> RegistryEntryView:
    return request.app.state.catalog.registry_entry(registry_id)


@router.post("/registry", status_code=status.HTTP_201_CREATED, response_model=RegistryEntryView)
def create_entry(body: RegistryEntryCreate, request: Request) -> RegistryEntryView:
    registry_id = request.app.state.registry_entries.create(body)
    return request.app.state.catalog.registry_entry(registry_id)


@router.patch("/registry/{registry_id}", response_model=RegistryEntryView)
def update_entry(registry_id: int, body: RegistryEntryUpdate, request: Request) -> RegistryEntryView:
    request.app.state.registry_entries.update(registry_id, body)
    return request.app.state.catalog.registry_entry(registry_id)


@router.post("/registry/links/{link_id}/verify", response_model=RegistryLinkView)
def verify_link(link_id: int, body: VerifyLinkRequest, request: Request) -> RegistryLinkView:
    request.app.state.reviews.verify_link(link_id, body)
    return next(link for link in request.app.state.catalog.links() if link.id == link_id)
