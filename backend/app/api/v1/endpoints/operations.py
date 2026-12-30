from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.core.permissions import DB, CurrentUser, Operator
from app.models import AgentApp, MatchDecision, OpsCase, ProductCorrection
from app.schemas import catalogue as c
from app.schemas import operations as s
from app.schemas.common import Page, PageParams
from app.services import join_service
from app.services import operations_service as service
from app.utils.paging import paginate

router = APIRouter()
ops = APIRouter(prefix="/operations", tags=["Operations"])
Paging = Annotated[PageParams, Depends()]


@ops.get("/summary", response_model=s.OperationsSummary)
def summary(user: Operator, db: DB):
    return service.summary(db)


@ops.get("/merchants", response_model=list[s.MerchantReview])
def merchants(user: Operator, db: DB):
    return service.merchant_reviews(db)


@ops.post("/merchants/{merchant_id}/status", status_code=204)
def review_merchant(merchant_id: UUID, data: s.StatusUpdate, user: Operator, db: DB):
    """Approve, send back with a note, or close."""
    service.set_merchant_status(db, merchant_id, data.status, data.note, user)
    db.commit()


@ops.get("/agents", response_model=list[s.AgentReview])
def agents(user: Operator, db: DB):
    return db.scalars(select(AgentApp).order_by(AgentApp.created_at.desc())).all()


@ops.post("/agents/{app_id}/status", response_model=s.AgentReview)
def review_agent(app_id: UUID, data: s.AgentStatusUpdate, user: Operator, db: DB):
    app = service.set_agent_status(db, app_id, data.status, data.note, user)
    db.commit()
    return app


@ops.get("/agent-activity", response_model=list[s.AgentActivity])
def agent_activity(user: Operator, db: DB, hours: Annotated[int, Query(ge=1, le=720)] = 24):
    return service.agent_activity(db, hours)


# ---- Product joins and corrections ----
def _join_out(d: MatchDecision) -> c.JoinOut:
    row, variant = d.row, d.product.variants[0] if d.product.variants else None
    return c.JoinOut(
        id=d.id, merchant_name=d.merchant.display_name, product_id=d.product_id, points=d.points, parts=d.parts,
        status=d.status, created_at=d.created_at,
        row=c.JoinSide(title=row.get("title") or "", brand=row.get("brand") or "", model=row.get("model") or "",
                       variant=row.get("variant") or "", attributes={a["name"]: a["value"] for a in row["attributes"]}),
        known=c.JoinSide(title=d.product.name, brand=d.product.brand, model=d.product.model,
                         variant=", ".join(v.name for v in d.product.variants),
                         attributes={a.name: a.value for a in variant.attributes} if variant else {}))


@ops.get("/joins", response_model=list[c.JoinOut])
def joins(user: Operator, db: DB, status: Literal["waiting", "all"] = "waiting"):
    """Rows with 70 to 89 points: is it the same product or not?"""
    query = select(MatchDecision).order_by(MatchDecision.created_at.desc()).limit(100)
    return [_join_out(d) for d in db.scalars(query.where(MatchDecision.status == "waiting") if status == "waiting" else query)]


@ops.post("/joins/{decision_id}", response_model=c.JoinOut)
def decide_join(decision_id: UUID, data: c.JoinDecision, user: Operator, db: DB):
    decision = join_service.decide(db, decision_id, data.decision == "join", data.note, user)
    db.commit()
    return _join_out(decision)


@ops.post("/offers/{offer_id}/separate")
def separate(offer_id: UUID, data: c.NoteIn, user: Operator, db: DB) -> dict[str, UUID]:
    """Repairs a wrong join: the offer gets its own product. Old orders do not change."""
    product = join_service.separate(db, offer_id, data.note, user)
    db.commit()
    return {"product_id": product.id}


def _correction_out(r: ProductCorrection) -> c.CorrectionOut:
    fields = {k: getattr(r, k) for k in ("id", "product_id", "field", "old_value", "new_value", "reason", "status", "created_at")}
    return c.CorrectionOut(**fields, product_name=r.product.name, merchant_name=r.merchant.display_name)


@ops.get("/corrections", response_model=list[c.CorrectionOut])
def corrections(user: Operator, db: DB):
    return [_correction_out(r) for r in db.scalars(select(ProductCorrection).where(ProductCorrection.status == "waiting")
                                                   .order_by(ProductCorrection.created_at))]


@ops.post("/corrections/{correction_id}/{decision}", response_model=c.CorrectionOut)
def decide_correction(correction_id: UUID, decision: Literal["accept", "reject"], user: Operator, db: DB):
    row = join_service.decide_correction(db, correction_id, decision == "accept", user)
    db.commit()
    return _correction_out(row)


@ops.post("/products/{product_id}/image/{decision}", status_code=204)
def decide_image(product_id: UUID, decision: Literal["keep", "remove"], user: Operator, db: DB):
    join_service.decide_image(db, product_id, decision == "keep", user)
    db.commit()


# ---- Cases and history ----
@ops.get("/cases", response_model=list[s.CaseOut])
def cases(user: Operator, db: DB, status: Literal["open", "closed"] = "open"):
    return db.scalars(select(OpsCase).where(OpsCase.status == status).order_by(OpsCase.created_at.desc()).limit(200)).all()


@ops.post("/cases/{case_id}/close", response_model=s.CaseOut)
def close_case(case_id: UUID, data: c.NoteIn, user: Operator, db: DB):
    """The note is sent to the buyer if the case is about an order."""
    case = service.close_case(db, case_id, data.note, user)
    db.commit()
    return case


@ops.get("/audit", response_model=Page[s.AuditOut])
def all_audit(user: Operator, db: DB, paging: Paging, action: Annotated[str | None, Query(max_length=60)] = None):
    rows, total = paginate(db, service.audit_query(action=action), paging)
    return Page(items=service.audit_out(db, rows), total=total, page=paging.page, page_size=paging.page_size)


@router.get("/audit", response_model=Page[s.AuditOut], tags=["Audit history"])
def my_audit(user: CurrentUser, db: DB, paging: Paging):
    """History of the caller's own organization only."""
    rows, total = paginate(db, service.audit_query(org_id=user.org_id), paging)
    return Page(items=service.audit_out(db, rows), total=total, page=paging.page, page_size=paging.page_size)


router.include_router(ops)
