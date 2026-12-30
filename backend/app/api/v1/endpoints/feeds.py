from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, File, Form, Response, UploadFile
from sqlalchemy import select

from app.core.config import get_settings
from app.core.errors import conflict, invalid, not_found
from app.core.permissions import DB, ActiveMerchant, Actor, MyMerchant, Seller
from app.integrations import feed_source
from app.models import Feed, FeedRun, Job, Merchant
from app.repositories import catalogue
from app.schemas import feeds as s
from app.services import audit_service, export_service, feed_rows, feed_service
from app.utils.time import utcnow

router = APIRouter(tags=["Product feeds"])


@router.get("/feeds/fields", response_model=list[s.FieldInfo])
def fields(db: DB, merchant: MyMerchant):
    return feed_rows.all_fields(catalogue.categories(db))


@router.get("/feeds", response_model=list[s.FeedOut])
def feeds(db: DB, merchant: MyMerchant):
    rows = db.scalars(select(Feed).where(Feed.merchant_id == merchant.id).order_by(Feed.name))
    return [feed_service.to_out(db, f) for f in rows]


@router.post("/feeds/upload", response_model=s.FeedOut, status_code=201)
def upload(db: DB, merchant: ActiveMerchant, file: Annotated[UploadFile, File()],
           name: Annotated[str, Form(min_length=2, max_length=120)], kind: Annotated[Literal["full", "changes"], Form()] = "full"):
    """CSV or JSON, UTF-8, up to 10 MB. "full" is the whole list, "changes" only the rows that changed."""
    content = file.file.read(get_settings().max_upload_mb * 1024 * 1024 + 1)  # never read more than the limit
    feed = feed_service.upload(db, merchant, name, file.filename or "", content, kind)
    db.commit()
    return feed_service.to_out(db, feed)


@router.get("/feeds/example.csv")
def example_file(merchant: MyMerchant):
    """A practice file with good rows and typical mistakes."""
    return Response(export_service.example_feed(utcnow()), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="example-feed.csv"'})


# ---- Prices held for a check ----
@router.get("/feeds/held-prices", response_model=list[s.HeldPrice])
def held_prices(db: DB, merchant: MyMerchant):
    return [s.HeldPrice(offer_id=o.id, title=o.title or o.variant.product.name, merchant_sku=o.merchant_sku,
                        price_paise=o.price_paise, held_price_paise=o.held_price_paise)
            for o in feed_service.held_offers(db, merchant)]


@router.post("/feeds/held-prices/{offer_id}", status_code=204)
def decide_held_price(offer_id: UUID, data: s.HeldDecision, db: DB, merchant: ActiveMerchant, user: Seller):
    feed_service.decide_held(db, merchant, offer_id, data.decision == "accept", user)
    db.commit()


@router.put("/feeds/{feed_id}/mapping", response_model=s.FeedOut)
def save_mapping(feed_id: UUID, data: s.MappingIn, db: DB, merchant: ActiveMerchant):
    feed = feed_service.load(db, feed_id, merchant, lock=True)
    feed_service.save_mapping(db, feed, data.mapping)
    db.commit()
    return feed_service.to_out(db, feed)


def _run(db, feed_id: UUID, merchant: Merchant, mode: str, user, response: Response, confirm: bool = False):
    feed = feed_service.load(db, feed_id, merchant, lock=True)
    if feed_service.needs_worker(feed):  # a large file: 202 and a job to ask about
        job = feed_service.enqueue(db, feed, mode, confirm)
        db.commit()
        response.status_code = 202
        return s.JobOut.model_validate(job)
    run = feed_service.run(db, feed, merchant, mode, Actor.user(user), confirm_fewer_rows=confirm)
    if mode == "publish" and run.status in feed_service.PUBLISHED:
        feed.state = "active"
    db.commit()
    return feed_service.run_out(db, run)


@router.post("/feeds/{feed_id}/test", response_model=s.FeedRunDetail | s.JobOut)
def test_run(feed_id: UUID, db: DB, merchant: ActiveMerchant, user: Seller, response: Response):
    """Checks every row and changes nothing."""
    return _run(db, feed_id, merchant, "test", user, response)


@router.post("/feeds/{feed_id}/run", response_model=s.FeedRunDetail | s.JobOut)
def publish_run(feed_id: UUID, db: DB, merchant: ActiveMerchant, user: Seller, response: Response,
                data: s.RunRequest | None = None):
    """Activates the feed: good rows are published, bad rows are reported."""
    return _run(db, feed_id, merchant, "publish", user, response, bool(data and data.confirm_fewer_rows))


@router.get("/jobs/{job_id}", response_model=s.JobOut)
def job_status(job_id: UUID, db: DB, merchant: MyMerchant):
    job = db.get(Job, job_id)
    if job is None or job.payload.get("merchant_id") != str(merchant.id):
        raise not_found("Job")
    return job


# ---- Schedule ----
@router.put("/feeds/{feed_id}/schedule", response_model=s.FeedOut)
def schedule(feed_id: UUID, data: s.ScheduleIn, db: DB, merchant: ActiveMerchant, user: Seller):
    """Reads the file from the merchant's https address every few hours. The mapping must be tested first."""
    feed = feed_service.load(db, feed_id, merchant, lock=True)
    if feed.state == "draft":
        raise conflict("TEST_REQUIRED", "Test and activate the feed once with a file before you schedule it")
    try:
        feed_source.check_address(data.source_url)
    except feed_source.FeedSourceError as exc:
        raise invalid("INVALID_ADDRESS", str(exc), "source_url") from exc
    feed.source_url, feed.every_hours, feed.next_run_at, feed.failures = data.source_url, data.every_hours, utcnow(), 0
    audit_service.record(db, Actor.user(user), "feed.scheduled", "feed", feed.id, {"every_hours": data.every_hours})
    db.commit()
    return feed_service.to_out(db, feed)


@router.post("/feeds/{feed_id}/{action}", response_model=s.FeedOut)
def pause_or_resume(feed_id: UUID, action: Literal["pause", "resume"], db: DB, merchant: ActiveMerchant, user: Seller):
    feed = feed_service.load(db, feed_id, merchant, lock=True)
    if feed.state == "draft":
        raise conflict("NOT_ACTIVE", "This feed is not active yet")
    feed.state = "paused" if action == "pause" else "active"
    if action == "resume" and feed.source_url:
        feed.next_run_at, feed.failures = utcnow(), 0
    audit_service.record(db, Actor.user(user), f"feed.{action}d", "feed", feed.id)
    db.commit()
    return feed_service.to_out(db, feed)


# ---- Run history ----
@router.get("/feeds/{feed_id}/runs", response_model=list[s.FeedRunOut])
def runs(feed_id: UUID, db: DB, merchant: MyMerchant):
    feed = feed_service.load(db, feed_id, merchant)
    return db.scalars(select(FeedRun).where(FeedRun.feed_id == feed.id).order_by(FeedRun.created_at.desc()).limit(50)).all()


def _my_run(db, feed_id: UUID, run_id: UUID, merchant: Merchant) -> FeedRun:
    feed_service.load(db, feed_id, merchant)
    run = db.scalar(select(FeedRun).where(FeedRun.id == run_id, FeedRun.feed_id == feed_id))
    if run is None:
        raise not_found("Feed run")
    return run


@router.get("/feeds/{feed_id}/runs/{run_id}", response_model=s.FeedRunDetail)
def run_detail(feed_id: UUID, run_id: UUID, db: DB, merchant: MyMerchant):
    return feed_service.run_out(db, _my_run(db, feed_id, run_id, merchant))


@router.get("/feeds/{feed_id}/runs/{run_id}/errors.csv")
def error_report(feed_id: UUID, run_id: UUID, db: DB, merchant: MyMerchant):
    """The merchant's own rows with one extra column for the reason."""
    run, columns = _my_run(db, feed_id, run_id, merchant), feed_service.load(db, feed_id, merchant).columns
    return Response(export_service.errors_csv(feed_service.errors_of(db, run.id), columns), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="feed-errors.csv"'})
