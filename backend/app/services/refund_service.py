"""Refunds: approved -> sent_to_partner -> completed. Never more than was paid."""
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import invalid
from app.core.permissions import SYSTEM
from app.integrations.payment import get_payment_provider
from app.models import AppUser, OpsCase, PaymentIntent, Quote, Refund
from app.repositories import orders as repo
from app.services import agent_spend_service, audit_service, notification_service
from app.utils.money import format_inr

MAX_ATTEMPTS = 3


def create(db: Session, intent_id: UUID, amount_paise: int, reason: str, return_request_id: UUID | None = None) -> Refund:
    intent = repo.lock_intent(db, intent_id)
    possible = intent.amount_paise - intent.refunded_paise
    if amount_paise > possible:
        raise invalid("REFUND_TOO_HIGH", f"Only {format_inr(possible)} can still be refunded", "amount",
                      {"possible_paise": possible})
    refund = Refund(payment_intent_id=intent.id, return_request_id=return_request_id, amount_paise=amount_paise,
                    reason=reason[:300], status="approved", attempts=0)
    intent.refunded_paise += amount_paise
    db.add(refund)
    db.flush()
    _send(db, refund, intent)
    return refund


def _send(db: Session, refund: Refund, intent: PaymentIntent) -> None:
    refund.attempts += 1
    try:
        refund.provider_ref = get_payment_provider().refund(intent.provider_ref, refund.amount_paise)
        refund.status = "sent_to_partner"
    except Exception:  # any partner problem: try again later, then a person looks at it
        refund.status = "failed" if refund.attempts >= MAX_ATTEMPTS else "approved"
        if refund.status == "failed":
            db.add(OpsCase(kind="refund_failed", title=f"Refund of {format_inr(refund.amount_paise)} failed",
                           details=refund.reason))
    db.flush()


def work_on_open(db: Session) -> int:
    """Background job: send waiting refunds again, and ask the partner which ones have arrived."""
    done = 0
    rows = db.scalars(select(Refund).where(Refund.status.in_(("approved", "sent_to_partner")))
                      .with_for_update(skip_locked=True).limit(200)).all()
    for refund in rows:
        intent = db.get(PaymentIntent, refund.payment_intent_id)
        if refund.status == "approved":
            _send(db, refund, intent)
        elif get_payment_provider().refund_done(refund.provider_ref):
            refund.status = "completed"
            done += 1
            if intent.refunded_paise == intent.amount_paise and intent.status == "succeeded":
                intent.status = "refunded"
            quote, buyer = db.get(Quote, intent.quote_id), db.get(AppUser, intent.user_id)
            agent_spend_service.refunded(db, quote.id, refund.amount_paise)
            notification_service.notify(db, buyer.org_id, "refund",
                                        f"{format_inr(refund.amount_paise)} has been refunded (simulated)", refund.reason)
            audit_service.record(db, SYSTEM, "refund.completed", "refund", refund.id,
                                 {"amount_paise": refund.amount_paise}, org_id=buyer.org_id)
    db.flush()
    return done
