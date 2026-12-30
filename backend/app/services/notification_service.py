"""Messages inside ShopSherpa. A real e-mail or SMS service would be called from notify()."""
import uuid
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.session import system_scope
from app.models import Notification
from app.utils.time import utcnow


def notify(db: Session, org_id: UUID, kind: str, title: str, body: str = "", link: str | None = None,
           dedupe_key: str | None = None) -> None:
    """With a dedupe_key, the same message is stored only once, however often a job runs."""
    with system_scope(db):  # the receiver is usually another organization
        db.execute(insert(Notification).values(id=uuid.uuid4(), org_id=org_id, kind=kind, title=title[:200],
                                               body=body[:600], link=link, dedupe_key=dedupe_key)
                   .on_conflict_do_nothing())


def latest(db: Session, org_id: UUID, limit: int = 50) -> tuple[list[Notification], int]:
    rows = list(db.scalars(select(Notification).where(Notification.org_id == org_id)
                           .order_by(Notification.created_at.desc()).limit(limit)))
    unread = db.scalar(select(func.count()).select_from(Notification)
                       .where(Notification.org_id == org_id, Notification.read_at.is_(None)))
    return rows, unread


def mark_read(db: Session, org_id: UUID) -> None:
    db.execute(update(Notification).where(Notification.org_id == org_id, Notification.read_at.is_(None))
               .values(read_at=utcnow()))
