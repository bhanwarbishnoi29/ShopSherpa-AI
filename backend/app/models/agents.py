import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, Index, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedMixin, IdMixin, fk


class AgentApp(IdMixin, CreatedMixin, Base):
    """An outside AI assistant that applied to use the gateway. An operator reviews it."""
    __tablename__ = "agent_app"
    __table_args__ = (CheckConstraint("status in ('pending','approved','paused','stopped')", name="status"),)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    developer: Mapped[str] = mapped_column(String(120))
    contact_email: Mapped[str] = mapped_column(String(254))
    description: Mapped[str] = mapped_column(String(1000), default="")
    status: Mapped[str] = mapped_column(String(20), default="pending")
    client_id: Mapped[str] = mapped_column(String(60), unique=True)
    client_secret_hash: Mapped[str] = mapped_column(String(64))
    # Where the browser goes back to after consent.
    redirect_uri: Mapped[str] = mapped_column(String(300), default="", server_default="")
    privacy_url: Mapped[str] = mapped_column(String(300), default="", server_default="")
    status_note: Mapped[str | None] = mapped_column(String(300))  # why an operator paused or stopped it


class AgentProfile(IdMixin, CreatedMixin, Base):
    """One buyer's permission for one agent."""
    __tablename__ = "agent_profile"
    __table_args__ = (
        CheckConstraint("status in ('active','revoked')", name="status"),
        Index("uq_agent_profile_one_active", "user_id", "agent_app_id", unique=True,
              postgresql_where="status = 'active'"),
    )
    user_id: Mapped[uuid.UUID] = fk("app_user.id")
    agent_app_id: Mapped[uuid.UUID] = fk("agent_app.id")
    status: Mapped[str] = mapped_column(String(20), default="active")
    # The agent uses it to get a new 30-minute token. It ends together with the profile.
    refresh_token_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    current_version: Mapped[int] = mapped_column(default=1)
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]
    app: Mapped[AgentApp] = relationship(lazy="joined")


class AgentProfileVersion(IdMixin, CreatedMixin, Base):
    """Permissions are never edited in place: each change adds a version, so history is provable."""
    __tablename__ = "agent_profile_version"
    __table_args__ = (
        UniqueConstraint("profile_id", "version"),
        CheckConstraint("per_order_limit_paise > 0 and monthly_limit_paise >= per_order_limit_paise", name="limits"),
        CheckConstraint("approval_mode in ('every','above_amount')", name="approval_mode"),
    )
    profile_id: Mapped[uuid.UUID] = fk("agent_profile.id", ondelete="CASCADE")
    version: Mapped[int]
    scopes: Mapped[list] = mapped_column(JSONB)
    category_slugs: Mapped[list] = mapped_column(JSONB)
    per_order_limit_paise: Mapped[int]
    monthly_limit_paise: Mapped[int]
    approval_mode: Mapped[str] = mapped_column(String(20))
    consent_text: Mapped[str] = mapped_column(Text)


class AgentAuthCode(IdMixin, CreatedMixin, Base):
    """The one-time code between consent and the first token (OAuth authorization code with PKCE)."""
    __tablename__ = "agent_auth_code"
    profile_id: Mapped[uuid.UUID] = fk("agent_profile.id", ondelete="CASCADE")
    code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    code_challenge: Mapped[str | None] = mapped_column(String(128))
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]


class AgentToken(IdMixin, CreatedMixin, Base):
    __tablename__ = "agent_token"
    profile_id: Mapped[uuid.UUID] = fk("agent_profile.id", ondelete="CASCADE")
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]


class AgentCall(IdMixin, CreatedMixin, Base):
    """Every tool call, allowed or refused, with the reason."""
    __tablename__ = "agent_call"
    __table_args__ = (Index("ix_agent_call_profile_time", "profile_id", "created_at"),)
    profile_id: Mapped[uuid.UUID] = fk("agent_profile.id", index=False)
    profile_version: Mapped[int]
    tool: Mapped[str] = mapped_column(String(60))
    purpose: Mapped[str] = mapped_column(String(200), default="", server_default="")
    outcome: Mapped[str] = mapped_column(String(10))  # ok | refused | error
    refusal_code: Mapped[str | None] = mapped_column(String(60))
    refusal_reason: Mapped[str | None] = mapped_column(String(500))
    arguments: Mapped[dict] = mapped_column(JSONB, default=dict)
    duration_ms: Mapped[int] = mapped_column(default=0)
    request_id: Mapped[str | None] = mapped_column(String(20))


class AgentSpend(IdMixin, CreatedMixin, Base):
    """Counts towards the monthly limit while open (approval asked) or spent (ordered)."""
    __tablename__ = "agent_spend"
    __table_args__ = (CheckConstraint("status in ('open','spent','released')", name="status"),
                      Index("ix_agent_spend_profile_month", "profile_id", "month"))
    profile_id: Mapped[uuid.UUID] = fk("agent_profile.id", index=False)
    quote_id: Mapped[uuid.UUID] = fk("quote.id", unique=True)
    month: Mapped[str] = mapped_column(String(7))
    amount_paise: Mapped[int]
    status: Mapped[str] = mapped_column(String(10), default="open")
