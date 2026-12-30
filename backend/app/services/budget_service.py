"""Company budgets, and the rule against splitting one need into several small orders."""
from datetime import date, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Award, OrgBudget, PurchaseOrder, Rfq
from app.schemas.b2b import BudgetIn, BudgetOut
from app.services.match_service import clean
from app.utils.time import business_today, utcnow

SPLIT_DAYS = 14


def save(db: Session, org_id: UUID, data: BudgetIn) -> None:
    row = db.scalar(select(OrgBudget).where(OrgBudget.org_id == org_id, OrgBudget.category == data.category))
    if row is None:
        db.add(OrgBudget(org_id=org_id, category=data.category, amount_paise=data.amount_paise))
    else:
        row.amount_paise = data.amount_paise
    db.flush()


def used(db: Session, org_id: UUID, category: str) -> int:
    start = date(business_today().year, 1, 1)
    return int(db.scalar(select(func.coalesce(func.sum(PurchaseOrder.total_paise), 0)).join(Rfq, Rfq.id == PurchaseOrder.rfq_id)
                         .where(PurchaseOrder.org_id == org_id, Rfq.budget_category == category,
                                PurchaseOrder.created_at >= start)))


def all_budgets(db: Session, org_id: UUID) -> list[BudgetOut]:
    out = []
    for row in db.scalars(select(OrgBudget).where(OrgBudget.org_id == org_id).order_by(OrgBudget.category)):
        spent = used(db, org_id, row.category)
        out.append(BudgetOut(category=row.category, amount_paise=row.amount_paise, used_paise=spent,
                             left_paise=row.amount_paise - spent))
    return out


def left_for(db: Session, rfq: Rfq) -> BudgetOut | None:
    return next((b for b in all_budgets(db, rfq.org_id) if b.category == rfq.budget_category), None)


def same_item_total(db: Session, rfq: Rfq) -> int:
    """What the company decided to buy of the same item in the last 14 days, without this request."""
    since = utcnow() - timedelta(days=SPLIT_DAYS)
    awards = db.scalars(select(Award).join(Rfq, Rfq.id == Award.rfq_id).where(
        Rfq.org_id == rfq.org_id, Rfq.id != rfq.id, Award.status != "rejected", Award.created_at > since)).all()
    total = 0
    for award in awards:
        other = db.get(Rfq, award.rfq_id)
        if clean(other.line.description) == clean(rfq.line.description):
            total += award.quote_version.total_paise
    return total
