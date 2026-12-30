"""Quote, payment and order queries. Buyer and merchant filters are part of every private query."""
from datetime import date
from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.models import Approval, CustomerOrder, PaymentIntent, Quote, ReturnRequest
from app.utils.time import day_start


def quote_for_buyer(db: Session, quote_id: UUID, user_id: UUID, *, lock: bool = False) -> Quote | None:
    query = select(Quote).where(Quote.id == quote_id, Quote.buyer_user_id == user_id)
    if lock:
        query = query.with_for_update(of=Quote).execution_options(populate_existing=True)
    return db.scalar(query)


def quotes_query(user_id: UUID) -> Select:
    return select(Quote).where(Quote.buyer_user_id == user_id).order_by(Quote.created_at.desc())


def open_quote_count(db: Session, *, user_id: UUID | None = None, profile_id: UUID | None = None) -> int:
    query = select(func.count()).select_from(Quote).where(Quote.status == "open", Quote.expires_at > func.now())
    if user_id:
        query = query.where(Quote.buyer_user_id == user_id, Quote.agent_profile_id.is_(None))
    if profile_id:
        query = query.where(Quote.agent_profile_id == profile_id)
    return db.scalar(query)


def approval_for_quote(db: Session, quote_id: UUID) -> Approval | None:
    return db.scalar(select(Approval).where(Approval.quote_id == quote_id))


def order_for_quote(db: Session, quote_id: UUID) -> CustomerOrder | None:
    return db.scalar(select(CustomerOrder).where(CustomerOrder.quote_id == quote_id))


def orders_query(*, buyer_id: UUID | None = None, merchant_id: UUID | None = None, status: str | None = None,
                 text: str | None = None, by_agent: bool = False, since: date | None = None) -> Select:
    if not buyer_id and not merchant_id:
        raise ValueError("Orders must be filtered by buyer or merchant")
    query = select(CustomerOrder).order_by(CustomerOrder.created_at.desc())
    if buyer_id:
        query = query.where(CustomerOrder.buyer_user_id == buyer_id)
    if merchant_id:
        query = query.where(CustomerOrder.merchant_id == merchant_id)
    if status:
        query = query.where(CustomerOrder.status == status)
    if text:
        query = query.where(CustomerOrder.order_no.ilike(f"%{text}%"))
    if by_agent:
        query = query.where(CustomerOrder.agent_profile_id.is_not(None))
    if since:
        query = query.where(CustomerOrder.created_at >= day_start(since))
    return query


def returns_for_order(db: Session, order_id: UUID) -> list[ReturnRequest]:
    return list(db.scalars(select(ReturnRequest).where(ReturnRequest.order_id == order_id)
                           .order_by(ReturnRequest.created_at)))


def latest_intent(db: Session, quote_id: UUID) -> PaymentIntent | None:
    return db.scalar(select(PaymentIntent).where(PaymentIntent.quote_id == quote_id)
                     .order_by(PaymentIntent.created_at.desc()).limit(1))


def lock_intent(db: Session, intent_id: UUID) -> PaymentIntent | None:
    return db.scalar(select(PaymentIntent).where(PaymentIntent.id == intent_id)
                     .with_for_update().execution_options(populate_existing=True))
