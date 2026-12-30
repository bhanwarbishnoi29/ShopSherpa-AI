"""Find offers in PostgreSQL, price them with the pricing service, and rank them with the fixed formula.

Two steps: filters are strict, then the rest is sorted. What a filter removed is shown separately.
"""
from collections import Counter
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import DeliveryRule, Offer, SearchResult, SearchSession
from app.repositories import catalogue
from app.schemas.search import LeftOut, OfferResult, ParseResponse, SearchFilters, SearchResponse
from app.services import pricing_service as pricing
from app.services import stock_service as stock
from app.services.ranking_service import RANKING_VERSION, Candidate, score_all
from app.services.reliability_service import Reliability, reliability_for
from app.utils.money import format_inr, rupees_to_paise

_FRESH_POINTS = {"fresh": "stock is fresh", "aging": "stock to be confirmed"}


def build_result(offer: Offer, quantity: int, rule: DeliveryRule | None, reliability: Reliability,
                 return_rules: dict[UUID, str]) -> OfferResult:
    price = pricing.price_offer(offer, quantity, rule)
    variant, product = offer.variant, offer.variant.product
    fresh = stock.freshness(offer.stock_updated_at)
    return OfferResult(
        offer_id=offer.id, product_id=product.id, variant_id=variant.id, title=product.title, brand=product.brand,
        variant_name=variant.name, category=product.category.slug, image_file_id=product.shown_image_id,
        attributes={a.name: a.value for a in variant.attributes},
        unconfirmed=[a.name for a in variant.attributes if a.status == "suggested"],
        merchant_id=offer.merchant_id, merchant_name=offer.merchant.display_name,
        reliability=None if reliability.is_new else reliability.score, returns=return_rules.get(offer.merchant_id, ""),
        is_demo=product.is_demo, unit_price_paise=pricing.unit_price_for(offer, quantity),
        list_price_paise=offer.price_paise, mrp_paise=offer.mrp_paise, quantity=quantity, goods_paise=price.goods_paise,
        delivery_paise=price.delivery_paise if rule else None, gst_added_paise=price.gst_added_paise,
        landed_cost_paise=price.total_paise, delivery_known=rule is not None,
        promised_date=pricing.arrival(offer, rule) if rule else None,
        delivery_days=offer.merchant.packing_days + rule.days if rule else None,
        available_qty=offer.available_qty, moq=offer.moq, stock_age_hours=stock.age_hours(offer.stock_updated_at),
        stock_freshness=fresh, can_quote=fresh != "too_old" and offer.available_qty >= quantity >= offer.moq,
        score=reliability.for_ranking, parts={}, why_for="", why_against="")


def rank(results: list[OfferResult], filters: SearchFilters | None) -> list[OfferResult]:
    """Offers with confirmed facts come first, then the score decides. The same input gives the same order."""
    asked = {a.name for a in filters.attributes} if filters else set()
    deadline = filters.deliver_by if filters else None
    candidates = []
    for r in results:
        confirmed = asked - set(r.unconfirmed)
        candidates.append(Candidate(
            match=1.0 if not asked else (len(confirmed) + 0.5 * (len(asked) - len(confirmed))) / len(asked),
            landed_paise=r.landed_cost_paise, freshness=r.stock_freshness, reliability=r.score,
            in_time=deadline is None or (r.promised_date is not None and r.promised_date <= deadline)))
    for result, parts in zip(results, score_all(candidates)):
        result.score, result.parts = parts.total, parts.rounded()
    return sorted(results, key=lambda r: (not r.can_quote, bool(asked & set(r.unconfirmed)), -r.score,
                                          r.landed_cost_paise, str(r.offer_id)))


def _explain(results: list[OfferResult], left_out: list[LeftOut]) -> None:
    """One advantage and one disadvantage per offer, always with real numbers."""
    if not results:
        return
    lowest = min(r.landed_cost_paise for r in results)
    fastest = min((r.promised_date for r in results if r.promised_date), default=None)
    for r in results:
        cheap, quick = r.landed_cost_paise == lowest, r.promised_date is not None and r.promised_date == fastest
        good = [t for ok, t in ((r is results[0] and r.stock_freshness == "fresh", "Fits everything, stock is fresh"),
                                (cheap, "Lowest full cost"), (quick, f"Arrives first, on {r.promised_date:%a %d %b}"
                                                              if quick else ""),
                                (r.stock_freshness == "fresh", "Stock is fresh")) if ok]
        r.why_for = good[0] if good else "Fits all your conditions"
        r.why_against = _disadvantage(r, results, left_out)


def _disadvantage(r: OfferResult, results: list[OfferResult], left_out: list[LeftOut]) -> str:
    if r.unconfirmed:
        return "Not confirmed by seller: " + ", ".join(n.replace("_", " ") for n in r.unconfirmed)
    if r.stock_freshness in ("aging", "old"):
        age = f"{r.stock_age_hours:.0f} hours" if r.stock_age_hours < 48 else f"{round(r.stock_age_hours / 24)} days"
        return f"Stock is {age} old"
    cheaper = [o for o in results if o.landed_cost_paise < r.landed_cost_paise]
    cheaper_out = [o for o in left_out if o.landed_cost_paise and o.landed_cost_paise < r.landed_cost_paise
                   and o.promised_date and r.promised_date and o.promised_date > r.promised_date]
    if cheaper_out and (not cheaper or cheaper_out[0].landed_cost_paise < min(o.landed_cost_paise for o in cheaper)):
        o = min(cheaper_out, key=lambda x: x.landed_cost_paise)
        return (f"{o.merchant_name} costs {format_inr(r.landed_cost_paise - o.landed_cost_paise)} less "
                f"but arrives on {o.promised_date:%a %d %b}")
    if cheaper:
        o = min(cheaper, key=lambda x: x.landed_cost_paise)
        return f"{o.merchant_name} costs {format_inr(r.landed_cost_paise - o.landed_cost_paise)} less"
    first = min((o.promised_date for o in results if o.promised_date), default=None)
    if first and r.promised_date and r.promised_date > first:
        return f"Another offer arrives earlier, on {first:%a %d %b}"
    return "New seller, no history yet" if r.reliability is None else "None found among these offers"


def search(db: Session, parsed: ParseResponse, *, query_text: str | None = None, agent_profile_id: UUID | None = None,
           allowed_categories: set[str] | None = None, business: bool = False, limit: int = 50) -> SearchResponse:
    from app.services.merchant_service import return_rule_texts
    filters = parsed.filters
    offers = catalogue.matching_offers(db, filters, allowed_categories, business)
    merchants = {o.merchant_id: o.merchant for o in offers}
    rules = catalogue.delivery_rules(db, set(merchants))
    reliability = reliability_for(db, list(merchants.values()))
    returns = return_rule_texts(db, set(merchants))
    budget = rupees_to_paise(filters.max_landed_cost) if filters.max_landed_cost else None

    results, left_out, broken = [], [], Counter()
    for offer in offers:
        rule = pricing.find_delivery_rule(rules[offer.merchant_id], filters.deliver_to, offer) if filters.deliver_to else None
        result = build_result(offer, filters.quantity, rule, reliability[offer.merchant_id], returns)
        reasons = _broken_filters(result, filters, budget)
        if not reasons:
            results.append(result)
            continue
        broken.update([next(iter(reasons))] if len(reasons) == 1 else [])
        no_delivery = "area" in reasons
        left_out.append(LeftOut(offer_id=offer.id, product_id=result.product_id, title=result.title,
                                merchant_name=result.merchant_name, reasons=list(reasons.values()),
                                landed_cost_paise=None if no_delivery else result.landed_cost_paise,
                                promised_date=result.promised_date))

    results = rank(results, filters)[:limit]
    _explain(results, left_out)
    left_out.sort(key=lambda o: (len(o.reasons), o.landed_cost_paise or 0))
    session = SearchSession(agent_profile_id=agent_profile_id, query_text=query_text, mode=parsed.mode,
                            ranking_version=RANKING_VERSION, filters=filters.model_dump(mode="json"),
                            result_count=len(results))
    db.add(session)
    db.flush()
    db.add_all(SearchResult(session_id=session.id, offer_id=r.offer_id, rank=i, score=r.score, parts=r.parts,
                            landed_cost_paise=r.landed_cost_paise) for i, r in enumerate(results, 1))
    return SearchResponse(
        session_id=session.id, filters=filters, mode=parsed.mode, note=parsed.note, question=parsed.question,
        ranking_version=RANKING_VERSION, results=results, left_out=left_out[:5], left_out_count=len(left_out),
        lowest_price_paise=min((pricing.unit_price_for(o, 1) for o in offers), default=None),
        message=_message(results, filters, broken, offers))


def remember_choice(db: Session, session_id: UUID, offer_id: UUID) -> None:
    """Which of the shown offers was chosen. Nothing here says who chose it."""
    shown = select(SearchResult.id).where(SearchResult.session_id == session_id, SearchResult.offer_id == offer_id)
    db.execute(update(SearchSession).where(SearchSession.id == session_id, shown.exists()).values(chosen_offer_id=offer_id))


def _broken_filters(r: OfferResult, filters: SearchFilters, budget: int | None) -> dict[str, str]:
    reasons = {}
    if filters.deliver_to and not r.delivery_known:
        reasons["area"] = f"not delivered to {filters.deliver_to}"
    if budget is not None and r.landed_cost_paise > budget:
        reasons["budget"] = f"{format_inr(r.landed_cost_paise - budget)} above your limit"
    if filters.deliver_by and r.promised_date and r.promised_date > filters.deliver_by:
        reasons["date"] = f"arrives {r.promised_date:%a %d %b}"
    if r.available_qty < filters.quantity:
        reasons["stock"] = "not available" if r.available_qty == 0 else f"only {r.available_qty} left"
    elif filters.quantity < r.moq:
        reasons["quantity"] = f"sold from {r.moq} pieces"
    return reasons


def _message(results: list[OfferResult], filters: SearchFilters, broken: Counter, offers: list[Offer]) -> str:
    """For an empty list: which one filter removes the most offers?"""
    if results:
        return f"{len(results)} matching offer{'s' if len(results) != 1 else ''}"
    if not offers:
        return "No product in the catalogue matches this request"
    text = {"date": f"Without 'by {filters.deliver_by:%A}'" if filters.deliver_by else "", "budget": "Without the price limit",
            "stock": "With more stock", "area": "For other PIN codes", "quantity": "For larger quantities"}
    parts = ["Nothing fits all your conditions"]
    if broken:
        name, count = broken.most_common(1)[0]
        parts.append(f"{text[name]} there {'is 1 offer' if count == 1 else f'are {count} offers'}")
    if filters.max_landed_cost:
        parts.append(f"The lowest real price is {format_inr(min(pricing.unit_price_for(o, 1) for o in offers))}")
    return ". ".join(parts)
