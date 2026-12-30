from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AppUser, Merchant, UserSession


def user_by_email(db: Session, email: str) -> AppUser | None:
    return db.scalar(select(AppUser).where(AppUser.email == email.lower()))


def session_by_hash(db: Session, token_hash: str) -> UserSession | None:
    return db.scalar(select(UserSession).where(UserSession.token_hash == token_hash))


def users_in_org(db: Session, org_id: UUID) -> list[AppUser]:
    return list(db.scalars(select(AppUser).where(AppUser.org_id == org_id).order_by(AppUser.full_name)))


def merchant_for_org(db: Session, org_id: UUID) -> Merchant | None:
    return db.scalar(select(Merchant).where(Merchant.org_id == org_id))


def list_merchants(db: Session, *, status: str | None = None, b2b_only: bool = False) -> list[Merchant]:
    query = select(Merchant).order_by(Merchant.display_name)
    if status:
        query = query.where(Merchant.status == status)
    if b2b_only:
        query = query.where(Merchant.supplies_b2b)
    return list(db.scalars(query))


def count(db: Session, query) -> int:
    return db.scalar(select(func.count()).select_from(query.order_by(None).subquery())) or 0
