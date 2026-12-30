from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.catalogue import DocumentOut
from app.schemas.common import In, Out


class MerchantReview(BaseModel):
    id: UUID
    display_name: str
    legal_name: str
    gstin: str | None
    address: str | None
    status: str
    review_flags: list[str]
    review_note: str | None
    supplies_b2b: bool
    city: str | None
    documents: list[DocumentOut]
    created_at: datetime


class StatusUpdate(In):
    """A note is needed when somebody is stopped, sent back or closed."""
    status: Literal["active", "send_back", "closed"]
    note: str = Field("", max_length=500)


class AgentReview(Out):
    id: UUID
    name: str
    developer: str
    contact_email: str
    description: str
    privacy_url: str
    redirect_uri: str
    status: str
    status_note: str | None
    created_at: datetime


class AgentStatusUpdate(In):
    status: Literal["approved", "paused", "stopped"]
    note: str = Field("", max_length=500)


class AgentActivity(BaseModel):
    """One line of the operator's table: what an agent did in the period."""
    app_id: UUID
    agent_name: str
    status: str
    buyers: int
    calls: int
    refused_pct: float
    quotes: int
    orders: int
    quotes_to_orders_pct: float | None
    top_reasons: dict[str, int]
    flags: list[str]
    last_call_at: datetime


class CaseOut(Out):
    id: UUID
    kind: str
    title: str
    details: str
    order_id: UUID | None
    merchant_id: UUID | None
    product_id: UUID | None
    status: str
    closing_note: str | None
    created_at: datetime


class OperationsSummary(BaseModel):
    merchants_waiting: int
    agents_waiting: int
    joins_waiting: int
    corrections_waiting: int
    open_cases: int
    agent_calls_24h: int
    agent_refusals_24h: int
    orders_24h: int
    failed_feeds_24h: int
    ai_cost_today_paise: float


class AuditOut(BaseModel):
    id: UUID
    created_at: datetime
    actor_type: str
    actor_name: str
    organization: str | None
    action: str
    entity_type: str
    entity_id: UUID | None
    details: dict
    before: dict | None
    after: dict | None
