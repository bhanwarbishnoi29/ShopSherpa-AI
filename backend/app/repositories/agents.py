from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AgentApp, AgentAuthCode, AgentCall, AgentProfile, AgentProfileVersion, AgentToken, Approval
from app.utils.time import utcnow


def app_by_client_id(db: Session, client_id: str) -> AgentApp | None:
    return db.scalar(select(AgentApp).where(AgentApp.client_id == client_id))


def profile_by_refresh_hash(db: Session, token_hash: str) -> AgentProfile | None:
    return db.scalar(select(AgentProfile).where(AgentProfile.refresh_token_hash == token_hash))


def auth_code_by_hash(db: Session, code_hash: str) -> AgentAuthCode | None:
    return db.scalar(select(AgentAuthCode).where(AgentAuthCode.code_hash == code_hash).with_for_update())


def profile_for_user(db: Session, profile_id: UUID, user_id: UUID) -> AgentProfile | None:
    return db.scalar(select(AgentProfile).where(AgentProfile.id == profile_id, AgentProfile.user_id == user_id))


def lock_profile(db: Session, profile_id: UUID) -> AgentProfile:
    """Calls for one profile run one at a time, so two calls cannot both use the last of a limit."""
    return db.scalar(select(AgentProfile).where(AgentProfile.id == profile_id)
                     .with_for_update(of=AgentProfile).execution_options(populate_existing=True))


def current_version(db: Session, profile: AgentProfile) -> AgentProfileVersion:
    return db.scalar(select(AgentProfileVersion).where(AgentProfileVersion.profile_id == profile.id,
                                                       AgentProfileVersion.version == profile.current_version))


def token_by_hash(db: Session, token_hash: str) -> AgentToken | None:
    return db.scalar(select(AgentToken).where(AgentToken.token_hash == token_hash))


def calls_since(db: Session, profile_id: UUID, minutes: int) -> int:
    return db.scalar(select(func.count()).select_from(AgentCall).where(
        AgentCall.profile_id == profile_id, AgentCall.created_at > utcnow() - timedelta(minutes=minutes)))


def new_requests_since(db: Session, profile_id: UUID, minutes: int) -> int:
    """Approval requests, not status checks."""
    return db.scalar(select(func.count()).select_from(Approval).where(
        Approval.requested_by_profile_id == profile_id, Approval.created_at > utcnow() - timedelta(minutes=minutes)))
