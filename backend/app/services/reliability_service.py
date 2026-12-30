"""Merchant reliability: 100 - 3 x cancellation% - 2 x late%, never below 0.

2% cancelled and 4% late: 100 - 6 - 8 = 86. Below 20 orders the screens say "New seller".
"""
from dataclasses import dataclass
from uuid import UUID, uuid4

from sqlalchemy import case, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import system_scope
from app.models import CustomerOrder, Merchant, MerchantScore
from app.utils.time import business_today

MINIMUM_ORDERS = 20
NEW_SELLER_SCORE = 80.0  # used only for ranking, until there are 20 orders


@dataclass(frozen=True)
class Reliability:
    orders: int
    cancelled: int
    late: int

    @property
    def cancelled_pct(self) -> float:
        return 100 * self.cancelled / self.orders if self.orders else 0

    @property
    def late_pct(self) -> float:
        return 100 * self.late / self.orders if self.orders else 0

    @property
    def is_new(self) -> bool:
        return self.orders < MINIMUM_ORDERS

    @property
    def score(self) -> float:
        return score(self.cancelled_pct, self.late_pct)

    @property
    def for_ranking(self) -> float:
        return NEW_SELLER_SCORE if self.is_new else self.score

    @property
    def on_time_pct(self) -> float:
        """The share of deliveries on time. B2B sourcing uses it."""
        return NEW_SELLER_SCORE if self.is_new else round(100 - self.late_pct, 1)


def score(cancelled_pct: float, late_pct: float) -> float:
    return round(max(0.0, 100 - 3 * cancelled_pct - 2 * late_pct), 1)


def reliability_for(db: Session, merchants: list[Merchant]) -> dict[UUID, Reliability]:
    """The newest stored row per merchant. Earlier history counts until the first row exists."""
    ids = {m.id for m in merchants}
    rows = db.scalars(select(MerchantScore).where(MerchantScore.merchant_id.in_(ids))
                      .distinct(MerchantScore.merchant_id)
                      .order_by(MerchantScore.merchant_id, MerchantScore.day.desc()))
    found = {r.merchant_id: Reliability(r.orders, r.cancelled, r.late) for r in rows}
    return {m.id: found.get(m.id) or Reliability(m.history_orders, m.history_cancelled, m.history_late)
            for m in merchants}


def refresh_score(db: Session, merchant_id: UUID) -> Reliability:
    """Count again after an order ends, and store the result for today."""
    zone = get_settings().business_timezone
    late = func.coalesce(func.date(func.timezone(zone, CustomerOrder.delivered_at)), business_today()) \
        > CustomerOrder.promised_date
    by_seller = CustomerOrder.cancelled_by.in_(("merchant", "system"))
    finished = CustomerOrder.status.in_(("delivered", "returned")) | by_seller
    with system_scope(db):
        merchant = db.get(Merchant, merchant_id)
        total, cancelled, late_count = db.execute(select(
            func.count(), func.sum(case((by_seller, 1), else_=0)),
            func.sum(case((late & CustomerOrder.status.in_(("delivered", "returned")), 1), else_=0)))
            .where(CustomerOrder.merchant_id == merchant_id, finished)).one()
        result = Reliability(merchant.history_orders + total, merchant.history_cancelled + int(cancelled or 0),
                             merchant.history_late + int(late_count or 0))
        values = dict(orders=result.orders, cancelled=result.cancelled, late=result.late, score=result.score,
                      on_time_pct=round(100 - result.late_pct, 1))
        db.execute(insert(MerchantScore).values(id=uuid4(), merchant_id=merchant_id, day=business_today(), **values)
                   .on_conflict_do_update(index_elements=["merchant_id", "day"], set_=values))
    return result
