"""Who is calling, and may they? Every protected endpoint uses one of these dependencies.

People use a session cookie. Agents use a token that works only in the Agent Gateway.
"""
from dataclasses import dataclass
from typing import Annotated
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core import rate_limit
from app.core.config import get_settings
from app.core.errors import AppError, forbidden
from app.core.security import hash_token
from app.db.session import get_db, set_scope
from app.models import AppUser, Merchant, Organization
from app.repositories.identity import merchant_for_org, session_by_hash
from app.utils.time import utcnow

DB = Annotated[Session, Depends(get_db)]
SESSION_COOKIE = "shopsherpa_session"
SELLER_ROLES = ("merchant", "catalogue_manager", "supplier")


@dataclass(frozen=True)
class Actor:
    """Who did something, for the audit log."""
    type: str  # user | agent | system
    id: UUID | None = None
    org_id: UUID | None = None

    @staticmethod
    def user(user: AppUser) -> "Actor":
        return Actor("user", user.id, user.org_id)


SYSTEM = Actor("system")


def is_blocked_demo(org: Organization, email: str = "") -> bool:
    """Demo accounts have a public password. A production server never lets them in, however they got into its database."""
    return get_settings().is_production and (org.is_demo or email.lower().endswith("@shopsherpa.demo"))


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _refuse_agents(request: Request) -> None:
    bearer = request.headers.get("authorization", "")
    if request.headers.get("x-agent-token") or bearer.lower().startswith("bearer agt_"):
        raise AppError(403, "HUMAN_REQUIRED", "Only a signed-in person can do this. An agent token is not accepted")


def _refuse_other_sites(request: Request) -> None:
    """CSRF protection: a browser always says which site sent a changing request."""
    origin = request.headers.get("origin")
    if request.method in ("GET", "HEAD", "OPTIONS") or not origin:
        return
    if origin not in get_settings().cors_origin_list and urlsplit(origin).netloc != request.headers.get("host"):
        raise AppError(403, "WRONG_ORIGIN", "This request came from another website")


def optional_user(request: Request, db: DB) -> AppUser | None:
    _refuse_agents(request)
    raw = request.cookies.get(SESSION_COOKIE)
    session = session_by_hash(db, hash_token(raw)) if raw else None
    if session is None or session.revoked_at or session.expires_at <= utcnow():
        rate_limit.check(f"visitor:{client_ip(request)}", get_settings().requests_per_minute)
        return None
    user = db.get(AppUser, session.user_id)
    if user is None or not user.is_active or is_blocked_demo(user.organization, user.email):
        return None
    _refuse_other_sites(request)
    rate_limit.check(f"user:{user.id}", get_settings().requests_per_minute)
    merchant = merchant_for_org(db, user.org_id) if user.role in SELLER_ROLES else None
    set_scope(db, user.org_id, merchant.id if merchant else None, system=user.role == "operator")
    return user


OptionalUser = Annotated[AppUser | None, Depends(optional_user)]


def current_user(user: OptionalUser) -> AppUser:
    if user is None:
        raise AppError(401, "NOT_AUTHENTICATED", "Please sign in")
    return user


CurrentUser = Annotated[AppUser, Depends(current_user)]


def _require(*roles: str):
    def check(user: CurrentUser) -> AppUser:
        if user.role not in roles:
            raise forbidden(f"This action needs one of these roles: {', '.join(roles)}")
        return user
    return Depends(check)


Consumer = Annotated[AppUser, _require("consumer")]
Buyer = Annotated[AppUser, _require("consumer", "requester")]  # people who may connect an agent
Seller = Annotated[AppUser, _require(*SELLER_ROLES)]
MerchantOwner = Annotated[AppUser, _require("merchant", "supplier")]  # money matters: not the catalogue manager
Requester = Annotated[AppUser, _require("requester")]
Approver = Annotated[AppUser, _require("approver")]
BusinessUser = Annotated[AppUser, _require("requester", "approver")]
OrgAdmin = Annotated[AppUser, _require("requester", "merchant", "supplier")]
Operator = Annotated[AppUser, _require("operator")]


def current_merchant(db: DB, user: Seller) -> Merchant:
    merchant = merchant_for_org(db, user.org_id)
    if merchant is None:
        raise forbidden("Your organization has no merchant profile")
    return merchant


def active_merchant(merchant: Annotated[Merchant, Depends(current_merchant)]) -> Merchant:
    if merchant.status not in ("active", "paused"):
        raise forbidden("Your merchant account is not active yet. Complete the details and wait for the review")
    return merchant


MyMerchant = Annotated[Merchant, Depends(current_merchant)]
ActiveMerchant = Annotated[Merchant, Depends(active_merchant)]
