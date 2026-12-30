import uuid

from sqlalchemy import CheckConstraint, Index, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedMixin, IdMixin, fk


class AuditEvent(IdMixin, CreatedMixin, Base):
    """Append-only history: a database trigger refuses UPDATE and DELETE."""
    __tablename__ = "audit_event"
    __table_args__ = (Index("ix_audit_event_entity", "entity_type", "entity_id"),)
    org_id: Mapped[uuid.UUID | None] = fk("organization.id")
    actor_type: Mapped[str] = mapped_column(String(10))  # user | agent | system
    actor_id: Mapped[uuid.UUID | None]
    action: Mapped[str] = mapped_column(String(60), index=True)
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[uuid.UUID | None]
    details: Mapped[dict] = mapped_column(JSONB, default=dict)
    before: Mapped[dict | None] = mapped_column(JSONB)  # changed fields only
    after: Mapped[dict | None] = mapped_column(JSONB)
    request_id: Mapped[str | None] = mapped_column(String(20))


class OpsCase(IdMixin, CreatedMixin, Base):
    """Something a person at ShopSherpa must look at: a dispute, a wrong payment amount, a repeated GST number."""
    __tablename__ = "ops_case"
    __table_args__ = (CheckConstraint("status in ('open','closed')", name="status"),)
    kind: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(200))
    details: Mapped[str] = mapped_column(String(1000), default="")
    order_id: Mapped[uuid.UUID | None] = fk("customer_order.id")
    merchant_id: Mapped[uuid.UUID | None] = fk("merchant.id")
    product_id: Mapped[uuid.UUID | None] = fk("product.id")
    status: Mapped[str] = mapped_column(String(10), default="open")
    closing_note: Mapped[str | None] = mapped_column(String(500))


class AiCall(IdMixin, CreatedMixin, Base):
    """Every call to a language model: which prompt version, cost, time, and whether the answer was valid."""
    __tablename__ = "ai_call"
    org_id: Mapped[uuid.UUID | None] = fk("organization.id")
    task: Mapped[str] = mapped_column(String(40))
    model: Mapped[str] = mapped_column(String(80))
    prompt_version: Mapped[str] = mapped_column(String(40))
    input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
    cost_paise: Mapped[float] = mapped_column(default=0)
    latency_ms: Mapped[int] = mapped_column(default=0)
    result: Mapped[str] = mapped_column(String(20))  # valid | repaired | invalid | error


class IdempotencyKey(IdMixin, CreatedMixin, Base):
    __tablename__ = "idempotency_key"
    __table_args__ = (UniqueConstraint("owner", "operation", "key"),)
    owner: Mapped[str] = mapped_column(String(80))      # "user:<id>" or "agent:<profile id>"
    operation: Mapped[str] = mapped_column(String(60))
    key: Mapped[str] = mapped_column(String(100))
    request_hash: Mapped[str] = mapped_column(String(64))
    response: Mapped[dict | None] = mapped_column(JSONB)
