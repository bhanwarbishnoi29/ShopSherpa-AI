import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, Index, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedMixin, IdMixin, fk


class Feed(IdMixin, CreatedMixin, Base):
    """A merchant's named product file. New versions of the file are uploaded to the same feed."""
    __tablename__ = "feed"
    __table_args__ = (UniqueConstraint("merchant_id", "name"),
                      CheckConstraint("state in ('draft','active','paused')", name="state"),
                      CheckConstraint("kind in ('full','changes')", name="kind"))
    merchant_id: Mapped[uuid.UUID] = fk("merchant.id")
    name: Mapped[str] = mapped_column(String(120))
    file_format: Mapped[str] = mapped_column(String(10))
    file_key: Mapped[str] = mapped_column(String(300))
    file_name: Mapped[str] = mapped_column(String(200))
    file_sha256: Mapped[str] = mapped_column(String(64))
    # When the stock in the file was counted. Older data never overwrites newer stock.
    data_as_of: Mapped[datetime]
    state: Mapped[str] = mapped_column(String(10), default="draft", server_default="draft")
    kind: Mapped[str] = mapped_column(String(10), default="full", server_default="full")  # full list or changes only
    # A scheduled feed reads its file from this address.
    source_url: Mapped[str | None] = mapped_column(String(500))
    every_hours: Mapped[int | None]
    next_run_at: Mapped[datetime | None] = mapped_column(index=True)
    failures: Mapped[int] = mapped_column(default=0, server_default="0")
    last_message: Mapped[str] = mapped_column(String(300), default="", server_default="")
    columns: Mapped[list] = mapped_column(JSONB, default=list)
    examples: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")  # the first data row


class FeedMapping(IdMixin, CreatedMixin, Base):
    __tablename__ = "feed_mapping"
    feed_id: Mapped[uuid.UUID] = fk("feed.id", ondelete="CASCADE", unique=True)
    version: Mapped[int] = mapped_column(default=1, server_default="1")
    mapping: Mapped[dict] = mapped_column(JSONB)  # {"our_field": "their column"}


class FeedRun(IdMixin, CreatedMixin, Base):
    __tablename__ = "feed_run"
    __table_args__ = (
        CheckConstraint("mode in ('test','publish')", name="mode"),
        CheckConstraint("status in ('queued','passed','published','partial','blocked','failed')", name="status"),
        # The same file cannot be published twice for one feed.
        Index("uq_feed_run_published_file", "feed_id", "file_sha256", unique=True,
              postgresql_where="status in ('published','partial')"),
    )
    feed_id: Mapped[uuid.UUID] = fk("feed.id", ondelete="CASCADE")
    mode: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(10))
    file_name: Mapped[str] = mapped_column(String(200))
    file_sha256: Mapped[str] = mapped_column(String(64))
    total_rows: Mapped[int] = mapped_column(default=0)
    accepted_rows: Mapped[int] = mapped_column(default=0)
    rejected_rows: Mapped[int] = mapped_column(default=0)
    changed_offers: Mapped[int] = mapped_column(default=0, server_default="0")
    held_rows: Mapped[int] = mapped_column(default=0, server_default="0")      # price jumped by more than 50%
    waiting_rows: Mapped[int] = mapped_column(default=0, server_default="0")   # an operator must decide about a join
    missing_offers: Mapped[int] = mapped_column(default=0, server_default="0")  # in the shop, but not in the file
    stale_stock_rows: Mapped[int] = mapped_column(default=0)
    message: Mapped[str] = mapped_column(String(500), default="")


class FeedRowError(IdMixin, Base):
    __tablename__ = "feed_row_error"
    run_id: Mapped[uuid.UUID] = fk("feed_run.id", ondelete="CASCADE")
    row_number: Mapped[int]
    field: Mapped[str] = mapped_column(String(80))
    reason: Mapped[str] = mapped_column(String(300))
    raw: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")  # the original row, for the error file


class Job(IdMixin, CreatedMixin, Base):
    """Background work. A job is tried again twice, then it stays visible as failed."""
    __tablename__ = "job"
    __table_args__ = (CheckConstraint("status in ('waiting','running','done','failed')", name="status"),)
    kind: Mapped[str] = mapped_column(String(30))
    payload: Mapped[dict] = mapped_column(JSONB, default=dict)
    status: Mapped[str] = mapped_column(String(10), default="waiting", index=True)
    attempts: Mapped[int] = mapped_column(default=0)
    run_after: Mapped[datetime]
    error: Mapped[str | None] = mapped_column(String(300))

    @property
    def result(self) -> dict | None:
        return {"feed_id": self.payload["feed_id"], "run_id": self.payload["run_id"]} if "run_id" in self.payload else None
