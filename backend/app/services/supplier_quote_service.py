"""The supplier's side of an RFQ."""
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.errors import conflict, invalid, not_found
from app.core.permissions import Actor
from app.models import AppUser, Merchant, Organization, Rfq, RfqSupplier, SupplierQuote, SupplierQuoteVersion
from app.repositories import b2b as repo
from app.schemas import b2b as s
from app.services import audit_service, rfq_service
from app.utils.money import percent_of
from app.utils.time import business_date, utcnow


def invited(db: Session, rfq_id: UUID, merchant: Merchant) -> tuple[Rfq, RfqSupplier]:
    rfq = repo.rfq_for_supplier(db, rfq_id, merchant.id)
    if rfq is None:
        raise not_found("RFQ")
    return rfq, next(i for i in rfq.suppliers if i.merchant_id == merchant.id)


def _in_time(rfq: Rfq) -> bool:
    return rfq.status == "open" and rfq.deadline_at > utcnow()


def _late_possible(rfq: Rfq, has_quote: bool) -> bool:
    """After the deadline a first answer is still stored, but marked as late."""
    return not has_quote and rfq.status in ("open", "closed") and rfq.deadline_at <= utcnow()


def submit(db: Session, rfq_id: UUID, merchant: Merchant, data: s.SupplierQuoteCreate, actor: Actor) -> SupplierQuote:
    """Each new submission adds a version. Totals are calculated here, never taken from the supplier."""
    rfq, invitation = invited(db, rfq_id, merchant)
    quote = repo.supplier_quote(db, rfq.id, merchant.id)
    late = not _in_time(rfq)
    if late and not _late_possible(rfq, quote is not None):
        raise conflict("QUOTING_CLOSED", "The deadline has passed or this request is closed")
    if data.valid_until <= business_date(rfq.deadline_at):
        raise invalid("VALIDITY_TOO_SHORT", "The quotation must be valid after the deadline", "valid_until")
    if data.offered_quantity > rfq.line.quantity:
        raise invalid("TOO_MANY_PIECES", f"The buyer asks for {rfq.line.quantity} pieces", "offered_quantity")
    if quote is None:
        quote = SupplierQuote(rfq_id=rfq.id, merchant_id=merchant.id, current_version=0, versions=[])
        db.add(quote)
        db.flush()
    goods = data.offered_quantity // data.pack_size * data.pack_price_paise
    landed = goods + data.freight_paise
    gst = percent_of(landed, data.gst_rate_bp)
    quote.current_version += 1
    quote.versions.append(SupplierQuoteVersion(
        supplier_quote_id=quote.id, version=quote.current_version, goods_paise=goods, landed_paise=landed, gst_paise=gst,
        unit_price_paise=round(data.pack_price_paise / data.pack_size), total_paise=landed + gst, round_no=rfq.round_no,
        is_late=late, **data.model_dump()))
    invitation.status = "quoted"
    # No amounts here: the buyer's audit view must not break the seal.
    audit_service.record(db, actor, "supplier_quote.submitted", "rfq", rfq.id, {"version": quote.current_version, "late": late})
    return quote


def decline(db: Session, rfq_id: UUID, merchant: Merchant, actor: Actor) -> None:
    rfq, invitation = invited(db, rfq_id, merchant)
    if not _in_time(rfq) or invitation.status == "quoted":
        raise conflict("CANNOT_DECLINE", "You have already quoted, or this request is closed")
    invitation.status = "declined"
    audit_service.record(db, actor, "supplier_quote.declined", "rfq", rfq.id)


def accept_late(db: Session, rfq: Rfq, merchant_id: UUID, approver: AppUser) -> None:
    quote = repo.supplier_quote(db, rfq.id, merchant_id)
    if rfq.status != "closed" or quote is None or not quote.versions[0].is_late:
        raise conflict("NOT_LATE", "There is no late quotation from this supplier to include")
    quote.late_accepted = True
    audit_service.record(db, Actor.user(approver), "supplier_quote.late_accepted", "rfq", rfq.id)


def inbox_item(db: Session, rfq: Rfq, merchant: Merchant) -> s.SupplierRfqOut:
    mine = next(i for i in rfq.suppliers if i.merchant_id == merchant.id)
    award, result = repo.award_for(db, rfq.id), None
    if award and award.status == "approved":
        result = "won" if award.merchant_id == merchant.id else "not selected"
    in_time, late = _in_time(rfq), _late_possible(rfq, mine.status == "quoted")
    # Suppliers see "open" or "closed", not the buyer's internal approval steps.
    return s.SupplierRfqOut(
        id=rfq.id, rfq_no=rfq.rfq_no, title=rfq.title, buyer_company=db.get(Organization, rfq.org_id).name,
        status="open" if in_time else "closed", description=rfq.line.description, specifications=rfq_service.facts(rfq),
        quantity=rfq.line.quantity, deliveries=rfq_service.places(rfq), required_by=rfq.required_by,
        required_days=rfq.required_days, deadline_at=rfq.deadline_at, round_no=rfq.round_no,
        min_warranty_months=rfq.min_warranty_months, my_status=mine.status, accepts_quotes=in_time or late, late_only=late,
        questions=rfq_service.questions_out(rfq), result=result)


def inbox(db: Session, merchant: Merchant) -> list[s.SupplierRfqOut]:
    return [inbox_item(db, rfq, merchant) for rfq in db.scalars(repo.rfqs_for_supplier(merchant.id))]


def my_quote(db: Session, rfq_id: UUID, merchant: Merchant) -> s.SupplierQuoteOut:
    rfq, _ = invited(db, rfq_id, merchant)
    quote = repo.supplier_quote(db, rfq.id, merchant.id)
    if quote is None:
        raise not_found("Quotation")
    return s.SupplierQuoteOut(rfq_id=rfq.id, rfq_no=rfq.rfq_no, title=rfq.title, current_version=quote.current_version,
                              versions=[s.SupplierQuoteVersionOut.model_validate(v) for v in quote.versions])
