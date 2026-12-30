"""Purchase orders, goods received and supplier invoices."""
from datetime import date, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import conflict, not_found
from app.core.permissions import Actor
from app.models import AppUser, GoodsReceipt, Merchant, Organization, PurchaseOrder, Rfq, SupplierInvoice
from app.repositories import b2b as repo
from app.schemas import b2b as s
from app.services import audit_service, notification_service
from app.services.rfq_service import places
from app.services.matching_service import three_way_match
from app.utils.numbers import next_number
from app.utils.time import business_date, business_today


def create(db: Session, rfq: Rfq, user: AppUser) -> PurchaseOrder:
    """The caller locks the RFQ. Calling this twice returns the same purchase order."""
    existing = repo.po_for_rfq(db, rfq.id)
    if existing:
        return existing
    if rfq.status != "approved":
        raise conflict("APPROVAL_REQUIRED", "This purchase needs an approval first. No order was sent")
    award = repo.award_for(db, rfq.id)
    v = award.quote_version
    po = PurchaseOrder(
        po_no=next_number(db, "PO"), rfq_id=rfq.id, org_id=rfq.org_id, merchant_id=award.merchant_id,
        issued_by_user_id=user.id, status="issued", description=rfq.line.description, deliver_to=rfq.deliver_to,
        deliver_by=business_today() + timedelta(days=v.delivery_days), quantity=v.offered_quantity,
        unit_price_paise=v.unit_price_paise, goods_paise=v.goods_paise, freight_paise=v.freight_paise,
        gst_rate_bp=v.gst_rate_bp, gst_paise=v.gst_paise, total_paise=v.total_paise)
    db.add(po)
    rfq.status = "ordered"
    db.flush()
    audit_service.record(db, Actor.user(user), "purchase_order.issued", "purchase_order", po.id,
                         {"po_no": po.po_no, "total_paise": po.total_paise})
    notification_service.notify(db, award.merchant.org_id, "purchase_order", f"New purchase order {po.po_no}",
                                rfq.title, "/supplier/orders")
    return po


def load(db: Session, po_id: UUID, *, org_id: UUID | None = None, merchant_id: UUID | None = None) -> PurchaseOrder:
    po = db.scalar(repo.pos_query(org_id=org_id, merchant_id=merchant_id).where(PurchaseOrder.id == po_id)
                   .with_for_update(of=PurchaseOrder).execution_options(populate_existing=True))
    if po is None:
        raise not_found("Purchase order")
    return po


def record_receipt(db: Session, po: PurchaseOrder, user: AppUser, data: s.ReceiptCreate) -> None:
    if data.quantity_accepted + data.quantity_rejected == 0:
        raise conflict("EMPTY_RECEIPT", "Enter the number of units received")
    accepted = sum(r.quantity_accepted for r in po.receipts) + data.quantity_accepted
    if accepted > po.quantity:
        raise conflict("TOO_MANY_UNITS", f"This would accept {accepted} units, but only {po.quantity} were ordered")
    po.receipts.append(GoodsReceipt(po_id=po.id, received_by_user_id=user.id, **data.model_dump()))
    po.status = "received" if accepted == po.quantity else "part_received"
    audit_service.record(db, Actor.user(user), "goods.received", "purchase_order", po.id, data.model_dump())
    db.flush()


def record_invoice(db: Session, po: PurchaseOrder, data: s.InvoiceCreate, actor: Actor) -> None:
    """The invoice is stored as the supplier sent it. The match, not this function, finds differences."""
    if db.scalar(select(SupplierInvoice.id).where(SupplierInvoice.merchant_id == po.merchant_id,
                                                  SupplierInvoice.invoice_no == data.invoice_no)):
        raise conflict("INVOICE_EXISTS", "You already sent an invoice with this number")
    total = data.quantity * data.unit_price_paise + data.freight_paise + data.gst_paise
    po.invoices.append(SupplierInvoice(po_id=po.id, merchant_id=po.merchant_id, total_paise=total, **data.model_dump()))
    audit_service.record(db, actor, "invoice.received", "purchase_order", po.id,
                         {"invoice_no": data.invoice_no, "total_paise": total})
    db.flush()


def to_out(db: Session, po: PurchaseOrder) -> s.PurchaseOrderOut:
    fields = {c: getattr(po, c) for c in (
        "id", "po_no", "rfq_id", "status", "description", "deliver_by", "quantity", "unit_price_paise",
        "goods_paise", "freight_paise", "gst_rate_bp", "gst_paise", "total_paise", "created_at")}
    return s.PurchaseOrderOut(
        **fields, deliveries=places(db.get(Rfq, po.rfq_id)), buyer_company=db.get(Organization, po.org_id).name,
        supplier_name=db.get(Merchant, po.merchant_id).display_name,
        receipts=[s.ReceiptOut.model_validate(r) for r in po.receipts],
        invoices=[s.InvoiceOut.model_validate(i) for i in po.invoices], match=three_way_match(po))


def sourcing_report(db: Session, org_id: UUID, start: date, end: date) -> s.SourcingReport:
    """What was spent, how fast, and with whom."""
    orders = [po for po in db.scalars(repo.pos_query(org_id=org_id)) if start <= business_date(po.created_at) <= end]
    days = [(po.created_at - db.get(Rfq, po.rfq_id).created_at).total_seconds() / 86400 for po in orders]
    suppliers: dict[str, dict] = {}
    for po in orders:
        row = suppliers.setdefault(po.merchant.display_name, {"supplier": po.merchant.display_name, "orders": 0, "spend_paise": 0})
        row["orders"] += 1
        row["spend_paise"] += po.total_paise
    return s.SourcingReport(start=start, end=end, orders=len(orders), spend_paise=sum(po.total_paise for po in orders),
                            average_days_to_order=round(sum(days) / len(days), 1) if days else None,
                            by_supplier=sorted(suppliers.values(), key=lambda r: -r["spend_paise"]))
