"""Monthly agent spending. Money counts while a request is open and after ordering (spent)."""
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models import AgentSpend, Quote
from app.utils.time import month_key


def used_this_month(db: Session, profile_id: UUID) -> int:
    return int(db.scalar(select(func.coalesce(func.sum(AgentSpend.amount_paise), 0)).where(
        AgentSpend.profile_id == profile_id, AgentSpend.month == month_key(),
        AgentSpend.status.in_(("open", "spent")))))


def open_request(db: Session, quote: Quote) -> None:
    db.add(AgentSpend(profile_id=quote.agent_profile_id, quote_id=quote.id, month=month_key(),
                      amount_paise=quote.total_paise))
    db.flush()


def release(db: Session, quote_id: UUID) -> None:
    db.execute(update(AgentSpend).where(AgentSpend.quote_id == quote_id).values(status="released"))


def mark_spent(db: Session, quote: Quote) -> None:
    if not quote.agent_profile_id:
        return
    spend = db.scalar(select(AgentSpend).where(AgentSpend.quote_id == quote.id))
    if spend is None:  # the buyer accepted the agent's quote before the agent asked for approval
        open_request(db, quote)
        spend = db.scalar(select(AgentSpend).where(AgentSpend.quote_id == quote.id))
    spend.status = "spent"


def refunded(db: Session, quote_id: UUID, amount_paise: int) -> None:
    """The month total falls only when a refund is complete."""
    spend = db.scalar(select(AgentSpend).where(AgentSpend.quote_id == quote_id))
    if spend and spend.status == "spent":
        spend.amount_paise = max(0, spend.amount_paise - amount_paise)
        if spend.amount_paise == 0:
            spend.status = "released"
        db.flush()
