"""Payments. An order is created only by the partner's signed message, never by the buyer's browser."""
import json
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.crypto import signature_ok
from app.core.errors import AppError, invalid, not_found
from app.core.permissions import SYSTEM
from app.integrations.payment import get_payment_provider
from app.models import AppUser, CustomerOrder, OpsCase, PaymentEvent, PaymentIntent, Quote
from app.repositories import orders as repo
from app.schemas.checkout import PaymentMessage, PaymentOut
from app.services import audit_service, notification_service, order_service, quote_service, refund_service
from app.utils.money import format_inr
from app.utils.time import utcnow

QUIET_MINUTES = 10


def start(db: Session, user: AppUser, quote: Quote) -> PaymentIntent:
    """The quote is approved and locked by the caller."""
    provider = get_payment_provider()
    intent = PaymentIntent(quote_id=quote.id, user_id=user.id, amount_paise=quote.total_paise, refunded_paise=0,
                           provider=provider.name, provider_ref=provider.create(quote.total_paise))
    db.add(intent)
    quote.status = "payment_pending"
    db.flush()
    return intent


def receive(db: Session, body: bytes, timestamp: str | None, signature: str | None) -> tuple[CustomerOrder | None, bool]:
    """Returns the order (if there is one) and whether this message was new. The caller uses the system scope."""
    if not signature_ok(get_settings().partner_webhook_secret, timestamp, body, signature):
        raise AppError(401, "BAD_SIGNATURE", "The signature is wrong or the message is older than five minutes")
    try:
        message = PaymentMessage.model_validate(json.loads(body))
        amount = int(Decimal(message.amount) * 100)
    except (ValueError, InvalidOperation) as exc:
        raise invalid("INVALID_MESSAGE", "The message is not complete") from exc
    intent = db.scalar(select(PaymentIntent).where(PaymentIntent.provider_ref == message.payment_id))
    if intent is None:
        raise not_found("Payment")
    # Lock the quote before the payment, in the same order as everywhere else. The event row comes after it,
    # because its foreign key also locks the payment.
    quote = db.scalar(select(Quote).where(Quote.id == intent.quote_id).with_for_update(of=Quote)
                      .execution_options(populate_existing=True))
    is_new = db.scalar(insert(PaymentEvent).values(
        provider_event_id=message.event_id, intent_id=intent.id, event_type=message.status,
        payload={"amount": message.amount}).on_conflict_do_nothing().returning(PaymentEvent.id))
    if not is_new:
        return repo.order_for_quote(db, intent.quote_id), False
    intent = repo.lock_intent(db, intent.id)
    if message.status == "paid":
        _paid(db, quote, intent, amount)
    elif intent.status == "pending":
        _failed(db, quote, intent, "Declined by the bank")
    return repo.order_for_quote(db, intent.quote_id), True


def _paid(db: Session, quote: Quote, intent: PaymentIntent, amount: int) -> None:
    if intent.status not in ("pending", "failed"):
        return  # a second message about a finished payment changes nothing
    if amount != intent.amount_paise:
        intent.status, intent.failure_reason = "mismatch", f"The partner reported {format_inr(amount)}"
        quote_service.close_quote(db, quote, "cancelled")
        db.add(OpsCase(kind="payment_mismatch", title=f"Payment amount does not match quote {quote.quote_no}",
                       details=f"Approved {format_inr(intent.amount_paise)}, partner reported {format_inr(amount)}"))
        notification_service.notify(db, quote.org_id, "payment", "We are checking your payment",
                                    "The amount from the bank is not the approved amount. No order was made.")
        audit_service.record(db, SYSTEM, "payment.mismatch", "payment_intent", intent.id, org_id=quote.org_id)
        raise _Mismatch()
    intent.status, intent.failure_reason = "succeeded", None
    db.flush()
    audit_service.record(db, SYSTEM, "payment.succeeded", "payment_intent", intent.id,
                         {"amount_paise": intent.amount_paise}, org_id=quote.org_id)
    if quote.status == "payment_pending":
        order_service.create_from_quote(db, quote, intent)
        return
    # The money arrived after the stock was given back.
    refund_service.create(db, intent.id, intent.amount_paise, "The payment arrived after the offer had ended")
    notification_service.notify(db, quote.org_id, "payment", "Your money is on its way back",
                                "The payment arrived after the offer had ended, so no order was made.")


class _Mismatch(AppError):
    """Raised after the case is stored, so the endpoint must commit before it answers."""
    def __init__(self):
        super().__init__(422, "AMOUNT_MISMATCH", "The amount is not the approved total. No order was created")


def is_mismatch(error: AppError) -> bool:
    return isinstance(error, _Mismatch)


def _failed(db: Session, quote: Quote, intent: PaymentIntent, reason: str) -> None:
    """The approval and the reservation stay valid for the rest of the 15 minutes."""
    intent.status, intent.failure_reason = "failed", reason
    if quote.status == "payment_pending":
        quote.status = "approved"
        if quote.expires_at <= utcnow():
            quote_service.close_quote(db, quote, "expired")
    audit_service.record(db, SYSTEM, "payment.failed", "payment_intent", intent.id, {"reason": reason}, org_id=quote.org_id)


def check_quiet_payments(db: Session) -> int:
    """Background job: no message for ten minutes, so ask the partner instead of guessing."""
    rows = db.scalars(select(PaymentIntent).where(PaymentIntent.status == "pending", PaymentIntent.created_at
                                                  < utcnow() - timedelta(minutes=QUIET_MINUTES)).limit(100)).all()
    for row in rows:
        if get_payment_provider().ask_status(row.provider_ref) == "failed":
            quote = db.scalar(select(Quote).where(Quote.id == row.quote_id).with_for_update(of=Quote))
            _failed(db, quote, repo.lock_intent(db, row.id), "The payment was not finished")
    return len(rows)


def intent_for_user(db: Session, intent_id: UUID, user: AppUser) -> PaymentIntent:
    intent = db.scalar(select(PaymentIntent).where(PaymentIntent.id == intent_id, PaymentIntent.user_id == user.id)
                       .execution_options(populate_existing=True))
    if intent is None:
        raise not_found("Payment")
    return intent


def to_out(db: Session, intent: PaymentIntent) -> PaymentOut:
    order = repo.order_for_quote(db, intent.quote_id)
    text = "We are checking your payment" if intent.status in ("pending", "mismatch") else None
    fields = {c: getattr(intent, c) for c in ("id", "quote_id", "status", "amount_paise", "provider", "failure_reason")}
    return PaymentOut(**fields, redirect_url=get_payment_provider().page_url(str(intent.id)), message=text,
                      order_id=order.id if order else None, order_no=order.order_no if order else None)
