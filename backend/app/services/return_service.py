"""Returns: choose items, reason and solution. The rules calculate the refund."""
from collections import Counter
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import conflict, invalid, not_found
from app.core.permissions import Actor
from app.models import AppUser, CustomerOrder, ReturnLine, ReturnRequest, ReturnRule, StoredFile
from app.schemas.checkout import ReturnCreate, ReturnReport
from app.services import audit_service, notification_service, refund_service
from app.utils.money import format_inr
from app.utils.time import business_today

SELLER_FAULT = ("damaged", "wrong_item", "not_as_described")


def refund_amount(order: CustomerOrder, quantities: dict[UUID, int], seller_fault: bool, return_cost: int) -> int:
    """The price paid for these pieces with their share of the discount.

    Seller's fault: plus the delivery charge when everything goes back. Changed mind: minus the return cost.
    Example: 3 pieces of 500 with 150 discount, one returned: 500 - 50 = 450.
    """
    goods = sum(line.unit_price_paise * quantities.get(line.id, 0) for line in order.lines)
    everything = goods == order.goods_paise
    share = goods / order.goods_paise
    amount = goods - round(order.discount_paise * share) + round(order.gst_added_paise * share)
    if seller_fault and everything:
        amount += order.delivery_paise
    return max(0, amount - (0 if seller_fault else return_cost))


def request_return(db: Session, order: CustomerOrder, data: ReturnCreate, user: AppUser) -> ReturnRequest:
    seller_fault = data.reason_code in SELLER_FAULT
    if order.status not in ("delivered", "returned"):
        raise conflict("NOT_DELIVERED", "Only a delivered order can be returned")
    # Damaged or wrong goods can be reported for at least 7 days, whatever the shop rule says.
    rule = db.scalar(select(ReturnRule).where(ReturnRule.merchant_id == order.merchant_id))
    days = max(rule.window_days if rule else 0, 7 if seller_fault else 0)
    if (business_today() - order.delivered_at.date()).days > days:
        raise conflict("RETURN_WINDOW_CLOSED", "The return period for this order is over")
    if data.reason_code == "damaged":
        photo = db.get(StoredFile, data.photo_file_id) if data.photo_file_id else None
        if photo is None or photo.kind != "return_photo" or photo.org_id != user.org_id:
            raise invalid("PHOTO_REQUIRED", "Add a photo of the damage", "photo_file_id")
    if data.reason_code == "changed_mind" and data.solution != "refund":
        raise invalid("WRONG_SOLUTION", "If you changed your mind, the solution is a refund", "solution")
    quantities = _check_items(db, order, data)
    cost = rule.return_cost_paise if rule else 0
    amount = refund_amount(order, quantities, seller_fault, cost) if data.solution == "refund" else 0
    # A clear case is approved at once: the buyer changed their mind inside the period.
    clear = data.reason_code == "changed_mind"
    request = ReturnRequest(order_id=order.id, order=order, reason_code=data.reason_code, solution=data.solution,
                            reason=data.reason, photo_file_id=data.photo_file_id, refund_paise=amount,
                            status="approved" if clear else "requested",
                            merchant_note="Approved by the return rule. Send the item back." if clear else None)
    request.lines = [ReturnLine(order_line_id=k, quantity=q) for k, q in quantities.items()]
    db.add(request)
    db.flush()
    audit_service.record(db, Actor.user(user), "return.requested", "return_request", request.id,
                         {"reason": data.reason_code, "solution": data.solution})
    notification_service.notify(db, order.merchant.org_id, "return", f"Return for order {order.order_no}: "
                                f"{data.reason_code.replace('_', ' ')}", data.reason, "/merchant/returns")
    return request


def _check_items(db: Session, order: CustomerOrder, data: ReturnCreate) -> dict[UUID, int]:
    bought = {line.id: line.quantity for line in order.lines}
    earlier = dict(db.execute(select(ReturnLine.order_line_id, func.sum(ReturnLine.quantity)).join(ReturnRequest)
                              .where(ReturnRequest.order_id == order.id, ReturnRequest.status != "rejected")
                              .group_by(ReturnLine.order_line_id)).all())
    wanted = {i.order_line_id: i.quantity for i in data.items} if data.items else \
        {k: q - int(earlier.get(k, 0)) for k, q in bought.items() if q > int(earlier.get(k, 0))}
    if not wanted or any(k not in bought or q > bought[k] - int(earlier.get(k, 0)) for k, q in wanted.items()):
        raise invalid("TOO_MANY_ITEMS", "These items were already returned or are not part of the order", "items")
    return wanted


def list_for_merchant(db: Session, merchant_id: UUID) -> list[ReturnRequest]:
    return list(db.scalars(select(ReturnRequest).join(ReturnRequest.order).where(CustomerOrder.merchant_id == merchant_id)
                           .order_by(ReturnRequest.created_at.desc())))


def decide(db: Session, request_id: UUID, merchant_id: UUID, decision: str, note: str, actor: Actor) -> ReturnRequest:
    """approve or reject a request, or complete it (goods are back, or the replacement was sent)."""
    request = db.scalar(select(ReturnRequest).join(ReturnRequest.order).where(
        ReturnRequest.id == request_id, CustomerOrder.merchant_id == merchant_id).with_for_update(of=ReturnRequest))
    if request is None:
        raise not_found("Return request")
    allowed = {"approve": "requested", "reject": "requested", "complete": "approved"}
    if request.status != allowed[decision]:
        raise conflict("RETURN_DECIDED", f"This return is already {request.status}")
    if decision == "reject" and len(note) < 5:
        raise invalid("NOTE_REQUIRED", "Give the buyer a reason when you reject a return", "note")
    request.merchant_note = note or request.merchant_note
    request.status = {"approve": "approved", "reject": "rejected", "complete": "completed"}[decision]
    # The seller's fault: refund on approval. Changed mind: refund when the item is back.
    pay_now = (decision == "approve" and request.reason_code in SELLER_FAULT) or \
        (decision == "complete" and request.reason_code not in SELLER_FAULT)
    if pay_now and request.solution == "refund" and request.refund_paise:
        refund_service.create(db, request.order.payment_intent_id, request.refund_paise,
                              f"Return for order {request.order.order_no}", request.id)
        if decision == "approve":
            request.status = "completed"
        _mark_returned(db, request.order)
    audit_service.record(db, actor, f"return.{request.status}", "return_request", request.id, {"note": note},
                         org_id=request.order.org_id)
    text = {"approved": "was approved", "rejected": "was rejected", "completed": "is finished"}[request.status]
    amount = f" {format_inr(request.refund_paise)} is on its way back." if pay_now and request.refund_paise else ""
    notification_service.notify(db, request.order.org_id, "return", f"Your return for {request.order.order_no} {text}.{amount}",
                                note, f"/orders/{request.order_id}")
    db.flush()
    return request


def _mark_returned(db: Session, order: CustomerOrder) -> None:
    returned = db.scalar(select(func.coalesce(func.sum(ReturnLine.quantity), 0)).join(ReturnRequest).where(
        ReturnRequest.order_id == order.id, ReturnRequest.status == "completed", ReturnRequest.solution == "refund"))
    if returned >= sum(line.quantity for line in order.lines):
        order.status = "returned"


def by_reason(db: Session, merchant_id: UUID) -> list[ReturnReport]:
    rows = Counter(r.reason_code for r in list_for_merchant(db, merchant_id))
    return [ReturnReport(reason_code=k, count=n) for k, n in rows.most_common()]
