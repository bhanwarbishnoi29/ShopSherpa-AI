"""Platform operator: reviews, monitoring, open cases and the audit log. All of it runs in the system scope."""
from collections import Counter, defaultdict
from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.crypto import decrypt
from app.core.errors import conflict, invalid, not_found
from app.core.permissions import Actor
from app.models import (AgentApp, AgentCall, AgentProfile, AiCall, AppUser, AuditEvent, CustomerOrder, FeedRun,
                        MatchDecision, Merchant, OpsCase, Organization, ProductCorrection, Quote)
from app.repositories.identity import list_merchants
from app.schemas.operations import AgentActivity, AuditOut, MerchantReview, OperationsSummary
from app.services import audit_service, notification_service
from app.services.agent_profile_service import cancel_open_quotes
from app.services.merchant_service import documents_for_operator
from app.utils.time import utcnow

_LIMIT_CODES = ("ORDER_LIMIT", "MONTH_LIMIT")
_RIGHTS_CODES = ("SCOPE_MISSING", "CATEGORY_NOT_ALLOWED")
_APP_MOVES = {"pending": {"approved", "stopped"}, "approved": {"paused", "stopped"}, "paused": {"approved", "stopped"},
              "stopped": set()}


def _need_note(note: str) -> None:
    if len(note.strip()) < 5:
        raise invalid("NOTE_REQUIRED", "Write a short reason. The other side will see it", "note")


def merchant_reviews(db: Session) -> list[MerchantReview]:
    return [MerchantReview(
        id=m.id, display_name=m.display_name, legal_name=m.legal_name, gstin=decrypt(m.gstin_encrypted),
        address=decrypt(m.address_encrypted), status=m.status, review_flags=m.review_flags, review_note=m.review_note,
        supplies_b2b=m.supplies_b2b, city=m.city, created_at=m.created_at, documents=documents_for_operator(db, m.id))
        for m in list_merchants(db)]


def set_merchant_status(db: Session, merchant_id: UUID, status: str, note: str, operator: AppUser) -> None:
    merchant = db.scalar(select(Merchant).where(Merchant.id == merchant_id).with_for_update(of=Merchant))
    if merchant is None:
        raise not_found("Merchant")
    if status == "active" and merchant.status not in ("under_review", "closed"):
        raise conflict("INVALID_STATUS", f"A merchant that is {merchant.status.replace('_', ' ')} cannot be approved")
    if status != "active":
        _need_note(note)
    old, merchant.status = merchant.status, "registered" if status == "send_back" else status
    merchant.review_note = note or None
    audit_service.record(db, Actor.user(operator), f"merchant.{status}", "merchant", merchant.id, {"note": note},
                         org_id=merchant.org_id, before={"status": old}, after={"status": merchant.status})
    title = {"active": "Your shop is approved. You can upload products now", "closed": "Your shop was closed",
             "send_back": "Please correct your business details"}[status]
    notification_service.notify(db, merchant.org_id, "review", title, note, "/merchant/profile")
    db.flush()


def set_agent_status(db: Session, app_id: UUID, status: str, note: str, operator: AppUser) -> AgentApp:
    """Pausing blocks new calls. Stopping is final and also cancels the agent's open quotes. Buyers see the note."""
    app = db.scalar(select(AgentApp).where(AgentApp.id == app_id).with_for_update())
    if app is None:
        raise not_found("Agent")
    if status not in _APP_MOVES[app.status]:
        raise conflict("INVALID_STATUS", f"An agent that is {app.status} cannot become {status}")
    if status != "approved":
        _need_note(note)
    app.status, app.status_note = status, note or None
    profiles = select(AgentProfile.id).where(AgentProfile.agent_app_id == app.id)
    if status == "stopped":
        cancel_open_quotes(db, Quote.agent_profile_id.in_(profiles))
    if status != "approved":
        for user_id in set(db.scalars(select(AgentProfile.user_id).where(AgentProfile.id.in_(profiles), AgentProfile.status == "active"))):
            notification_service.notify(db, db.get(AppUser, user_id).org_id, "agent",
                                        f"ShopSherpa has {status} the agent {app.name}", note, "/agents")
    audit_service.record(db, Actor.user(operator), f"agent_app.{status}", "agent_app", app.id, {"name": app.name, "note": note})
    db.flush()
    return app


def agent_activity(db: Session, hours: int = 24) -> list[AgentActivity]:
    """Counts and simple, explainable flags from the call log. A person decides what to do."""
    since = utcnow() - timedelta(hours=hours)
    rows = db.execute(select(AgentProfile.agent_app_id, AgentCall.tool, AgentCall.outcome, AgentCall.refusal_code,
                             func.count(), func.max(AgentCall.created_at))
                      .join(AgentProfile, AgentProfile.id == AgentCall.profile_id).where(AgentCall.created_at > since)
                      .group_by(AgentProfile.agent_app_id, AgentCall.tool, AgentCall.outcome, AgentCall.refusal_code)).all()
    grouped = defaultdict(list)
    for app_id, *rest in rows:
        grouped[app_id].append(rest)

    def per_app(model, column) -> dict:
        return dict(db.execute(select(AgentProfile.agent_app_id, func.count(column.distinct())).join(
            AgentProfile, AgentProfile.id == model.agent_profile_id).where(model.created_at > since)
            .group_by(AgentProfile.agent_app_id)).all())

    quotes, orders = per_app(Quote, Quote.id), per_app(CustomerOrder, CustomerOrder.id)
    buyers = dict(db.execute(select(AgentProfile.agent_app_id, func.count(AgentProfile.user_id.distinct()))
                             .where(AgentProfile.status == "active").group_by(AgentProfile.agent_app_id)).all())
    out = []
    for app_id, parts in grouped.items():
        app, calls = db.get(AgentApp, app_id), sum(p[3] for p in parts)
        reasons = Counter()
        for _, outcome, code, n, _ in parts:
            reasons.update({code: n} if outcome != "ok" else {})
        q, o = quotes.get(app_id, 0), orders.get(app_id, 0)
        out.append(AgentActivity(
            app_id=app_id, agent_name=app.name, status=app.status, buyers=buyers.get(app_id, 0), calls=calls, quotes=q,
            refused_pct=round(100 * reasons.total() / calls, 1), orders=o, quotes_to_orders_pct=round(100 * o / q, 1) if q else None,
            top_reasons=dict(reasons.most_common(4)), flags=_flags(reasons, calls), last_call_at=max(p[4] for p in parts)))
    return sorted(out, key=lambda r: (-len(r.flags), -r.refused_pct, r.agent_name))


def _flags(reasons: Counter, calls: int) -> list[str]:
    limits, rights = sum(reasons[c] for c in _LIMIT_CODES), sum(reasons[c] for c in _RIGHTS_CODES)
    stopped, fast = reasons["PROFILE_INACTIVE"], reasons["RATE_LIMITED"] + reasons["TOO_MANY_OPEN_QUOTES"]
    checks = ((limits >= 3, f"Tried to pass a spending limit {limits} times"),
              (rights >= 3, f"Tried tools or categories without permission {rights} times"),
              (fast >= 3, f"Asked too often {fast} times"),
              (stopped >= 3, f"Kept calling {stopped} times after the buyer stopped it"),
              (calls >= 10 and reasons.total() / calls > 0.5, "More than half of the calls were refused"))
    return [text for found, text in checks if found]


def summary(db: Session) -> OperationsSummary:
    def count(model, *where) -> int:
        return db.scalar(select(func.count()).select_from(model).where(*where)) or 0

    day = utcnow() - timedelta(hours=24)
    return OperationsSummary(
        merchants_waiting=count(Merchant, Merchant.status == "under_review"),
        agents_waiting=count(AgentApp, AgentApp.status == "pending"), joins_waiting=count(MatchDecision, MatchDecision.status == "waiting"),
        corrections_waiting=count(ProductCorrection, ProductCorrection.status == "waiting"),
        open_cases=count(OpsCase, OpsCase.status == "open"), agent_calls_24h=count(AgentCall, AgentCall.created_at > day),
        agent_refusals_24h=count(AgentCall, AgentCall.created_at > day, AgentCall.outcome != "ok"),
        orders_24h=count(CustomerOrder, CustomerOrder.created_at > day),
        failed_feeds_24h=count(FeedRun, FeedRun.created_at > day, FeedRun.status == "blocked"),
        ai_cost_today_paise=float(db.scalar(select(func.coalesce(func.sum(AiCall.cost_paise), 0)).where(AiCall.created_at > day))))


def close_case(db: Session, case_id: UUID, note: str, operator: AppUser) -> OpsCase:
    case = db.scalar(select(OpsCase).where(OpsCase.id == case_id).with_for_update())
    if case is None:
        raise not_found("Case")
    if case.status == "closed":
        raise conflict("ALREADY_CLOSED", "This case is already closed")
    case.status, case.closing_note = "closed", note
    order = db.get(CustomerOrder, case.order_id) if case.order_id else None
    if order:
        notification_service.notify(db, order.org_id, "help", f"Answer about order {order.order_no}", note, f"/orders/{order.id}")
    audit_service.record(db, Actor.user(operator), "case.closed", "ops_case", case.id, {"note": note})
    db.flush()
    return case


def audit_query(*, org_id: UUID | None = None, action: str | None = None):
    query = select(AuditEvent).order_by(AuditEvent.created_at.desc())
    if org_id:
        query = query.where(AuditEvent.org_id == org_id)
    return query.where(AuditEvent.action.startswith(action, autoescape=True)) if action else query


def audit_out(db: Session, events: list[AuditEvent]) -> list[AuditOut]:
    users = dict(db.execute(select(AppUser.id, AppUser.full_name).where(
        AppUser.id.in_({e.actor_id for e in events if e.actor_type == "user"}))).all())
    agents = dict(db.execute(select(AgentProfile.id, AgentApp.name).join(AgentApp).where(
        AgentProfile.id.in_({e.actor_id for e in events if e.actor_type == "agent"}))).all())
    orgs = dict(db.execute(select(Organization.id, Organization.name).where(
        Organization.id.in_({e.org_id for e in events if e.org_id}))).all())
    return [AuditOut(id=e.id, created_at=e.created_at, actor_type=e.actor_type,
                     actor_name=users.get(e.actor_id) or agents.get(e.actor_id) or "System",
                     organization=orgs.get(e.org_id), action=e.action, entity_type=e.entity_type,
                     entity_id=e.entity_id, details=e.details, before=e.before, after=e.after) for e in events]
