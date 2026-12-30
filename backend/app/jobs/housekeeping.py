"""The background loop: expiry, payments, refunds, promises, clean-up. Large files and schedules are in feed_jobs.py.

Requests also check expiry themselves, so correctness never depends on this loop. Running it on
several servers is safe, because locked rows are skipped. It normally runs inside the web server. For large
imports, set RUN_JOBS_IN_WEB=false and start it separately: python -m app.jobs.housekeeping
"""
import asyncio
import logging
import time
from collections.abc import Callable
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.logging import configure_logging
from app.db.session import SessionLocal, set_scope
from app.jobs import feed_jobs
from app.models import (AgentApp, AgentCall, AgentProfile, AppUser, FeedRowError, FeedRun, LoginFailure, OneTimeCode,
                        SearchSession, UserSession)
from app.services import (idempotency_service, notification_service, order_service, payment_service, quote_service,
                          refund_service, rfq_service)
from app.utils.time import utcnow

log = logging.getLogger("shopsherpa.jobs")
INTERVAL_SECONDS = 5
SLOW_EVERY_SECONDS = 600


def remind_before_expiry(db: Session) -> None:
    """Seven days before an agent's permission ends."""
    rows = db.execute(select(AgentProfile, AgentApp.name, AppUser.org_id).join(AgentApp, AgentApp.id == AgentProfile.agent_app_id)
                      .join(AppUser, AppUser.id == AgentProfile.user_id)
                      .where(AgentProfile.status == "active", AgentProfile.expires_at > utcnow(),
                             AgentProfile.expires_at < utcnow() + timedelta(days=7))).all()
    for profile, name, org_id in rows:
        notification_service.notify(db, org_id, "agent", f"The permission of {name} ends on {profile.expires_at:%d %b}",
                                    "Connect it again if you still want to use it.", "/agents", f"expiry:{profile.id}")


def delete_old_data(db: Session) -> None:
    """Retention rules: search texts 90 days, agent activity 24 months, codes and failed logins one day."""
    now = utcnow()
    old_runs = select(FeedRun.id).where(FeedRun.created_at < now - timedelta(days=90))
    for query in (
            delete(SearchSession).where(SearchSession.created_at < now - timedelta(days=90)),
            delete(AgentCall).where(AgentCall.created_at < now - timedelta(days=730)),
            delete(FeedRowError).where(FeedRowError.run_id.in_(old_runs)),
            delete(LoginFailure).where(LoginFailure.created_at < now - timedelta(days=1)),
            delete(OneTimeCode).where(OneTimeCode.created_at < now - timedelta(days=1)),
            delete(UserSession).where(UserSession.expires_at < now - timedelta(days=7))):
        db.execute(query)
    idempotency_service.purge_old(db)


FAST: tuple[Callable[[Session], object], ...] = (
    quote_service.expire_due_quotes, rfq_service.close_overdue, refund_service.work_on_open,
    payment_service.check_quiet_payments, order_service.cancel_unaccepted, feed_jobs.start_due_feeds)
SLOW: tuple[Callable[[Session], object], ...] = (order_service.watch_promises, remind_before_expiry, delete_old_data)


def run_tasks(tasks=FAST) -> None:
    """Each task has its own transaction, so one failing task does not stop the others."""
    for task in tasks:
        try:
            with SessionLocal() as db:
                set_scope(db, system=True)
                task(db)
                db.commit()
        except Exception:
            log.exception("%s failed; it will try again", task.__name__)


async def run_forever() -> None:
    await asyncio.to_thread(run_tasks, (feed_jobs.requeue_interrupted,))
    last_slow = 0.0
    while True:
        await asyncio.to_thread(run_tasks)
        while await asyncio.to_thread(feed_jobs.run_next_job):
            pass
        if time.monotonic() - last_slow > SLOW_EVERY_SECONDS:
            last_slow = time.monotonic()
            await asyncio.to_thread(run_tasks, SLOW)
        await asyncio.sleep(INTERVAL_SECONDS)


if __name__ == "__main__":
    configure_logging()
    asyncio.run(run_forever())
