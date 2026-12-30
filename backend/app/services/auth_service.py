"""Accounts and sign-in sessions."""
from datetime import timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.crypto import blind_index
from app.core.errors import AppError, conflict
from app.core.permissions import Actor, is_blocked_demo
from app.core.security import hash_password, hash_token, new_token, verify_password
from app.models import AppUser, LoginFailure, Merchant, Organization, ReturnRule, UserSession
from app.repositories.identity import user_by_email
from app.schemas.identity import ColleagueCreate, RegisterRequest, SessionOut, UserOut
from app.services import audit_service
from app.utils.time import utcnow

_ORG_KIND = {"consumer": "personal", "merchant": "merchant", "business": "business"}


def register(db: Session, data: RegisterRequest) -> AppUser:
    if user_by_email(db, data.email):
        raise conflict("EMAIL_TAKEN", "An account with this e-mail already exists")
    org = Organization(name=data.organization_name or data.full_name, kind=_ORG_KIND[data.account_type])
    db.add(org)
    db.flush()
    role = {"consumer": "consumer", "business": "requester"}.get(
        data.account_type, "supplier" if data.supplies_b2b else "merchant")
    user = AppUser(org_id=org.id, organization=org, email=data.email.lower(), full_name=data.full_name, role=role,
                   password_hash=hash_password(data.password), pincode=data.pincode)
    db.add(user)
    if data.account_type == "merchant":
        merchant = Merchant(org_id=org.id, display_name=org.name, legal_name=org.name, status="registered",
                            supplies_b2b=data.supplies_b2b, support_email=data.email.lower())
        db.add(merchant)
        db.flush()
        db.add(ReturnRule(merchant_id=merchant.id))
    db.flush()
    audit_service.record(db, Actor.user(user), "user.registered", "app_user", user.id, {"role": role})
    return user


def add_colleague(db: Session, admin: AppUser, data: ColleagueCreate) -> AppUser:
    allowed = ("requester", "approver") if admin.role == "requester" else ("catalogue_manager",)
    if data.role not in allowed:
        raise AppError(422, "ROLE_NOT_ALLOWED", f"You can add: {', '.join(allowed)}", field="role")
    if user_by_email(db, data.email):
        raise conflict("EMAIL_TAKEN", "An account with this e-mail already exists")
    user = AppUser(org_id=admin.org_id, organization=admin.organization, email=data.email.lower(),
                   full_name=data.full_name, role=data.role, password_hash=hash_password(data.password),
                   spending_limit_paise=data.spending_limit_paise if data.role == "requester" else 0)
    db.add(user)
    db.flush()
    audit_service.record(db, Actor.user(admin), "user.added", "app_user", user.id, {"role": data.role})
    return user


def login(db: Session, email: str, password: str) -> AppUser:
    """The answer is the same for a wrong password and an unknown e-mail."""
    s, key = get_settings(), blind_index(email)
    since = utcnow() - timedelta(minutes=s.login_lock_minutes)
    failures = db.scalar(select(func.count()).select_from(LoginFailure).where(LoginFailure.email_hash == key,
                                                                              LoginFailure.created_at > since))
    if failures >= s.login_max_failures:
        raise AppError(423, "LOGIN_LOCKED", f"Too many failed attempts. Try again in {s.login_lock_minutes} minutes")
    user = user_by_email(db, email)
    if (not verify_password(password, user.password_hash if user else None) or not user.is_active
            or is_blocked_demo(user.organization, user.email)):
        db.add(LoginFailure(email_hash=key))
        db.commit()
        raise AppError(401, "INVALID_LOGIN", "The e-mail or password is wrong")
    audit_service.record(db, Actor.user(user), "user.signed_in", "app_user", user.id)
    return user


def start_session(db: Session, user: AppUser) -> tuple[SessionOut, str]:
    """Returns the answer and the raw token, which only goes into the cookie."""
    raw, expires = new_token("ses"), utcnow() + timedelta(hours=get_settings().session_hours)
    db.add(UserSession(user_id=user.id, token_hash=hash_token(raw), expires_at=expires))
    db.flush()
    return SessionOut(user=user_out(user), expires_at=expires), raw


def end_session(db: Session, raw: str | None) -> None:
    if raw:
        db.execute(update(UserSession).where(UserSession.token_hash == hash_token(raw)).values(revoked_at=utcnow()))


def delete_account(db: Session, user: AppUser) -> list[str]:
    """Removes personal data. Orders stay, because tax law asks for them; they no longer show a name."""
    from app.models import Address, AgentProfile, CartItem
    from app.services import agent_profile_service
    for profile in db.scalars(select(AgentProfile).where(AgentProfile.user_id == user.id,
                                                         AgentProfile.status == "active")).all():
        agent_profile_service.revoke(db, profile, Actor.user(user))
    for model in (Address, CartItem):
        for row in db.scalars(select(model).where(model.user_id == user.id)).all():
            db.delete(row)
    kept = ["orders and payments (tax records)", "audit history"]
    user.full_name, user.email = "Deleted user", f"deleted-{user.id}@invalid.shopsherpa"
    user.is_active, user.pincode, user.password_hash = False, None, "!"
    user.organization.name = "Deleted user"
    db.execute(update(UserSession).where(UserSession.user_id == user.id).values(revoked_at=utcnow()))
    audit_service.record(db, Actor.user(user), "user.deleted", "app_user", user.id, {"kept": kept})
    return kept


def user_out(user: AppUser) -> UserOut:
    fields = {c: getattr(user, c) for c in ("id", "email", "full_name", "role", "org_id", "pincode",
                                            "spending_limit_paise")}
    return UserOut(**fields, organization_name=user.organization.name)
