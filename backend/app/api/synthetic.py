from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.crud import (
    get_synthetic_summary,
    list_claims,
    list_customers,
    list_policies,
    list_watchlist_records,
)
from app.database.session import get_db
from app.schemas.synthetic import (
    ClaimRead,
    CustomerRead,
    PolicyRead,
    SyntheticSummaryResponse,
    WatchlistRead,
)

router = APIRouter(prefix="/api/synthetic", tags=["synthetic-data"])


@router.get("/summary", response_model=SyntheticSummaryResponse)
def synthetic_summary(db: Session = Depends(get_db)) -> SyntheticSummaryResponse:
    """Return record counts confirming synthetic test dataset availability."""
    return get_synthetic_summary(db)


@router.get("/customers", response_model=list[CustomerRead])
def get_synthetic_customers(
    limit: int = Query(default=25, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[CustomerRead]:
    return list_customers(db, limit=limit, offset=offset)


@router.get("/policies", response_model=list[PolicyRead])
def get_synthetic_policies(
    customer_id: int | None = Query(default=None),
    limit: int = Query(default=25, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[PolicyRead]:
    return list_policies(db, customer_id=customer_id, limit=limit, offset=offset)


@router.get("/claims", response_model=list[ClaimRead])
def get_synthetic_claims(
    status: str | None = Query(default=None),
    limit: int = Query(default=25, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[ClaimRead]:
    return list_claims(db, status=status, limit=limit, offset=offset)


@router.get("/watchlist", response_model=list[WatchlistRead])
def get_synthetic_watchlist(
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[WatchlistRead]:
    return list_watchlist_records(db, limit=limit, offset=offset)
