"""The six agent tools. Each one is a thin wrapper around the same services the website uses.

There is deliberately no tool to approve, pay, change an address, change limits or read other orders.
What does not exist cannot be misused.
"""
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.context import AgentContext, refuse
from app.core.config import get_settings
from app.core.errors import conflict, invalid, not_found
from app.models import Address, CustomerOrder, Offer
from app.repositories import agents as agents_repo
from app.repositories import catalogue
from app.repositories import orders as orders_repo
from app.schemas import agents as s
from app.schemas.checkout import QuoteItem
from app.schemas.search import OfferResult, ParseResponse
from app.services import (agent_spend_service, approval_service, idempotency_service, pricing_service, quote_service,
                          reliability_service, rfq_service, search_service)
from app.services import stock_service as stock
from app.utils.time import utcnow


def rupees(paise: int) -> Decimal:
    return (Decimal(paise) / 100).quantize(Decimal("0.01"))


def _agent_offer(r: OfferResult, ranked: bool = True) -> s.AgentOffer:
    return s.AgentOffer(
        offer_id=r.offer_id, category=r.category, attributes=r.attributes, not_confirmed_by_seller=r.unconfirmed,
        merchant_content={"title": r.title, "brand": r.brand, "variant": r.variant_name, "seller": r.merchant_name},
        quantity=r.quantity, unit_price=rupees(r.unit_price_paise),
        delivery=None if r.delivery_paise is None else rupees(r.delivery_paise), landed_cost=rupees(r.landed_cost_paise),
        arrives=r.promised_date, available=r.available_qty >= r.quantity, stock_age_min=round(r.stock_age_hours * 60),
        can_quote=r.can_quote, score=r.score if ranked else None,
        why={"for": r.why_for, "against": r.why_against} if ranked else None)


def search_offers(db: Session, ctx: AgentContext, args: s.SearchOffersArgs, key: str | None) -> s.AgentSearchResult:
    """Agents send filters directly. Sentences are for people."""
    if args.filters.category:
        ctx.check_category(db, args.filters.category)
    found = search_service.search(db, ParseResponse(filters=args.filters, mode="patterns"), agent_profile_id=ctx.profile.id,
                                  allowed_categories=ctx.allowed_categories(db), limit=args.limit)
    return s.AgentSearchResult(
        offers=[_agent_offer(r) for r in found.results], ranking_version=found.ranking_version, message=found.message,
        left_out=[{"offer_id": o.offer_id, "reason": ", ".join(o.reasons)} for o in found.left_out])


def _load_offer(db: Session, ctx: AgentContext, offer_id) -> Offer:
    offer = db.get(Offer, offer_id)
    if (offer is None or offer.status != "active" or offer.merchant.status != "active" or not offer.price_includes_gst
            or offer.stock_updated_at <= stock.oldest_visible()):
        raise not_found("Offer")
    ctx.check_category(db, offer.variant.product.category.slug)
    return offer


def get_offer(db: Session, ctx: AgentContext, args: s.GetOfferArgs, key: str | None) -> s.AgentOffer:
    offer = _load_offer(db, ctx, args.offer_id)
    rule = None
    if args.deliver_to:
        rules = catalogue.delivery_rules(db, {offer.merchant_id})[offer.merchant_id]
        rule = pricing_service.find_delivery_rule(rules, args.deliver_to, offer)
    reliability = reliability_service.reliability_for(db, [offer.merchant])[offer.merchant_id]
    return _agent_offer(search_service.build_result(offer, args.quantity, rule, reliability, {}), ranked=False)


def create_quote(db: Session, ctx: AgentContext, args: s.CreateQuoteArgs, key: str | None) -> s.AgentQuote:
    def action() -> s.AgentQuote:
        offer = _load_offer(db, ctx, args.offer_id)
        limit = get_settings().agent_max_open_quotes
        if orders_repo.open_quote_count(db, profile_id=ctx.profile.id) >= limit:
            raise refuse("TOO_MANY_OPEN_QUOTES", f"An agent may hold at most {limit} open quotes", 429)
        quote = quote_service.create_quote(db, ctx.buyer, [QuoteItem(offer_id=args.offer_id, quantity=args.quantity)],
                                           _pincode(db, ctx, args), ctx.actor, ctx.profile.id)
        # Checked on the real total. A refusal rolls the quote and its reservation back.
        ctx.may_request(db, quote.total_paise)
        return s.AgentQuote(
            quote_id=quote.id, quote_no=quote.quote_no, total=rupees(quote.total_paise), arrives=quote.promised_date,
            lines=[{"name": "item", "amount": rupees(quote.goods_paise)}, {"name": "delivery", "amount": rupees(quote.delivery_paise)}],
            stock_confirmed=stock.freshness(offer.stock_updated_at) == "fresh", expires_at=quote.expires_at,
            next_step="request_approval")

    saved = idempotency_service.run_once(db, owner=f"agent:{ctx.profile.id}", operation="create_quote", key=key,
                                         request=args.model_dump(mode="json"), action=action)
    return s.AgentQuote.model_validate(saved)


def _pincode(db: Session, ctx: AgentContext, args: s.CreateQuoteArgs) -> str:
    if args.deliver_to:
        return args.deliver_to
    address = db.scalar(select(Address).where(Address.user_id == ctx.buyer.id, Address.label.ilike(args.address_label)))
    if address is None:
        raise invalid("UNKNOWN_ADDRESS", "The buyer has no address with this name", "address_label")
    return address.pincode


_STATUS = {"pending": "approval_required", "rejected": "declined", "expired": "expired", "approved": "approved"}


def request_approval(db: Session, ctx: AgentContext, args: s.RequestApprovalArgs, key: str | None) -> s.AgentApproval:
    """Sends the quote to the buyer. Calling it again for the same quote only reads the answer."""
    quote = orders_repo.quote_for_buyer(db, args.quote_id, ctx.buyer.id, lock=True)
    if quote is None or quote.agent_profile_id != ctx.profile.id:
        raise not_found("Quote")
    if quote.status in quote_service.CLOSABLE and quote.expires_at <= utcnow():
        quote_service.close_quote(db, quote, "expired")
    approval = orders_repo.approval_for_quote(db, quote.id)
    if approval is None:
        if quote.status != "open":
            raise conflict("QUOTE_EXPIRED", "This quote has ended. Create a new one")
        limit = get_settings().agent_approval_requests_per_hour
        if agents_repo.new_requests_since(db, ctx.profile.id, 60) >= limit:
            raise refuse("TOO_MANY_REQUESTS", f"An agent may ask the buyer at most {limit} times an hour", 429)
        ctx.may_request(db, quote.total_paise)
        agent_spend_service.open_request(db, quote)
        approval = approval_service.request_by_agent(db, quote, ctx.profile.id, ctx.purpose)
        _tell_buyer(db, ctx, quote)
    order = orders_repo.order_for_quote(db, quote.id)
    return s.AgentApproval(
        status="approved_and_paid" if order else _STATUS[approval.status], order_id=order.id if order else None,
        approval_url=f"{get_settings().cors_origin_list[0]}/approve/{quote.id}", expires_at=quote.expires_at,
        month={"limit": rupees(ctx.rules.monthly_limit_paise),
               "used_and_open": rupees(agent_spend_service.used_this_month(db, ctx.profile.id))})


def _tell_buyer(db: Session, ctx: AgentContext, quote) -> None:
    from app.services.notification_service import notify
    from app.utils.money import format_inr
    notify(db, ctx.buyer.org_id, "approval", f"{ctx.profile.app.name} asks for your approval: {format_inr(quote.total_paise)}",
           quote.lines[0].title, f"/approve/{quote.id}")


def get_order_status(db: Session, ctx: AgentContext, args: s.OrderStatusArgs, key: str | None) -> s.AgentOrder:
    order = db.scalar(select(CustomerOrder).where(CustomerOrder.id == args.order_id,
                                                  CustomerOrder.agent_profile_id == ctx.profile.id))
    if order is None:
        raise not_found("Order")  # includes the buyer's other orders, which this agent did not place
    return s.AgentOrder(order_id=order.id, order_no=order.order_no, status=order.status, total=rupees(order.total_paise),
                        arrives=order.promised_date)


def create_rfq_draft(db: Session, ctx: AgentContext, args: s.DraftRfqArgs, key: str | None) -> s.AgentRfqDraft:
    def action() -> s.AgentRfqDraft:
        rfq = rfq_service.create_agent_draft(db, ctx.buyer, args, ctx.profile.id)
        return s.AgentRfqDraft(rfq_id=rfq.id, rfq_no=rfq.rfq_no, status=rfq.status,
                               message="Saved as a draft. A person must check it, choose suppliers and send it")

    saved = idempotency_service.run_once(db, owner=f"agent:{ctx.profile.id}", operation="create_rfq_draft", key=key,
                                         request=args.model_dump(mode="json"), action=action)
    return s.AgentRfqDraft.model_validate(saved)


@dataclass(frozen=True)
class Tool:
    name: str
    scope: str
    description: str
    args: type[BaseModel]
    run: Callable
    changes_something: bool = False


TOOLS = {t.name: t for t in (
    Tool("search_offers", "catalogue.read", "Finds offers by filters, inside the allowed categories",
         s.SearchOffersArgs, search_offers),
    Tool("get_offer", "catalogue.read", "Details of one offer", s.GetOfferArgs, get_offer),
    Tool("create_quote", "quote.create", "Fresh price and a 15 minute reservation", s.CreateQuoteArgs, create_quote, True),
    Tool("request_approval", "order.request", "Sends the quote to the buyer. Call it again to read the answer",
         s.RequestApprovalArgs, request_approval, True),
    Tool("get_order_status", "order.read_own", "Status of an order made by this agent", s.OrderStatusArgs, get_order_status),
    Tool("create_rfq_draft", "rfq.draft", "Drafts a business request. Draft only", s.DraftRfqArgs, create_rfq_draft, True),
)}
