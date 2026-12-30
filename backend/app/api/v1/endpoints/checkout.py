from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Response

from app.core.errors import AppError
from app.core.permissions import DB, Actor, Consumer
from app.db.session import system_scope
from app.integrations.payment import get_payment_provider
from app.models import AgentProfile, OpsCase, Quote
from app.repositories import agents as agents_repo
from app.repositories import orders as repo
from app.schemas import checkout as s
from app.schemas.common import Page, PageParams, Pincode
from app.services import (agent_spend_service, approval_service, cart_service, export_service, idempotency_service,
                          order_service, payment_service, quote_service, return_service, stock_service)
from app.services import search_service
from app.services.merchant_service import return_rule_text
from app.utils.paging import paginate

router = APIRouter()
Paging = Annotated[PageParams, Depends()]
IdempotencyKey = Annotated[str | None, Header(alias="Idempotency-Key", max_length=100)]


def _agent_use(db, quote: Quote) -> s.AgentUse | None:
    if quote.agent_profile_id is None:
        return None
    profile, approval = db.get(AgentProfile, quote.agent_profile_id), repo.approval_for_quote(db, quote.id)
    return s.AgentUse(profile_id=profile.id, name=profile.app.name, note=approval.agent_note if approval else None,
                      used_paise=agent_spend_service.used_this_month(db, profile.id),
                      monthly_limit_paise=agents_repo.current_version(db, profile).monthly_limit_paise)


def _quote_out(db, quote: Quote, changes: list[s.Change] | None = None) -> s.QuoteOut:
    order, intent = repo.order_for_quote(db, quote.id), repo.latest_intent(db, quote.id)
    old = db.get(Quote, quote.refreshed_from_id) if quote.refreshed_from_id else None
    fields = {c: getattr(quote, c) for c in (
        "id", "quote_no", "status", "merchant_id", "deliver_to", "promised_date", "goods_paise", "discount_paise",
        "coupon_code", "delivery_paise", "gst_added_paise", "gst_included_paise", "total_paise", "expires_at", "created_at")}
    first = quote.lines[0].offer
    return s.QuoteOut(
        **fields, merchant_name=quote.merchant.display_name, merchant_city=quote.merchant.city,
        product_id=first.variant.product_id, agent=_agent_use(db, quote), returns=return_rule_text(db, quote.merchant_id)[1],
        stock_age_hours=stock_service.age_hours(min(x.offer.stock_updated_at for x in quote.lines)),
        lines=[s.QuoteLineOut.model_validate(x) for x in quote.lines],
        changes=changes or (quote_service.changes_between(old, quote) if old else []),
        previous_total_paise=old.total_paise if old else None, previous_at=old.created_at if old else None,
        payment_id=intent.id if intent and quote.status == "payment_pending" else None,
        payment_failed=intent.failure_reason if intent and intent.status == "failed" else None,
        order_id=order.id if order else None)


# ---- Cart ----
@router.get("/cart", response_model=list[s.CartGroup], tags=["Cart"])
def cart(user: Consumer, db: DB, pincode: Pincode | None = None):
    return cart_service.groups(db, user, pincode)


@router.put("/cart/items", response_model=list[s.CartGroup], tags=["Cart"])
def put_in_cart(data: s.CartItemIn, user: Consumer, db: DB):
    cart_service.put(db, user, data.offer_id, data.quantity)
    db.commit()
    return cart_service.groups(db, user, None)


@router.delete("/cart/items/{offer_id}", status_code=204, tags=["Cart"])
def remove_from_cart(offer_id: UUID, user: Consumer, db: DB):
    cart_service.remove(db, user, offer_id)
    db.commit()


@router.post("/cart/checkout", response_model=list[s.QuoteOut], status_code=201, tags=["Cart"])
def cart_checkout(data: s.CartCheckout, user: Consumer, db: DB):
    """One quote for each seller. The buyer approves each one."""
    quotes = cart_service.checkout(db, user, data.deliver_to)
    db.commit()
    return [_quote_out(db, q) for q in quotes]


# ---- Quotes ----
@router.post("/quotes", response_model=s.QuoteOut, status_code=201, tags=["Quotes"])
def create_quote(data: s.QuoteCreate, user: Consumer, db: DB, key: IdempotencyKey = None):
    """Holds the price and the stock for 15 minutes."""
    result = idempotency_service.run_once(
        db, owner=f"user:{user.id}", operation="create_quote", key=key, request=data.model_dump(mode="json"),
        action=lambda: _quote_out(db, quote_service.create_quote(db, user, data.items, data.deliver_to, Actor.user(user),
                                                                 coupon_code=data.coupon)))
    if data.search_id:
        search_service.remember_choice(db, data.search_id, data.items[0].offer_id)
    db.commit()
    return result


@router.get("/quotes", response_model=Page[s.QuoteOut], tags=["Quotes"])
def quotes(user: Consumer, db: DB, paging: Paging, status: str | None = None):
    query = repo.quotes_query(user.id)
    rows, total = paginate(db, query.where(Quote.status == status) if status else query, paging)
    return Page(items=[_quote_out(db, q) for q in rows], total=total, page=paging.page, page_size=paging.page_size)


@router.get("/quotes/{quote_id}", response_model=s.QuoteOut, tags=["Quotes"])
def get_quote(quote_id: UUID, user: Consumer, db: DB):
    return _quote_out(db, quote_service.load_for_buyer(db, quote_id, user))


@router.get("/quotes/{quote_id}/changes", response_model=list[s.Change], tags=["Quotes"])
def quote_changes(quote_id: UUID, user: Consumer, db: DB):
    """What is different at the seller right now. Empty means that the quote is still exact."""
    quote = quote_service.load_for_buyer(db, quote_id, user)
    return quote_service.differences(db, quote) if quote.status in quote_service.CLOSABLE else []


@router.post("/quotes/{quote_id}/refresh", response_model=s.QuoteOut, status_code=201, tags=["Quotes"])
def refresh_quote(quote_id: UUID, user: Consumer, db: DB):
    """Makes a new quote at current prices. The old one, and an approval of it, are not valid any more."""
    old = quote_service.load_for_buyer(db, quote_id, user)
    new, changes = quote_service.refresh_quote(db, old, user)
    db.commit()
    return _quote_out(db, new, changes)


# ---- Approval and payment ----
@router.post("/quotes/{quote_id}/approve", response_model=s.PaymentOut, status_code=201, tags=["Checkout"])
def approve(quote_id: UUID, data: s.ApproveRequest, user: Consumer, db: DB, key: IdempotencyKey = None):
    """The human decision, then the payment page. An agent token gets 403 HUMAN_REQUIRED here."""
    def action():
        quote, _ = approval_service.approve(db, user, quote_id, data.approved_total_paise, data.address_id, data.payment_method)
        return payment_service.to_out(db, payment_service.start(db, user, quote))

    result = idempotency_service.run_once(db, owner=f"user:{user.id}", operation=f"approve:{quote_id}", key=key,
                                          request=data.model_dump(mode="json"), action=action)
    db.commit()
    return result


@router.post("/quotes/{quote_id}/decline", response_model=s.QuoteOut, tags=["Checkout"])
def decline(quote_id: UUID, user: Consumer, db: DB):
    """"Not now". The stock is free again at once."""
    quote = approval_service.decline(db, user, quote_id)
    db.commit()
    return _quote_out(db, quote)


@router.get("/payments/{payment_id}", response_model=s.PaymentOut, tags=["Checkout"])
def payment_status(payment_id: UUID, user: Consumer, db: DB):
    return payment_service.to_out(db, payment_service.intent_for_user(db, payment_id, user))


@router.post("/payments/{payment_id}/pretend-partner", response_model=s.PaymentOut, tags=["Checkout"])
def pretend_partner(payment_id: UUID, data: s.PartnerSimulation, user: Consumer, db: DB):
    """SIMULATED payment page. It sends the same signed messages that a real partner would send to
    /integrations/payment-events, through the same function. No money moves."""
    intent = payment_service.intent_for_user(db, payment_id, user)
    amount = intent.amount_paise + (100 if data.outcome == "wrong_amount" else 0)
    message = get_payment_provider().make_message(intent.provider_ref, "failed" if data.outcome == "failed" else "paid", amount)
    for _ in range(2 if data.send_twice else 1):
        try:
            with system_scope(db):
                payment_service.receive(db, *message)
        except AppError as exc:
            if not payment_service.is_mismatch(exc):
                raise
    db.commit()
    return payment_service.to_out(db, payment_service.intent_for_user(db, payment_id, user))


# ---- Orders ----
@router.get("/orders", response_model=Page[s.OrderOut], tags=["Orders"])
def orders(user: Consumer, db: DB, paging: Paging):
    rows, total = paginate(db, repo.orders_query(buyer_id=user.id), paging)
    return Page(items=[order_service.to_out(db, o) for o in rows], total=total, page=paging.page, page_size=paging.page_size)


@router.get("/orders/{order_id}", response_model=s.OrderOut, tags=["Orders"])
def get_order(order_id: UUID, user: Consumer, db: DB):
    return order_service.to_out(db, order_service.load(db, order_id, buyer_id=user.id))


@router.get("/orders/{order_id}/confirmation.pdf", tags=["Orders"])
def order_pdf(order_id: UUID, user: Consumer, db: DB):
    out = order_service.to_out(db, order_service.load(db, order_id, buyer_id=user.id))
    return Response(export_service.order_pdf(out), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{out.order_no}.pdf"'})


@router.post("/orders/{order_id}/cancel", response_model=s.OrderOut, tags=["Orders"])
def cancel_order(order_id: UUID, data: s.CancelRequest, user: Consumer, db: DB):
    order = order_service.load(db, order_id, buyer_id=user.id, lock=True)
    with system_scope(db):  # the refund and the seller's stock are not the buyer's rows
        order_service.cancel(db, order, data.reason, Actor.user(user), "buyer")
    db.commit()
    return order_service.to_out(db, order)


@router.post("/orders/{order_id}/returns", response_model=s.OrderOut, status_code=201, tags=["Orders"])
def request_return(order_id: UUID, data: s.ReturnCreate, user: Consumer, db: DB):
    order = order_service.load(db, order_id, buyer_id=user.id, lock=True)
    return_service.request_return(db, order, data, user)
    db.commit()
    return order_service.to_out(db, order)


@router.post("/orders/{order_id}/help", status_code=201, tags=["Orders"])
def ask_for_help(order_id: UUID, data: s.HelpRequest, user: Consumer, db: DB) -> dict[str, str]:
    """For example "It says delivered, but I have nothing". An operator looks at it."""
    order = order_service.load(db, order_id, buyer_id=user.id)
    titles = {"not_received": "Not received", "refund": "Question about a refund", "other": "Question"}
    with system_scope(db):
        db.add(OpsCase(kind="buyer_help", order_id=order.id, merchant_id=order.merchant_id,
                       title=f"{titles[data.kind]}: order {order.order_no}", details=data.text))
    db.commit()
    return {"message": "We have your message and will answer in your notifications"}
