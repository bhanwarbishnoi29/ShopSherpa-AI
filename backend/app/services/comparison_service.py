"""Compare supplier quotations with fixed weights and explain the numbers in words."""
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError, conflict
from app.models import Rfq, SupplierQuote
from app.repositories import b2b as repo
from app.schemas.b2b import ComparisonOut, ComparisonRow
from app.services.reliability_service import reliability_for
from app.services.rfq_service import MIN_SUPPLIERS, is_sealed
from app.services.scoring_service import Candidate, Weights, score_all
from app.utils.money import format_inr
from app.utils.time import business_today


def compare(db: Session, rfq: Rfq) -> ComparisonOut:
    if rfq.status == "draft":
        raise conflict("RFQ_NOT_SENT", "Send the request first")
    if is_sealed(rfq):
        local = rfq.deadline_at.astimezone(ZoneInfo(get_settings().business_timezone))
        raise AppError(403, "SEALED_UNTIL", f"Quotations open at {local:%H:%M on %d %b %Y}", {"until": rfq.deadline_at})
    everything = [q for q in repo.supplier_quotes(db, rfq.id) if q.versions]
    quotes = [q for q in everything if q.late_accepted or not q.versions[0].is_late]
    reliability = reliability_for(db, [q.merchant for q in quotes])
    weights = Weights(rfq.weight_price, rfq.weight_delivery, rfq.weight_reliability)
    # A partial quantity is compared per piece. GST is left out: the company can usually claim it back.
    points = score_all([Candidate(_full_cost(rfq, q), q.current.delivery_days, reliability[q.merchant_id].on_time_pct)
                        for q in quotes], weights)
    rows = []
    for quote, p in zip(quotes, points):
        v = quote.current
        rows.append(ComparisonRow(
            merchant_id=quote.merchant_id, supplier_name=quote.merchant.display_name, unit_price_paise=v.unit_price_paise,
            pack_size=v.pack_size, offered_quantity=v.offered_quantity, goods_paise=v.goods_paise,
            partial_quantity=v.offered_quantity < rfq.line.quantity, freight_paise=v.freight_paise,
            landed_paise=v.landed_paise, per_unit_paise=round(v.landed_paise / v.offered_quantity), gst_paise=v.gst_paise,
            total_paise=v.total_paise, delivery_days=v.delivery_days, meets_date=v.delivery_days <= rfq.required_days,
            warranty_months=v.warranty_months, valid_until=v.valid_until, notes=v.notes, unmet=unmet_conditions(rfq, quote),
            on_time_pct=reliability[quote.merchant_id].on_time_pct, price_points=round(p.price, 1),
            speed_points=round(p.speed, 1), reliability_points=round(p.reliability, 1), points=p.total))
    rows.sort(key=lambda r: (-r.points, r.landed_paise, r.supplier_name))
    late = len(everything) - len(quotes)
    return ComparisonOut(
        rfq_id=rfq.id, rfq_no=rfq.rfq_no, title=rfq.title, quantity=rfq.line.quantity, required_days=rfq.required_days,
        required_by=rfq.required_by, weights=weights.__dict__, rows=rows, best=_best(rows), explanation=explain(rows),
        warnings=_warnings(rows, late))


def _full_cost(rfq: Rfq, quote: SupplierQuote) -> float:
    return quote.current.landed_paise * rfq.line.quantity / quote.current.offered_quantity


def unmet_conditions(rfq: Rfq, quote: SupplierQuote) -> list[str]:
    v, unmet = quote.current, []
    if v.delivery_days > rfq.required_days:
        unmet.append(f"{v.delivery_days} days, required {rfq.required_days}")
    if v.warranty_months < rfq.min_warranty_months:
        unmet.append(f"{v.warranty_months} months warranty, required {rfq.min_warranty_months}")
    if v.offered_quantity < rfq.line.quantity:
        unmet.append(f"partial quantity: {v.offered_quantity} of {rfq.line.quantity}")
    if v.valid_until < business_today():
        unmet.append(f"the quotation ended on {v.valid_until:%d %b}")
    return unmet


def _best(rows: list[ComparisonRow]) -> dict:
    """The best supplier in each line of the table. Only a single winner gets the mark."""
    def one(key):
        if not rows:
            return None
        target = min(key(r) for r in rows)
        winners = [r.merchant_id for r in rows if key(r) == target]
        return winners[0] if len(winners) == 1 else None
    return {"unit_price": one(lambda r: r.unit_price_paise), "freight": one(lambda r: r.freight_paise),
            "landed": one(lambda r: r.per_unit_paise), "delivery": one(lambda r: r.delivery_days),
            "on_time": one(lambda r: -r.on_time_pct), "warranty": one(lambda r: -r.warranty_months),
            "points": one(lambda r: -r.points)}


def _warnings(rows: list[ComparisonRow], late: int) -> list[str]:
    warnings = []
    if len(rows) < MIN_SUPPLIERS:
        warnings.append("No supplier answered" if not rows else
                        "Only one supplier answered. Give suppliers more time, or explain why you continue")
    if late:
        warnings.append(f"{late} late quotation{'s are' if late > 1 else ' is'} not included. An approver can include it")
    return warnings


def _days(n: int) -> str:
    return f"{n} day{'s' if n != 1 else ''}"


def explain(rows: list[ComparisonRow]) -> list[str]:
    """Every other supplier is compared with the one that has the most points."""
    if not rows:
        return []
    top, lines = rows[0], []
    lines.append(f"{top.supplier_name} has the most points ({top.points}).")
    for row in rows[1:]:
        money, days = row.landed_paise - top.landed_paise, row.delivery_days - top.delivery_days
        cost = f"costs {format_inr(abs(money))} {'more' if money > 0 else 'less'}" if money else "costs the same"
        time = f"arrives {_days(abs(days))} {'later' if days > 0 else 'earlier'}" if days else "arrives on the same day"
        lines.append(f"{row.supplier_name} {cost} than {top.supplier_name} and {time}.")
    lines += [f"{r.supplier_name} does not meet a condition: {', '.join(r.unmet)}." for r in rows if r.unmet]
    return lines
