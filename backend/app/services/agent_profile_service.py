"""Agent applications (reviewed by an operator) and buyer profiles (consent, scopes, limits)."""
from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.errors import conflict, invalid, not_found
from app.core.permissions import Actor
from app.core.security import hash_token, new_token
from app.models import (AgentApp, AgentAuthCode, AgentCall, AgentProfile, AgentProfileVersion, AgentToken, AppUser, Quote)
from app.repositories import agents as repo
from app.repositories import catalogue
from app.schemas.agents import AgentAppCreate, Permissions, ProfileCreate, ProfileOut, RevokeOut
from app.services import agent_spend_service, audit_service, code_service, quote_service
from app.utils.money import format_inr
from app.utils.time import utcnow

CODE_MINUTES = 10
# What each kind of buyer is able to allow at all.
ROLE_SCOPES = {
    "consumer": {"catalogue.read", "quote.create", "order.request", "order.read_own"},
    "requester": {"catalogue.read", "rfq.draft"},
}


def register_app(db: Session, data: AgentAppCreate) -> tuple[AgentApp, str]:
    if db.scalar(select(AgentApp.id).where(AgentApp.name == data.name)):
        raise conflict("NAME_TAKEN", "An agent with this name already exists")
    secret = new_token("ssa")
    app = AgentApp(**data.model_dump(), client_id=new_token("client")[:40], client_secret_hash=hash_token(secret))
    db.add(app)
    db.flush()
    audit_service.record(db, Actor("system"), "agent_app.applied", "agent_app", app.id, {"name": app.name})
    return app, secret


def app_for_connect(db: Session, client_id: str) -> AgentApp:
    app = repo.app_by_client_id(db, client_id)
    if app is None:
        raise not_found("Agent")
    if app.status != "approved":
        raise conflict("AGENT_NOT_APPROVED", f"{app.name} is {app.status} and cannot be connected")
    return app


def _check_permissions(db: Session, user: AppUser, data: Permissions) -> None:
    extra = set(data.scopes) - ROLE_SCOPES[user.role]
    if extra:
        raise invalid("SCOPE_NOT_AVAILABLE", f"Your account cannot grant: {', '.join(sorted(extra))}", "scopes")
    unknown = set(data.category_slugs) - {c.slug for c in catalogue.categories(db)}
    if unknown:
        raise invalid("UNKNOWN_CATEGORY", f"Unknown categories: {', '.join(sorted(unknown))}", "category_slugs")
    if data.approval_mode != "every":
        raise invalid("APPROVAL_NEEDED", "Buying without your approval is switched off. It needs a legal check and a "
                                         "payment partner that supports it", "approval_mode")


def _add_version(db: Session, profile: AgentProfile, data: Permissions) -> None:
    text = (f"{profile.app.name} may use: {', '.join(data.scopes)}. Categories: {', '.join(data.category_slugs)}. It may "
            f"spend up to {format_inr(data.per_order_limit_paise)} at a time and {format_inr(data.monthly_limit_paise)} "
            "a month, after I say yes. It can never approve, pay or change these rights. I am 18 or older.")
    db.add(AgentProfileVersion(
        profile_id=profile.id, version=profile.current_version, scopes=data.scopes, category_slugs=data.category_slugs,
        per_order_limit_paise=data.per_order_limit_paise, monthly_limit_paise=data.monthly_limit_paise,
        approval_mode=data.approval_mode, consent_text=text))
    db.flush()


def connect(db: Session, user: AppUser, data: ProfileCreate) -> tuple[AgentProfile, str]:
    """The buyer's consent. Returns the one-time authorization code that the agent swaps for a token."""
    app = app_for_connect(db, data.client_id)
    _check_permissions(db, user, data)
    code_service.check_code(db, user, "agent", data.code)
    existing = db.scalar(select(AgentProfile).where(AgentProfile.user_id == user.id, AgentProfile.status == "active",
                                                    AgentProfile.agent_app_id == app.id))
    if existing:  # connecting again replaces the old permission
        revoke(db, existing, Actor.user(user))
    profile = AgentProfile(user_id=user.id, agent_app_id=app.id, app=app, current_version=1,
                           expires_at=utcnow() + timedelta(days=data.valid_days))
    db.add(profile)
    db.flush()
    _add_version(db, profile, data)
    raw = new_token("code")
    db.add(AgentAuthCode(profile_id=profile.id, code_hash=hash_token(raw), code_challenge=data.code_challenge,
                         expires_at=utcnow() + timedelta(minutes=CODE_MINUTES)))
    db.flush()
    audit_service.record(db, Actor.user(user), "agent_profile.connected", "agent_profile", profile.id,
                         {"agent": app.name, "scopes": data.scopes})
    return profile, raw


def change(db: Session, profile: AgentProfile, user: AppUser, data: Permissions) -> None:
    """Raising a limit or adding a right needs a one-time code. Lowering works at once."""
    profile = repo.lock_profile(db, profile.id)
    if profile.status != "active":
        raise conflict("PROFILE_INACTIVE", "A stopped profile cannot be changed")
    _check_permissions(db, user, data)
    now = repo.current_version(db, profile)
    raised = (data.per_order_limit_paise > now.per_order_limit_paise or data.monthly_limit_paise > now.monthly_limit_paise
              or set(data.scopes) - set(now.scopes) or set(data.category_slugs) - set(now.category_slugs))
    if raised:
        code_service.check_code(db, user, "agent", data.code)
    profile.current_version += 1
    _add_version(db, profile, data)
    audit_service.record(db, Actor.user(user), "agent_profile.changed", "agent_profile", profile.id,
                         {"version": profile.current_version},
                         before={"per_order_paise": now.per_order_limit_paise, "monthly_paise": now.monthly_limit_paise,
                                 "scopes": now.scopes},
                         after={"per_order_paise": data.per_order_limit_paise, "monthly_paise": data.monthly_limit_paise,
                                "scopes": data.scopes})


def revoke(db: Session, profile: AgentProfile, actor: Actor) -> RevokeOut:
    """Stops the agent at once: tokens end, open requests are cancelled and their stock is freed.

    Paid orders continue and stay with the buyer. Repeating it returns the same result.
    """
    profile = repo.lock_profile(db, profile.id)
    cancelled = released = 0
    if profile.status != "revoked":
        profile.status, profile.revoked_at, profile.refresh_token_hash = "revoked", utcnow(), None
        db.execute(update(AgentToken).where(AgentToken.profile_id == profile.id, AgentToken.revoked_at.is_(None))
                   .values(revoked_at=utcnow()))
        cancelled, released = cancel_open_quotes(db, Quote.agent_profile_id == profile.id)
        audit_service.record(db, actor, "agent_profile.revoked", "agent_profile", profile.id,
                             {"cancelled_requests": cancelled, "released_reservations": released})
    return RevokeOut(status="revoked", revoked_at=profile.revoked_at, cancelled_requests=cancelled,
                     released_reservations=released)


def cancel_open_quotes(db: Session, condition) -> tuple[int, int]:
    """Returns how many approval requests were cancelled and how many reservations were released."""
    from app.repositories.orders import approval_for_quote
    quotes = db.scalars(select(Quote).where(condition, Quote.status == "open").with_for_update(of=Quote)).all()
    requests = 0
    for quote in quotes:
        approval = approval_for_quote(db, quote.id)
        requests += bool(approval and approval.status == "pending")
        quote_service.close_quote(db, quote, "cancelled")
    return requests, len(quotes)


def get_for_user(db: Session, profile_id: UUID, user: AppUser) -> AgentProfile:
    profile = repo.profile_for_user(db, profile_id, user.id)
    if profile is None:
        raise not_found("Agent profile")
    return profile


def to_out(db: Session, profile: AgentProfile) -> ProfileOut:
    version = repo.current_version(db, profile)
    status = "expired" if profile.status == "active" and profile.expires_at <= utcnow() else profile.status
    return ProfileOut(
        id=profile.id, agent_app_id=profile.agent_app_id, agent_name=profile.app.name, developer=profile.app.developer,
        agent_status=profile.app.status, agent_status_note=profile.app.status_note, status=status,
        version=version.version, scopes=version.scopes, category_slugs=version.category_slugs,
        per_order_limit_paise=version.per_order_limit_paise, monthly_limit_paise=version.monthly_limit_paise,
        spent_this_month_paise=agent_spend_service.used_this_month(db, profile.id), approval_mode=version.approval_mode,
        expires_at=profile.expires_at, created_at=profile.created_at,
        last_call_at=db.scalar(select(func.max(AgentCall.created_at)).where(AgentCall.profile_id == profile.id)))
