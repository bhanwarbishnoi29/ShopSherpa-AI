"""A person recommends with a reason. Above the requester's limit, another person approves."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError, conflict, invalid
from app.core.permissions import SYSTEM, Actor
from app.models import AppUser, Award, Rfq
from app.repositories import b2b as repo
from app.schemas import b2b as s
from app.services import audit_service, budget_service, notification_service
from app.services.comparison_service import compare
from app.utils.money import format_inr
from app.utils.time import business_today, utcnow


def recommend(db: Session, rfq: Rfq, user: AppUser, data: s.RecommendRequest) -> Award:
    if rfq.status not in ("closed", "rejected"):
        raise conflict("WRONG_STATUS", f"A recommendation is not possible while the request is {rfq.status.replace('_', ' ')}")
    result = compare(db, rfq)
    row = next((r for r in result.rows if r.merchant_id == data.merchant_id), None)
    if row is None:
        raise conflict("NO_SUCH_QUOTE", "This supplier has no quotation in the comparison")
    problems = [*row.unmet, *(["only one quotation"] if len(result.rows) < 2 else [])]
    if problems and len(data.extra_reason.strip()) < 10:
        raise invalid("EXTRA_REASON_NEEDED", f"Explain why this is acceptable: {'; '.join(problems)}", "extra_reason",
                      {"problems": problems})
    _check_valid(row.valid_until)

    award = repo.award_for(db, rfq.id) or Award(rfq_id=rfq.id)
    award.quote_version_id = repo.supplier_quote(db, rfq.id, data.merchant_id).current.id
    award.merchant_id, award.recommended_by_user_id, award.score = data.merchant_id, user.id, row.points
    award.reason = data.reason + (f" ({'; '.join(problems)}: {data.extra_reason})" if problems else "")
    award.comparison = " ".join(result.explanation)
    award.decided_by_user_id = award.decided_at = award.decision_note = award.question = award.question_answer = None
    # The limit counts what the company really pays, GST included, plus the same item in the last 14 days.
    together = row.total_paise + budget_service.same_item_total(db, rfq)
    needs_approval = together > user.spending_limit_paise
    award.status = "pending" if needs_approval else "approved"
    rfq.status = "awaiting_approval" if needs_approval else "approved"
    if not needs_approval:
        award.decided_at = utcnow()
        award.decision_note = f"Within the requester's own limit of {format_inr(user.spending_limit_paise)}"
    db.add(award)
    db.flush()
    db.refresh(award)
    audit_service.record(db, Actor.user(user), "award.recommended", "rfq", rfq.id,
                         {"supplier": row.supplier_name, "points": row.points, "total_paise": row.total_paise,
                          "reason": data.reason})
    if needs_approval:
        notification_service.notify(db, rfq.org_id, "approval", f"Approve {format_inr(row.total_paise)} to {row.supplier_name}?",
                                    data.reason, f"/business/rfqs/{rfq.id}")
    else:
        audit_service.record(db, SYSTEM, "award.approved_within_limit", "rfq", rfq.id, org_id=rfq.org_id)
    return award


def _check_valid(valid_until) -> None:
    if valid_until < business_today():
        raise conflict("QUOTATION_EXPIRED", f"The quotation ended on {valid_until:%d %b}. Ask the supplier to renew it")


def decide(db: Session, rfq: Rfq, user: AppUser, data: s.AwardDecision) -> Award:
    award = repo.award_for(db, rfq.id)
    if award is not None and award.recommended_by_user_id == user.id:
        raise AppError(403, "OWN_REQUEST", "You cannot approve your own recommendation")
    if rfq.status != "awaiting_approval" or award is None:
        raise conflict("WRONG_STATUS", "No purchase is waiting here")
    if data.decision != "approve" and len(data.note.strip()) < 5:
        raise invalid("NOTE_REQUIRED", "Write a comment", "note")
    if data.decision == "ask":
        award.question, award.question_answer = data.note, None
        db.flush()
        audit_service.record(db, Actor.user(user), "award.question", "rfq", rfq.id, {"question": data.note})
        notification_service.notify(db, rfq.org_id, "approval", f"Question about {rfq.title}", data.note, f"/business/rfqs/{rfq.id}")
        return award
    if data.decision == "approve":
        _check_valid(award.quote_version.valid_until)
    award.status = rfq.status = "approved" if data.decision == "approve" else "rejected"
    award.decided_by_user_id, award.decided_at, award.decision_note = user.id, utcnow(), data.note or None
    db.flush()
    audit_service.record(db, Actor.user(user), f"award.{award.status}", "rfq", rfq.id, {"note": data.note})
    return award


def answer_question(db: Session, rfq: Rfq, user: AppUser, text: str) -> None:
    award = repo.award_for(db, rfq.id)
    if award is None or not award.question or rfq.status != "awaiting_approval":
        raise conflict("NO_QUESTION", "There is no open question")
    award.question_answer = text
    db.flush()
    audit_service.record(db, Actor.user(user), "award.question_answered", "rfq", rfq.id, {"answer": text})


def award_out(db: Session, rfq: Rfq, award: Award) -> s.AwardOut:
    v = award.quote_version
    names = {u.id: u.full_name for u in db.scalars(select(AppUser).where(
        AppUser.id.in_({award.recommended_by_user_id, award.decided_by_user_id} - {None})))}
    return s.AwardOut(
        merchant_id=award.merchant_id, supplier_name=award.merchant.display_name, score=award.score, reason=award.reason,
        comparison=award.comparison, status=award.status, landed_paise=v.landed_paise, gst_paise=v.gst_paise,
        total_paise=v.total_paise, delivery_days=v.delivery_days, valid_until=v.valid_until,
        recommended_by=names[award.recommended_by_user_id], decided_by=names.get(award.decided_by_user_id),
        decision_note=award.decision_note, decided_at=award.decided_at, question=award.question,
        question_answer=award.question_answer, checks=_checks(db, rfq, award))


def _checks(db: Session, rfq: Rfq, award: Award) -> list[s.CheckOut]:
    """The facts an approver needs at a glance."""
    result = compare(db, rfq)
    count, top = len(result.rows), result.rows[0]
    checks = [s.CheckOut(ok=count >= 2, title=f"{count} quotation{'s' if count != 1 else ''}",
                         text=f"Prices were sealed until {rfq.deadline_at:%d %b}")]
    budget = budget_service.left_for(db, rfq)
    if budget:
        left = budget.left_paise if rfq.status != "ordered" else budget.left_paise + award.quote_version.total_paise
        checks.append(s.CheckOut(ok=award.quote_version.total_paise <= left, title="Budget", text=(
            f"{format_inr(award.quote_version.total_paise)} of {format_inr(left)} left for {budget.category}")))
    earlier = budget_service.same_item_total(db, rfq)
    checks.append(s.CheckOut(ok=earlier == 0, title="No split" if earlier == 0 else "Possible split", text=(
        "No other order for this item in the last 14 days" if earlier == 0
        else f"{format_inr(earlier)} for the same item in the last 14 days")))
    mine = next((r for r in result.rows if r.merchant_id == award.merchant_id), None)
    if mine and mine.unmet:
        checks.append(s.CheckOut(ok=False, title="Condition not met", text=", ".join(mine.unmet)))
    if mine and top.merchant_id != award.merchant_id:
        checks.append(s.CheckOut(ok=False, title="Not the most points",
                                 text=f"{top.supplier_name} has {top.points}, {mine.supplier_name} has {mine.points}"))
    return checks
