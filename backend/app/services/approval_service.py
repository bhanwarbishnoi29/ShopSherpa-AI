"""The human decision. Only the buyer's own session can reach it; the agent gateway never calls it."""
from uuid import UUID

from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError, conflict, invalid
from app.core.permissions import Actor
from app.models import Address, AgentProfile, Approval, AppUser, Quote
from app.repositories import orders as repo
from app.services import audit_service, quote_service
from app.services.merchant_service import return_rule_text
from app.utils.time import utcnow


def request_by_agent(db: Session, quote: Quote, profile_id: UUID, note: str | None) -> Approval:
    approval = repo.approval_for_quote(db, quote.id)
    if approval is None:
        approval = Approval(quote_id=quote.id, requested_by_profile_id=profile_id, amount_paise=quote.total_paise,
                            agent_note=note)
        db.add(approval)
        db.flush()
        audit_service.record(db, Actor("agent", profile_id, quote.org_id), "approval.requested", "quote", quote.id,
                             {"amount_paise": quote.total_paise})
    return approval


def approve(db: Session, user: AppUser, quote_id: UUID, approved_total_paise: int, address_id: UUID,
            payment_method: str) -> tuple[Quote, Address]:
    """Valid for exactly this amount, this seller and these items."""
    quote = quote_service.load_for_buyer(db, quote_id, user)
    if quote.status == "expired":
        raise conflict("QUOTE_EXPIRED", "This quote has expired. Ask for a new one", {"refresh": f"/quotes/{quote.id}/refresh"})
    if quote.status not in quote_service.CLOSABLE:
        raise conflict("QUOTE_CLOSED", "This request was already answered" if quote.status != "payment_pending"
                       else "A payment for this quote is on its way", {"status": quote.status})
    changes = quote_service.differences(db, quote)
    if changes:
        first = changes[0]
        raise AppError(409, "PRICE_CHANGED", f"{first.label} changed from {first.old} to {first.new} after your quote.",
                       {"changes": [c.model_dump() for c in changes]}, "quote.total", "approve the new total to continue")
    if approved_total_paise != quote.total_paise:
        raise conflict("TOTAL_MISMATCH", "The amount you approved is not the quote total")
    address = db.scalar(select(Address).where(Address.id == address_id, Address.user_id == user.id))
    if address is None or address.pincode != quote.deliver_to:
        raise invalid("ADDRESS_MISMATCH", f"Choose an address with the PIN code {quote.deliver_to}", "address_id")

    approval = _decide(db, quote, user, "approved")
    approval.address_id, approval.payment_method = address.id, payment_method
    approval.snapshot = snapshot(db, quote)
    quote.status = "approved"
    db.flush()
    return quote, address


def decline(db: Session, user: AppUser, quote_id: UUID) -> Quote:
    """"Not now": the stock is free at once, and the agent is told "declined"."""
    quote = quote_service.load_for_buyer(db, quote_id, user)
    if quote.status not in quote_service.CLOSABLE:
        raise conflict("QUOTE_CLOSED", "This request was already answered", {"status": quote.status})
    _decide(db, quote, user, "rejected")
    quote_service.close_quote(db, quote, "rejected")
    return quote


def _decide(db: Session, quote: Quote, user: AppUser, status: str) -> Approval:
    approval = repo.approval_for_quote(db, quote.id)
    if approval is None:
        approval = Approval(quote_id=quote.id, amount_paise=quote.total_paise)
        db.add(approval)
    approval.status, approval.decided_by_user_id, approval.decided_at = status, user.id, utcnow()
    db.flush()
    audit_service.record(db, Actor.user(user), f"approval.{status}", "quote", quote.id,
                         {"amount_paise": quote.total_paise})
    return approval


def snapshot(db: Session, quote: Quote) -> dict:
    """A copy of what the page showed at the moment of approval."""
    profile = db.get(AgentProfile, quote.agent_profile_id) if quote.agent_profile_id else None
    return jsonable_encoder({
        "seller": quote.merchant.display_name, "total_paise": quote.total_paise, "delivery_paise": quote.delivery_paise,
        "discount_paise": quote.discount_paise, "arrives": quote.promised_date, "returns": return_rule_text(db, quote.merchant_id)[1],
        "prepared_by": profile.app.name if profile else None, "content_hash": quote.content_hash,
        "items": [{"title": x.title, "quantity": x.quantity, "unit_price_paise": x.unit_price_paise,
                   "facts": {a.name: a.value for a in x.offer.variant.attributes}} for x in quote.lines]})
