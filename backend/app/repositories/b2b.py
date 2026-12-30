"""RFQ queries. Buyers are filtered by organization, suppliers by invitation."""
from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.models import Award, PurchaseOrder, Rfq, RfqSupplier, SupplierQuote


def rfqs_query(org_id: UUID, status: str | None = None) -> Select:
    query = select(Rfq).where(Rfq.org_id == org_id).order_by(Rfq.created_at.desc())
    return query.where(Rfq.status == status) if status else query


def rfq_for_org(db: Session, rfq_id: UUID, org_id: UUID, *, lock: bool = False) -> Rfq | None:
    query = rfqs_query(org_id).where(Rfq.id == rfq_id)
    if lock:
        query = query.with_for_update(of=Rfq).execution_options(populate_existing=True)
    return db.scalar(query)


def rfqs_for_supplier(merchant_id: UUID) -> Select:
    return (select(Rfq).join(RfqSupplier, RfqSupplier.rfq_id == Rfq.id)
            .where(RfqSupplier.merchant_id == merchant_id, Rfq.status != "draft").order_by(Rfq.created_at.desc()))


def rfq_for_supplier(db: Session, rfq_id: UUID, merchant_id: UUID, *, lock: bool = False) -> Rfq | None:
    query = rfqs_for_supplier(merchant_id).where(Rfq.id == rfq_id)
    if lock:
        query = query.with_for_update(of=Rfq).execution_options(populate_existing=True)
    return db.scalar(query)


def supplier_quotes(db: Session, rfq_id: UUID) -> list[SupplierQuote]:
    return list(db.scalars(select(SupplierQuote).where(SupplierQuote.rfq_id == rfq_id)))


def supplier_quote(db: Session, rfq_id: UUID, merchant_id: UUID) -> SupplierQuote | None:
    return db.scalar(select(SupplierQuote).where(SupplierQuote.rfq_id == rfq_id,
                                                 SupplierQuote.merchant_id == merchant_id))


def award_for(db: Session, rfq_id: UUID) -> Award | None:
    return db.scalar(select(Award).where(Award.rfq_id == rfq_id))


def po_for_rfq(db: Session, rfq_id: UUID) -> PurchaseOrder | None:
    return db.scalar(select(PurchaseOrder).where(PurchaseOrder.rfq_id == rfq_id))


def pos_query(*, org_id: UUID | None = None, merchant_id: UUID | None = None) -> Select:
    if not org_id and not merchant_id:
        raise ValueError("Purchase orders must be filtered by buyer or supplier")
    query = select(PurchaseOrder).order_by(PurchaseOrder.created_at.desc())
    if org_id:
        query = query.where(PurchaseOrder.org_id == org_id)
    return query.where(PurchaseOrder.merchant_id == merchant_id) if merchant_id else query
