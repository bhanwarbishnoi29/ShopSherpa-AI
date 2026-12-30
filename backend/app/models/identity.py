import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedMixin, IdMixin, fk

ROLES = ("consumer", "merchant", "catalogue_manager", "supplier", "requester", "approver", "operator")
MERCHANT_STATUSES = ("registered", "details_complete", "under_review", "active", "paused", "closed")


class Organization(IdMixin, CreatedMixin, Base):
    """The owner of private data. A consumer gets a personal organization."""
    __tablename__ = "organization"
    __table_args__ = (CheckConstraint("kind in ('personal','merchant','business','platform')", name="kind"),)
    name: Mapped[str] = mapped_column(String(160))
    kind: Mapped[str] = mapped_column(String(20))
    gstin: Mapped[str | None] = mapped_column(String(15))
    is_demo: Mapped[bool] = mapped_column(default=False)


class AppUser(IdMixin, CreatedMixin, Base):
    __tablename__ = "app_user"
    __table_args__ = (
        CheckConstraint(f"role in {ROLES}", name="role"),
        CheckConstraint("spending_limit_paise >= 0", name="limit_not_negative"),
    )
    org_id: Mapped[uuid.UUID] = fk("organization.id")
    email: Mapped[str] = mapped_column(String(254), unique=True)
    full_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20))  # 'merchant' is the merchant owner
    pincode: Mapped[str | None] = mapped_column(String(6))
    # Business requesters may order up to this amount without a second person.
    spending_limit_paise: Mapped[int] = mapped_column(default=0)
    is_active: Mapped[bool] = mapped_column(default=True)
    organization: Mapped[Organization] = relationship(lazy="joined")


class UserSession(IdMixin, CreatedMixin, Base):
    """A signed-in browser. The cookie holds a random token; only its hash is stored."""
    __tablename__ = "user_session"
    user_id: Mapped[uuid.UUID] = fk("app_user.id", ondelete="CASCADE")
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]


class LoginFailure(IdMixin, CreatedMixin, Base):
    """Failed sign-ins per e-mail (as a hash). Five in 15 minutes lock sign-in for that e-mail."""
    __tablename__ = "login_failure"
    email_hash: Mapped[str] = mapped_column(String(64), index=True)


class OneTimeCode(IdMixin, CreatedMixin, Base):
    """Confirms connecting an agent or raising its limit. Delivery by SMS is simulated."""
    __tablename__ = "one_time_code"
    user_id: Mapped[uuid.UUID] = fk("app_user.id", ondelete="CASCADE")
    purpose: Mapped[str] = mapped_column(String(40))
    code_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]
    attempts: Mapped[int] = mapped_column(default=0)


class Address(IdMixin, CreatedMixin, Base):
    __tablename__ = "address"
    __table_args__ = (UniqueConstraint("user_id", "label"),)
    org_id: Mapped[uuid.UUID] = fk("organization.id")
    user_id: Mapped[uuid.UUID] = fk("app_user.id", ondelete="CASCADE")
    label: Mapped[str] = mapped_column(String(40))  # "Home". Agents may see only this word
    text_encrypted: Mapped[str] = mapped_column(String(1500))
    pincode: Mapped[str] = mapped_column(String(6))


class Notification(IdMixin, CreatedMixin, Base):
    """Messages inside ShopSherpa. They stand in for e-mail and SMS."""
    __tablename__ = "notification"
    org_id: Mapped[uuid.UUID] = fk("organization.id")
    kind: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(String(600), default="")
    link: Mapped[str | None] = mapped_column(String(200))
    read_at: Mapped[datetime | None]
    # The same reminder is never sent twice.
    dedupe_key: Mapped[str | None] = mapped_column(String(120), unique=True)


class StoredFile(IdMixin, CreatedMixin, Base):
    """A private upload: product image, merchant document, or photo for a return."""
    __tablename__ = "stored_file"
    __table_args__ = (CheckConstraint("kind in ('product_image','merchant_document','return_photo')", name="kind"),)
    org_id: Mapped[uuid.UUID] = fk("organization.id")
    kind: Mapped[str] = mapped_column(String(30))
    storage_key: Mapped[str] = mapped_column(String(300))
    content_type: Mapped[str] = mapped_column(String(60))
    file_name: Mapped[str] = mapped_column(String(200))
    size: Mapped[int]


class Merchant(IdMixin, CreatedMixin, Base):
    """A seller. The same record is used for shop merchants and B2B suppliers."""
    __tablename__ = "merchant"
    __table_args__ = (CheckConstraint(f"status in {MERCHANT_STATUSES}", name="status"),)
    org_id: Mapped[uuid.UUID] = fk("organization.id", unique=True)
    display_name: Mapped[str] = mapped_column(String(160))  # trade name
    legal_name: Mapped[str] = mapped_column(String(160), default="", server_default="")
    description: Mapped[str] = mapped_column(String(1000), default="")
    support_email: Mapped[str | None] = mapped_column(String(254))
    support_phone_encrypted: Mapped[str | None] = mapped_column(String(300))
    address_encrypted: Mapped[str | None] = mapped_column(String(1500))
    gstin_encrypted: Mapped[str | None] = mapped_column(String(300))
    gstin_index: Mapped[str | None] = mapped_column(String(64), index=True)
    city: Mapped[str | None] = mapped_column(String(80))
    pincode: Mapped[str | None] = mapped_column(String(6))
    status: Mapped[str] = mapped_column(String(20), default="registered")
    review_flags: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    review_note: Mapped[str | None] = mapped_column(String(500))
    supplies_b2b: Mapped[bool] = mapped_column(default=False)
    packing_days: Mapped[int] = mapped_column(default=0, server_default="0")
    # Orders from before the merchant joined (sample data for the demo sellers).
    history_orders: Mapped[int] = mapped_column(default=0, server_default="0")
    history_cancelled: Mapped[int] = mapped_column(default=0, server_default="0")
    history_late: Mapped[int] = mapped_column(default=0, server_default="0")
    # Signs POST/PATCH calls from the merchant's own system. Encrypted, because the server must check signatures.
    api_secret_encrypted: Mapped[str | None] = mapped_column(String(300))
    organization: Mapped[Organization] = relationship(lazy="joined")


class MerchantDocument(IdMixin, CreatedMixin, Base):
    __tablename__ = "merchant_document"
    merchant_id: Mapped[uuid.UUID] = fk("merchant.id", ondelete="CASCADE")
    file_id: Mapped[uuid.UUID] = fk("stored_file.id")
    title: Mapped[str] = mapped_column(String(80))


class MerchantBankAccount(IdMixin, CreatedMixin, Base):
    """Only a token from the (simulated) payment partner and the last digits. A new account waits 24 hours."""
    __tablename__ = "merchant_bank_account"
    merchant_id: Mapped[uuid.UUID] = fk("merchant.id", ondelete="CASCADE")
    partner_token: Mapped[str] = mapped_column(String(80))
    last_digits: Mapped[str] = mapped_column(String(4))
    usable_from: Mapped[datetime]


class MerchantScore(IdMixin, CreatedMixin, Base):
    """One row per day. Search and comparison read the newest one."""
    __tablename__ = "merchant_score"
    __table_args__ = (UniqueConstraint("merchant_id", "day"),
                      CheckConstraint("score between 0 and 100 and on_time_pct between 0 and 100", name="range"))
    merchant_id: Mapped[uuid.UUID] = fk("merchant.id", ondelete="CASCADE")
    day: Mapped[date]
    orders: Mapped[int]
    cancelled: Mapped[int]
    late: Mapped[int]
    score: Mapped[float] = mapped_column(Numeric(5, 1, asdecimal=False))
    on_time_pct: Mapped[float] = mapped_column(Numeric(5, 1, asdecimal=False))
