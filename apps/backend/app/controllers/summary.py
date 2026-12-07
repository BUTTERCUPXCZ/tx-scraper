from fastapi import APIRouter, Request

from app.dto.catalog import DashboardSummary

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard/summary", response_model=DashboardSummary)
def summary(request: Request) -> DashboardSummary:
    return request.app.state.catalog.summary()
