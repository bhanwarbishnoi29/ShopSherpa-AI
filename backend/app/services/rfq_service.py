"""Create RFQs, invite suppliers, answer questions, and control the deadline."""
from datetime import timedelta
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.core.errors import conflict, invalid, not_found
from app.core.permissions import SYSTEM, Actor
from app.models import AppUser, Merchant, Rfq, RfqDelivery, RfqLine, RfqQuestion, RfqSupplier, SupplierQuote
from app.repositories import b2b as repo
from app.repositories.identity import list_merchants
from app.schemas import b2b as s
from app.schemas.agents import DraftRfqArgs
from app.services import audit_service, notification_service
from app.services.reliability_service import reliability_for
from app.utils.numbers import next_number
from app.utils.time import business_date, utcnow

MIN_SUPPLIERS, MIN_FACTS, MIN_HOURS_TO_ANSWER = 2, 3, 24
_LINE = {"supplier_ids", "send_now", "description", "specifications", "quantity", "deliveries"}


def required_days(rfq: Rfq) -> int:
    """Days from the end of quoting to the date when the goods are needed."""
    return (rfq.required_by - business_date(rfq.deadline_at)).days


def create(db: Session, user: AppUser, data: s.RfqCreate) -> Rfq:
    _check_dates(data)
    rfq = Rfq(rfq_no=next_number(db, "RFQ"), org_id=user.org_id, created_by_user_id=user.id, suppliers=[], questions=[],
              required_days=(data.required_by - business_date(data.deadline_at)).days,
              deliver_to=data.deliveries[0].pincode, **data.model_dump(exclude=_LINE),
              line=RfqLine(description=data.description, specifications="\n".join(data.specifications), quantity=data.quantity),
              deliveries=[RfqDelivery(**d.model_dump()) for d in data.deliveries])
    db.add(rfq)
    db.flush()
    _set_suppliers(db, rfq, data.supplier_ids)
    audit_service.record(db, Actor.user(user), "rfq.created", "rfq", rfq.id, {"rfq_no": rfq.rfq_no})
    if data.send_now:
        send(db, rfq, user)
    return rfq


def _check_dates(data: s.RfqFields) -> None:
    if data.required_by <= business_date(data.deadline_at):
        raise invalid("REQUIRED_DATE_TOO_EARLY", "The goods must be needed after the answer deadline", "required_by")


def create_agent_draft(db: Session, user: AppUser, args: DraftRfqArgs, profile_id: UUID) -> Rfq:
    """An agent may only save a draft. A person chooses the suppliers and sends it."""
    deadline = utcnow() + timedelta(days=3)
    if args.required_by <= business_date(deadline):
        raise invalid("REQUIRED_DATE_TOO_EARLY", "Suppliers need at least three days to answer", "required_by")
    rfq = Rfq(rfq_no=next_number(db, "RFQ"), org_id=user.org_id, created_by_user_id=user.id,
              created_by_profile_id=profile_id, title=args.title, required_by=args.required_by, deadline_at=deadline,
              required_days=(args.required_by - business_date(deadline)).days, deliver_to=args.deliver_to, suppliers=[],
              questions=[], line=RfqLine(description=args.description, quantity=args.quantity,
                                         specifications="\n".join(args.specifications)),
              deliveries=[RfqDelivery(label="Main address", pincode=args.deliver_to, quantity=args.quantity)])
    db.add(rfq)
    db.flush()
    audit_service.record(db, Actor("agent", profile_id, user.org_id), "rfq.drafted", "rfq", rfq.id)
    return rfq


def update_draft(db: Session, rfq: Rfq, user: AppUser, data: s.RfqUpdate) -> None:
    if rfq.status != "draft":
        raise conflict("RFQ_SENT", "Only a draft can be changed")
    _check_dates(data)
    for name, value in data.model_dump(exclude=_LINE).items():
        setattr(rfq, name, value)
    rfq.required_days, rfq.deliver_to = required_days(rfq), data.deliveries[0].pincode
    rfq.line.description, rfq.line.specifications = data.description, "\n".join(data.specifications)
    rfq.line.quantity = data.quantity
    rfq.deliveries[:] = [RfqDelivery(**d.model_dump()) for d in data.deliveries]
    _set_suppliers(db, rfq, data.supplier_ids)
    audit_service.record(db, Actor.user(user), "rfq.changed", "rfq", rfq.id)


def _set_suppliers(db: Session, rfq: Rfq, supplier_ids: list[UUID]) -> None:
    ids = set(supplier_ids)
    allowed = set(db.scalars(select(Merchant.id).where(Merchant.id.in_(ids), Merchant.supplies_b2b,
                                                       Merchant.status == "active")))
    if ids - allowed:
        raise invalid("UNKNOWN_SUPPLIER", "One of the selected suppliers is not active", "supplier_ids")
    db.execute(delete(RfqSupplier).where(RfqSupplier.rfq_id == rfq.id))
    db.add_all(RfqSupplier(rfq_id=rfq.id, merchant_id=m) for m in ids)
    db.flush()
    db.refresh(rfq, ["suppliers"])


def send(db: Session, rfq: Rfq, user: AppUser) -> None:
    if rfq.status != "draft":
        raise conflict("RFQ_SENT", "This request was already sent")
    if len(rfq.suppliers) < MIN_SUPPLIERS:
        raise invalid("TOO_FEW_SUPPLIERS", f"Invite at least {MIN_SUPPLIERS} suppliers", "supplier_ids")
    if len([f for f in rfq.line.specifications.split("\n") if f.strip()]) < MIN_FACTS:
        raise invalid("SPECIFICATION_TOO_SHORT", f"Describe the item with at least {MIN_FACTS} facts", "specifications")
    _check_deadline(rfq.deadline_at)
    rfq.status = "open"
    audit_service.record(db, Actor.user(user), "rfq.sent", "rfq", rfq.id, {"suppliers": len(rfq.suppliers)})
    _tell_suppliers(db, rfq, f"New request: {rfq.title}")


def _check_deadline(deadline) -> None:
    if deadline < utcnow() + timedelta(hours=MIN_HOURS_TO_ANSWER) - timedelta(minutes=1):
        raise invalid("DEADLINE_TOO_EARLY", f"Suppliers need at least {MIN_HOURS_TO_ANSWER} hours to answer", "deadline_at")


def _tell_suppliers(db: Session, rfq: Rfq, title: str, body: str = "") -> None:
    for invited in rfq.suppliers:
        notification_service.notify(db, invited.merchant.org_id, "rfq", title, body, f"/supplier/rfqs/{rfq.id}")


def is_sealed(rfq: Rfq) -> bool:
    """While an RFQ is open and before its deadline, nobody at the buying company can see a price."""
    return rfq.status == "open" and rfq.deadline_at > utcnow()


def reopen(db: Session, rfq: Rfq, user: AppUser, data: s.ReopenRequest) -> None:
    """With two or more answers: ask everybody for one revised offer (once). Otherwise: more time to answer."""
    if rfq.status != "closed":
        raise conflict("WRONG_STATUS", f"This is not possible while the request is {rfq.status.replace('_', ' ')}")
    _check_deadline(data.deadline_at)
    if rfq.required_by <= business_date(data.deadline_at):
        raise invalid("DEADLINE_TOO_LATE", "The new deadline must be before the date when the goods are needed", "deadline_at")
    answers = sum(i.status == "quoted" for i in rfq.suppliers)
    if answers >= MIN_SUPPLIERS:
        if rfq.round_no >= 2:
            raise conflict("ALREADY_REVISED", "You can ask for revised offers only once")
        rfq.round_no, title = 2, f"You may revise your offer: {rfq.title}"
    else:
        title = f"More time to answer: {rfq.title}"
    # required_days stays as it was: the comparison must not change because of the extra time.
    rfq.deadline_at, rfq.status = data.deadline_at, "open"
    audit_service.record(db, Actor.user(user), "rfq.reopened", "rfq", rfq.id, {"round": rfq.round_no})
    _tell_suppliers(db, rfq, title)


def close_overdue(db: Session) -> int:
    """Background job: RFQs whose deadline has passed."""
    rows = db.execute(update(Rfq).where(Rfq.status == "open", Rfq.deadline_at <= func.now())
                      .values(status="closed").returning(Rfq.id, Rfq.org_id, Rfq.title)).all()
    for rfq_id, org_id, title in rows:
        audit_service.record(db, SYSTEM, "rfq.closed", "rfq", rfq_id, {"reason": "deadline"}, org_id=org_id)
        notification_service.notify(db, org_id, "rfq", f"Quotations are open: {title}", link=f"/business/rfqs/{rfq_id}")
    return len(rows)


# ---- Questions ----
def ask(db: Session, rfq: Rfq, merchant: Merchant, text: str) -> None:
    if not is_sealed(rfq):
        raise conflict("QUOTING_CLOSED", "Questions are possible until the deadline")
    rfq.questions.append(RfqQuestion(rfq_id=rfq.id, merchant_id=merchant.id, question=text))
    db.flush()
    notification_service.notify(db, rfq.org_id, "rfq", f"A supplier has a question about {rfq.title}", text,
                                f"/business/rfqs/{rfq.id}")


def answer(db: Session, rfq: Rfq, question_id: UUID, text: str, user: AppUser) -> None:
    question = next((q for q in rfq.questions if q.id == question_id), None)
    if question is None:
        raise not_found("Question")
    question.answer, question.answered_at = text, utcnow()
    audit_service.record(db, Actor.user(user), "rfq.answered", "rfq", rfq.id)
    _tell_suppliers(db, rfq, f"New answer about {rfq.title}", text)


def get_for_buyer(db: Session, rfq_id: UUID, user: AppUser, *, lock: bool = False) -> Rfq:
    rfq = repo.rfq_for_org(db, rfq_id, user.org_id, lock=lock)
    if rfq is None:
        raise not_found("RFQ")
    if rfq.status == "open" and rfq.deadline_at <= utcnow():
        rfq.status = "closed"  # the deadline passed since the last background run
        db.flush()
    return rfq


def suppliers(db: Session) -> list[s.SupplierOut]:
    merchants = list_merchants(db, status="active", b2b_only=True)
    found = reliability_for(db, merchants)
    return [s.SupplierOut(id=m.id, display_name=m.display_name, city=m.city, description=m.description,
                          on_time_pct=found[m.id].on_time_pct, is_new=found[m.id].is_new) for m in merchants]


def facts(rfq: Rfq) -> list[str]:
    return [f for f in rfq.line.specifications.split("\n") if f.strip()]


def places(rfq: Rfq) -> list[s.DeliveryPlace]:
    if not rfq.deliveries:  # requests from before delivery places existed
        return [s.DeliveryPlace(label="Main address", pincode=rfq.deliver_to, quantity=rfq.line.quantity)]
    return [s.DeliveryPlace(label=d.label, pincode=d.pincode, quantity=d.quantity) for d in rfq.deliveries]


def questions_out(rfq: Rfq) -> list[s.SupplierQuestionOut]:
    return [s.SupplierQuestionOut(id=q.id, question=q.question, answer=q.answer, created_at=q.created_at) for q in rfq.questions]


def to_out(db: Session, rfq: Rfq) -> s.RfqOut:
    from app.services.award_service import award_out
    award, po = repo.award_for(db, rfq.id), repo.po_for_rfq(db, rfq.id)
    late = {q.merchant_id: q for q in db.scalars(select(SupplierQuote).where(SupplierQuote.rfq_id == rfq.id))}
    sealed = is_sealed(rfq)

    def supplier(x: RfqSupplier) -> s.RfqSupplierOut:
        quote = late.get(x.merchant_id)
        is_late = not sealed and quote is not None and bool(quote.versions) and quote.versions[0].is_late
        return s.RfqSupplierOut(merchant_id=x.merchant_id, name=x.merchant.display_name, status=x.status, is_late=is_late,
                                late_accepted=bool(quote and quote.late_accepted))

    return s.RfqOut(
        id=rfq.id, rfq_no=rfq.rfq_no, title=rfq.title, status=rfq.status, description=rfq.line.description,
        specifications=facts(rfq), quantity=rfq.line.quantity, deliveries=places(rfq), required_by=rfq.required_by,
        required_days=rfq.required_days, deadline_at=rfq.deadline_at, round_no=rfq.round_no,
        min_warranty_months=rfq.min_warranty_months, budget_category=rfq.budget_category,
        weights={"price": rfq.weight_price, "speed": rfq.weight_delivery, "reliability": rfq.weight_reliability},
        created_by=db.get(AppUser, rfq.created_by_user_id).full_name, drafted_by_agent=rfq.created_by_profile_id is not None,
        is_demo=rfq.is_demo, created_at=rfq.created_at, questions=questions_out(rfq), sealed=sealed,
        suppliers=[supplier(x) for x in sorted(rfq.suppliers, key=lambda x: x.merchant.display_name)],
        quotes_received=sum(x.status == "quoted" for x in rfq.suppliers),
        award=award_out(db, rfq, award) if award else None, purchase_order_id=po.id if po else None)
