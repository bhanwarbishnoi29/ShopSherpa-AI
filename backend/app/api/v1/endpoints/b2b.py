from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response

from app.ai.helpers import draft_rfq
from app.core import rate_limit
from app.core.config import get_settings
from app.core.errors import forbidden
from app.core.permissions import DB, ActiveMerchant, Actor, Approver, BusinessUser, MyMerchant, Requester, Seller
from app.repositories import b2b as repo
from app.schemas import b2b as s
from app.schemas.common import Page, PageParams
from app.services import (audit_service, award_service, budget_service, comparison_service, export_service, purchase_order_service,
                          rfq_service, supplier_quote_service)
from app.utils.paging import paginate

router = APIRouter()
Paging = Annotated[PageParams, Depends()]


# ---- Buying company ----
@router.get("/suppliers", response_model=list[s.SupplierOut], tags=["B2B buying"])
def suppliers(user: BusinessUser, db: DB):
    return rfq_service.suppliers(db)


@router.post("/rfqs/draft-from-text", response_model=s.RfqDraftText, tags=["B2B buying"])
def draft_from_text(data: s.SentenceIn, user: Requester, db: DB):
    """One sentence in, a filled form with open questions out. Nothing is saved or sent."""
    rate_limit.check(f"ai:user:{user.id}", get_settings().ai_requests_per_minute)
    draft = draft_rfq(db, data.text, user.org_id)
    db.commit()
    return draft


@router.get("/budgets", response_model=list[s.BudgetOut], tags=["B2B buying"])
def budgets(user: BusinessUser, db: DB):
    return budget_service.all_budgets(db, user.org_id)


@router.put("/budgets", response_model=list[s.BudgetOut], tags=["B2B buying"])
def save_budget(data: s.BudgetIn, user: Approver, db: DB):
    budget_service.save(db, user.org_id, data)
    db.commit()
    return budget_service.all_budgets(db, user.org_id)


@router.get("/reports/sourcing", response_model=s.SourcingReport, tags=["B2B buying"])
def sourcing_report(user: BusinessUser, db: DB, start: date, end: date):
    return purchase_order_service.sourcing_report(db, user.org_id, start, end)


@router.post("/rfqs", response_model=s.RfqOut, status_code=201, tags=["B2B buying"])
def create_rfq(data: s.RfqCreate, user: Requester, db: DB):
    rfq = rfq_service.create(db, user, data)
    db.commit()
    return rfq_service.to_out(db, rfq)


@router.get("/rfqs", response_model=Page[s.RfqOut], tags=["B2B buying"])
def rfqs(user: BusinessUser, db: DB, paging: Paging, status: str | None = None):
    rows, total = paginate(db, repo.rfqs_query(user.org_id, status), paging)
    return Page(items=[rfq_service.to_out(db, r) for r in rows], total=total, page=paging.page,
                page_size=paging.page_size)


@router.get("/rfqs/{rfq_id}", response_model=s.RfqOut, tags=["B2B buying"])
def get_rfq(rfq_id: UUID, user: BusinessUser, db: DB):
    rfq = rfq_service.get_for_buyer(db, rfq_id, user)
    db.commit()
    return rfq_service.to_out(db, rfq)


@router.put("/rfqs/{rfq_id}", response_model=s.RfqOut, tags=["B2B buying"])
def update_rfq(rfq_id: UUID, data: s.RfqUpdate, user: Requester, db: DB):
    rfq = rfq_service.get_for_buyer(db, rfq_id, user, lock=True)
    rfq_service.update_draft(db, rfq, user, data)
    db.commit()
    return rfq_service.to_out(db, rfq)


@router.post("/rfqs/{rfq_id}/send", response_model=s.RfqOut, tags=["B2B buying"])
def send_rfq(rfq_id: UUID, user: Requester, db: DB):
    rfq = rfq_service.get_for_buyer(db, rfq_id, user, lock=True)
    rfq_service.send(db, rfq, user)
    db.commit()
    return rfq_service.to_out(db, rfq)


@router.post("/rfqs/{rfq_id}/reopen", response_model=s.RfqOut, tags=["B2B buying"])
def reopen_rfq(rfq_id: UUID, data: s.ReopenRequest, user: Requester, db: DB):
    """After the deadline: one round of revised offers from everybody, or more time if too few answered."""
    rfq = rfq_service.get_for_buyer(db, rfq_id, user, lock=True)
    rfq_service.reopen(db, rfq, user, data)
    db.commit()
    return rfq_service.to_out(db, rfq)


@router.post("/rfqs/{rfq_id}/questions/{question_id}", response_model=s.RfqOut, tags=["B2B buying"])
def answer_supplier(rfq_id: UUID, question_id: UUID, data: s.AnswerIn, user: Requester, db: DB):
    """All suppliers see the question and the answer, without the name of the one who asked."""
    rfq = rfq_service.get_for_buyer(db, rfq_id, user, lock=True)
    rfq_service.answer(db, rfq, question_id, data.answer, user)
    db.commit()
    return rfq_service.to_out(db, rfq)


@router.post("/rfqs/{rfq_id}/late-quotes/{merchant_id}", response_model=s.RfqOut, tags=["B2B buying"])
def include_late_quote(rfq_id: UUID, merchant_id: UUID, user: Approver, db: DB):
    """A late quotation is stored but left out, until an approver includes it."""
    rfq = rfq_service.get_for_buyer(db, rfq_id, user, lock=True)
    supplier_quote_service.accept_late(db, rfq, merchant_id, user)
    db.commit()
    return rfq_service.to_out(db, rfq)


@router.get("/rfqs/{rfq_id}/comparison", response_model=s.ComparisonOut, tags=["B2B buying"])
def comparison(rfq_id: UUID, user: BusinessUser, db: DB):
    """403 SEALED_UNTIL until the deadline has passed."""
    return comparison_service.compare(db, rfq_service.get_for_buyer(db, rfq_id, user))


@router.get("/rfqs/{rfq_id}/comparison.{file_type}", tags=["B2B buying"])
def export_comparison(rfq_id: UUID, file_type: str, user: BusinessUser, db: DB):
    data = comparison_service.compare(db, rfq_service.get_for_buyer(db, rfq_id, user))
    if file_type == "pdf":
        content, media = export_service.comparison_pdf(data), "application/pdf"
    elif file_type == "xlsx":
        content = export_service.comparison_xlsx(data)
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        raise forbidden("Choose pdf or xlsx")
    audit_service.exported(db, Actor.user(user), "comparison", rfq_id)
    return Response(content, media_type=media, headers={
        "Content-Disposition": f'attachment; filename="{data.rfq_no}-comparison.{file_type}"'})


@router.post("/rfqs/{rfq_id}/recommend", response_model=s.RfqOut, tags=["B2B buying"])
def recommend(rfq_id: UUID, data: s.RecommendRequest, user: Requester, db: DB):
    rfq = rfq_service.get_for_buyer(db, rfq_id, user, lock=True)
    award_service.recommend(db, rfq, user, data)
    db.commit()
    return rfq_service.to_out(db, rfq)


@router.post("/rfqs/{rfq_id}/approve", response_model=s.RfqOut, tags=["B2B buying"])
def approve(rfq_id: UUID, data: s.AwardDecision, user: Approver, db: DB):
    rfq = rfq_service.get_for_buyer(db, rfq_id, user, lock=True)
    award_service.decide(db, rfq, user, data)
    db.commit()
    return rfq_service.to_out(db, rfq)


@router.post("/rfqs/{rfq_id}/approval-answer", response_model=s.RfqOut, tags=["B2B buying"])
def answer_approver(rfq_id: UUID, data: s.AnswerIn, user: Requester, db: DB):
    rfq = rfq_service.get_for_buyer(db, rfq_id, user, lock=True)
    award_service.answer_question(db, rfq, user, data.answer)
    db.commit()
    return rfq_service.to_out(db, rfq)


@router.post("/rfqs/{rfq_id}/purchase-order", response_model=s.PurchaseOrderOut, status_code=201, tags=["B2B buying"])
def create_purchase_order(rfq_id: UUID, user: Requester, db: DB):
    po = purchase_order_service.create(db, rfq_service.get_for_buyer(db, rfq_id, user, lock=True), user)
    db.commit()
    return purchase_order_service.to_out(db, po)


@router.get("/purchase-orders", response_model=Page[s.PurchaseOrderOut], tags=["B2B buying"])
def purchase_orders(user: BusinessUser, db: DB, paging: Paging):
    rows, total = paginate(db, repo.pos_query(org_id=user.org_id), paging)
    return Page(items=[purchase_order_service.to_out(db, p) for p in rows], total=total, page=paging.page,
                page_size=paging.page_size)


@router.get("/purchase-orders/{po_id}", response_model=s.PurchaseOrderOut, tags=["B2B buying"])
def get_purchase_order(po_id: UUID, user: BusinessUser, db: DB):
    return purchase_order_service.to_out(db, purchase_order_service.load(db, po_id, org_id=user.org_id))


@router.get("/purchase-orders/{po_id}/order.pdf", tags=["B2B buying"])
def purchase_order_pdf(po_id: UUID, user: BusinessUser, db: DB):
    out = purchase_order_service.to_out(db, purchase_order_service.load(db, po_id, org_id=user.org_id))
    return Response(export_service.purchase_order_pdf(out), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{out.po_no}.pdf"'})


@router.post("/purchase-orders/{po_id}/receipts", response_model=s.PurchaseOrderOut, status_code=201, tags=["B2B buying"])
def receive_goods(po_id: UUID, data: s.ReceiptCreate, user: Requester, db: DB):
    po = purchase_order_service.load(db, po_id, org_id=user.org_id)
    purchase_order_service.record_receipt(db, po, user, data)
    db.commit()
    return purchase_order_service.to_out(db, po)


# ---- Supplier ----
@router.get("/supplier/rfqs", response_model=list[s.SupplierRfqOut], tags=["B2B supplying"])
def inbox(merchant: MyMerchant, db: DB):
    return supplier_quote_service.inbox(db, merchant)


@router.post("/supplier/rfqs/{rfq_id}/questions", response_model=s.SupplierRfqOut, status_code=201, tags=["B2B supplying"])
def ask_buyer(rfq_id: UUID, data: s.QuestionIn, merchant: ActiveMerchant, db: DB):
    """The buyer and the other suppliers do not see who asked."""
    rfq, _ = supplier_quote_service.invited(db, rfq_id, merchant)
    rfq_service.ask(db, rfq, merchant, data.text)
    db.commit()
    return supplier_quote_service.inbox_item(db, rfq, merchant)


@router.get("/supplier/quotes/{rfq_id}", response_model=s.SupplierQuoteOut, tags=["B2B supplying"])
def my_quote(rfq_id: UUID, merchant: MyMerchant, db: DB):
    return supplier_quote_service.my_quote(db, rfq_id, merchant)


@router.post("/rfqs/{rfq_id}/suppliers/{supplier_id}/quotes", response_model=s.SupplierQuoteOut, status_code=201,
             tags=["B2B supplying"])
def submit_quote(rfq_id: UUID, supplier_id: UUID, data: s.SupplierQuoteCreate, merchant: ActiveMerchant,
                 user: Seller, db: DB):
    if supplier_id != merchant.id:
        raise forbidden("You can only quote for your own company")
    quote = supplier_quote_service.submit(db, rfq_id, merchant, data, Actor.user(user))
    db.commit()
    return supplier_quote_service.my_quote(db, quote.rfq_id, merchant)


@router.post("/supplier/rfqs/{rfq_id}/decline", status_code=204, tags=["B2B supplying"])
def decline(rfq_id: UUID, merchant: ActiveMerchant, user: Seller, db: DB):
    supplier_quote_service.decline(db, rfq_id, merchant, Actor.user(user))
    db.commit()


@router.get("/supplier/purchase-orders", response_model=Page[s.PurchaseOrderOut], tags=["B2B supplying"])
def supplier_orders(merchant: MyMerchant, db: DB, paging: Paging):
    rows, total = paginate(db, repo.pos_query(merchant_id=merchant.id), paging)
    return Page(items=[purchase_order_service.to_out(db, p) for p in rows], total=total, page=paging.page,
                page_size=paging.page_size)


@router.post("/supplier/purchase-orders/{po_id}/invoices", response_model=s.PurchaseOrderOut, status_code=201,
             tags=["B2B supplying"])
def send_invoice(po_id: UUID, data: s.InvoiceCreate, merchant: ActiveMerchant, user: Seller, db: DB):
    po = purchase_order_service.load(db, po_id, merchant_id=merchant.id)
    purchase_order_service.record_invoice(db, po, data, Actor.user(user))
    db.commit()
    return purchase_order_service.to_out(db, po)
