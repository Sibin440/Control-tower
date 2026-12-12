from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.agent import Agent
from app.models.domain import Claim, Customer, Policy, WatchlistRecord
from app.models.user import User
from app.schemas.synthetic import SyntheticSummaryResponse


def get_synthetic_summary(db: Session) -> SyntheticSummaryResponse:
    """Return record counts across core operational and synthetic tables."""
    return SyntheticSummaryResponse(
        users=db.query(User).count(),
        agents=db.query(Agent).count(),
        customers=db.query(Customer).count(),
        policies=db.query(Policy).count(),
        claims=db.query(Claim).count(),
        watchlist_records=db.query(WatchlistRecord).count(),
        is_synthetic_only=True,
    )


def list_customers(db: Session, limit: int = 50, offset: int = 0) -> list[Customer]:
    return db.query(Customer).order_by(Customer.id.asc()).offset(offset).limit(limit).all()


def list_policies(
    db: Session, customer_id: int | None = None, limit: int = 50, offset: int = 0
) -> list[Policy]:
    query = db.query(Policy)
    if customer_id is not None:
        query = query.filter(Policy.customer_id == customer_id)
    return query.order_by(Policy.id.asc()).offset(offset).limit(limit).all()


def list_claims(
    db: Session, status: str | None = None, limit: int = 50, offset: int = 0
) -> list[Claim]:
    query = db.query(Claim)
    if status:
        query = query.filter(Claim.status == status)
    return query.order_by(Claim.id.asc()).offset(offset).limit(limit).all()


def list_watchlist_records(
    db: Session, limit: int = 50, offset: int = 0
) -> list[WatchlistRecord]:
    return (
        db.query(WatchlistRecord)
        .order_by(WatchlistRecord.id.asc())
        .offset(offset)
        .limit(limit)
        .all()
    )
