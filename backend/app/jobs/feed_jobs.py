"""Background work for product feeds: large files (table job) and scheduled downloads."""
import logging
from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.permissions import Actor
from app.db.session import SessionLocal, set_scope
from app.integrations import feed_source
from app.models import Feed, Job, Merchant
from app.services import feed_service, notification_service
from app.utils.time import utcnow

log = logging.getLogger("shopsherpa.jobs")
MAX_ATTEMPTS = 3                 # the first try and two more
RETRY_MINUTES = (5, 15, 45)      # after a failed download


def run_next_job() -> bool:
    """Take one waiting job. Returns False when there is nothing to do."""
    with SessionLocal() as db:
        set_scope(db, system=True)
        job = db.scalar(select(Job).where(Job.status == "waiting", Job.run_after <= func.now())
                        .order_by(Job.created_at).limit(1).with_for_update(skip_locked=True))
        if job is None:
            return False
        job.status, job.attempts = "running", job.attempts + 1
        db.commit()
        try:
            run_id = _run_feed(db, job.payload)
            job.status, job.payload, job.error = "done", {**job.payload, "run_id": run_id}, None
        except Exception as exc:
            db.rollback()
            known = isinstance(exc, AppError)  # wrong data will not get better by trying again
            job.status = "failed" if known or job.attempts >= MAX_ATTEMPTS else "waiting"
            job.error = exc.message[:300] if known else "Internal error"
            job.run_after = utcnow() + timedelta(minutes=1)
            if not known:
                log.exception("job %s failed", job.id)
        db.commit()
        return True


def _run_feed(db: Session, payload: dict) -> str:
    merchant = db.get(Merchant, UUID(payload["merchant_id"]))
    feed = feed_service.load(db, UUID(payload["feed_id"]), merchant, lock=True)
    run = feed_service.run(db, feed, merchant, payload["mode"], Actor("system", None, merchant.org_id),
                           confirm_fewer_rows=payload.get("confirm", False))
    if payload["mode"] == "publish" and run.status in feed_service.PUBLISHED:
        feed.state = "active"
    return str(run.id)


def requeue_interrupted(db: Session) -> None:
    """At start-up: jobs that were running when the server stopped."""
    for job in db.scalars(select(Job).where(Job.status == "running", Job.updated_at < utcnow() - timedelta(minutes=15))):
        job.status = "waiting" if job.attempts < MAX_ATTEMPTS else "failed"


def start_due_feeds(db: Session) -> None:
    feeds = db.scalars(select(Feed).where(Feed.state == "active", Feed.source_url.is_not(None), Feed.next_run_at <= func.now())
                       .with_for_update(skip_locked=True).limit(5)).all()
    for feed in feeds:
        merchant = db.get(Merchant, feed.merchant_id)
        try:
            with db.begin_nested():
                name, content = feed_source.download(feed.source_url)
                feed_service.upload(db, merchant, feed.name, name, content, feed.kind)
                feed_service.run(db, feed, merchant, "publish", Actor("system", None, merchant.org_id), tested=True)
            feed.failures, feed.next_run_at = 0, utcnow() + timedelta(hours=feed.every_hours)
        except (feed_source.FeedSourceError, AppError) as exc:
            _failed(db, feed, merchant, str(exc) if isinstance(exc, feed_source.FeedSourceError) else exc.message)


def _failed(db: Session, feed: Feed, merchant: Merchant, reason: str) -> None:
    """Old offers stay as they are. Three quick retries, then a message, then the normal schedule."""
    if feed.failures < len(RETRY_MINUTES):
        feed.next_run_at = utcnow() + timedelta(minutes=RETRY_MINUTES[feed.failures])
        feed.failures += 1
        feed.last_message = f"Not read ({reason}). Next try at {feed.next_run_at:%H:%M} UTC"[:300]
        return
    feed.failures, feed.next_run_at = 0, utcnow() + timedelta(hours=feed.every_hours)
    feed.last_message = f"Not read after 3 more tries: {reason}"[:300]
    notification_service.notify(db, merchant.org_id, "feed", f"Feed '{feed.name}' could not be read", reason, "/merchant/feeds")
