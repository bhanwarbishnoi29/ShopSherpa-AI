"""Product feeds: upload -> map columns -> test run -> activate. A bad file never damages good offers."""
import hashlib
import json
from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import conflict, invalid, not_found
from app.core.permissions import Actor
from app.integrations.storage import get_storage
from app.db.session import refresh_statistics
from app.models import AppUser, Feed, FeedMapping, FeedRowError, FeedRun, Job, Merchant, Offer, PriceHistory
from app.repositories import catalogue
from app.schemas.feeds import FeedOut, FeedRunDetail, FeedRunOut, RowErrorOut, StockItem, StockPatchResult
from app.services import audit_service, feed_reader, feed_rows, notification_service
from app.services.feed_publisher import Publisher
from app.utils.time import utcnow

MAX_REJECTED_SHARE = 0.5   # our own extra rule: more bad rows than this and nothing is published
LARGE_IMPORT = 1000
MIN_ROWS_SHARE = 0.6       # 40% fewer rows than last time: stop and ask
REPORT_SHARE = 0.02        # more than 2% bad rows: the merchant gets a message
MAX_SAVED_ERRORS = 2000
PUBLISHED = ("published", "partial")


def upload(db: Session, merchant: Merchant, name: str, file_name: str, content: bytes, kind: str = "full") -> Feed:
    """Create the feed, or replace the file of the feed with the same name. The mapping is kept."""
    file_format = feed_reader.detect_format(file_name, content)
    columns, rows = feed_reader.read_rows(content, file_format)
    feed = db.scalar(select(Feed).where(Feed.merchant_id == merchant.id, Feed.name == name).with_for_update())
    if feed is None:
        feed = Feed(merchant_id=merchant.id, name=name, failures=0, state="draft")
        db.add(feed)
    feed.file_format, feed.file_name, feed.file_sha256 = file_format, file_name[-200:], hashlib.sha256(content).hexdigest()
    feed.file_key = get_storage().save(f"feeds/{merchant.id}", file_format, content)
    feed.columns, feed.data_as_of, feed.kind = columns, utcnow(), kind
    feed.examples = {k: v[:60] for k, v in rows[0].items()}
    db.flush()
    return feed


def load(db: Session, feed_id: UUID, merchant: Merchant, *, lock: bool = False) -> Feed:
    query = select(Feed).where(Feed.id == feed_id, Feed.merchant_id == merchant.id)
    feed = db.scalar(query.with_for_update() if lock else query)
    if feed is None:
        raise not_found("Feed")
    return feed


def saved_mapping(db: Session, feed: Feed) -> FeedMapping | None:
    return db.scalar(select(FeedMapping).where(FeedMapping.feed_id == feed.id))


def save_mapping(db: Session, feed: Feed, mapping: dict[str, str]) -> None:
    allowed = {f.name for f in feed_rows.all_fields(catalogue.categories(db))}
    mapping = {k: v for k, v in mapping.items() if v}
    problems = [f"unknown field '{k}'" for k in mapping if k not in allowed]
    problems += [f"the file has no column '{v}'" for v in mapping.values() if v not in feed.columns]
    problems += [f"'{name}' is not mapped" for name in feed_rows.REQUIRED if name not in mapping]
    if problems:
        raise invalid("MAPPING_MISSING", "; ".join(problems), "mapping")
    saved = saved_mapping(db, feed)
    if saved is None:
        saved = FeedMapping(feed_id=feed.id, version=0)
        db.add(saved)
    saved.version += 1
    # The database clock is used on both sides of the "tested after mapping" check.
    saved.mapping, saved.created_at = mapping, func.clock_timestamp()
    db.flush()


def _published_run(db: Session, feed: Feed, sha: str | None = None) -> FeedRun | None:
    query = select(FeedRun).where(FeedRun.feed_id == feed.id, FeedRun.status.in_(PUBLISHED))
    if sha:
        query = query.where(FeedRun.file_sha256 == sha)
    return db.scalar(query.order_by(FeedRun.created_at.desc()).limit(1))


def run(db: Session, feed: Feed, merchant: Merchant, mode: str, actor: Actor, *, confirm_fewer_rows: bool = False,
        tested: bool = False) -> FeedRun:
    """The caller locks the feed, so two runs of one feed cannot overlap."""
    saved = saved_mapping(db, feed)
    if saved is None:
        raise invalid("MAPPING_MISSING", "Map the columns first")
    missing = [c for c in saved.mapping.values() if c not in feed.columns]
    if missing:
        raise invalid("MAPPING_MISSING", f"The new file has no column: {', '.join(missing)}. Map the columns again")
    if mode == "publish":
        earlier = _published_run(db, feed, feed.file_sha256)
        if earlier:  # the same fingerprint: nothing is written twice
            return earlier
        if not tested:
            _check_was_tested(db, feed, saved)

    _, raw_rows = feed_reader.read_rows(get_storage().read(feed.file_key), feed.file_format)
    result = FeedRun(feed_id=feed.id, mode=mode, status="passed", file_name=feed.file_name, file_sha256=feed.file_sha256,
                     total_rows=len(raw_rows), changed_offers=0, held_rows=0, waiting_rows=0, missing_offers=0,
                     stale_stock_rows=0)
    db.add(result)
    db.flush()
    last = _published_run(db, feed)
    dropped = (feed.kind == "full" and last is not None and not confirm_fewer_rows
               and len(raw_rows) <= MIN_ROWS_SHARE * last.total_rows)

    rows = _parse(db, raw_rows, saved.mapping)
    bad = sum(1 for r in rows if r.errors)
    too_many_errors = bad == len(rows) or bad / len(rows) > MAX_REJECTED_SHARE
    if mode == "publish" and not dropped and not too_many_errors:
        publisher = Publisher(db, merchant, result)
        publisher.save([r for r in rows if not r.errors])
        if feed.kind == "full":
            publisher.close_missing({r.sku for r in rows})
        bad = sum(1 for r in rows if r.errors)
        result.status = "partial" if bad else "published"
    if dropped or too_many_errors:
        result.status = "blocked"
    result.accepted_rows, result.rejected_rows = len(rows) - bad, bad
    result.message = _message(result, last.total_rows if dropped else None)
    feed.last_message = result.message
    db.flush()
    _save_errors(db, result, rows)
    if mode == "publish":
        audit_service.record(db, actor, f"feed.{result.status}", "feed", feed.id, org_id=merchant.org_id, details={
            "accepted": result.accepted_rows, "changed": result.changed_offers, "rejected": bad})
        if result.status == "blocked" or bad / len(rows) > REPORT_SHARE:
            notification_service.notify(db, merchant.org_id, "feed", f"Feed '{feed.name}': {result.message}",
                                        link=f"/merchant/feeds/{feed.id}")
        if result.accepted_rows >= LARGE_IMPORT:
            refresh_statistics(db)
    return result


def _parse(db: Session, raw_rows: list[dict], mapping: dict[str, str]) -> list[feed_rows.ParsedRow]:
    index, now = feed_rows.category_index(catalogue.categories(db)), utcnow()
    brands = {b.lower(): b for b in catalogue.brands(db)}
    rows, first = [], {}
    for number, raw in enumerate(raw_rows, 2):  # row 1 = headers
        row = feed_rows.parse_row(number, raw, mapping, index, brands, now)
        if row.sku and row.sku in first:
            row.errors.append(("sku", f"the same SKU is already in row {first[row.sku]}"))
        elif row.sku:
            first[row.sku] = number
        rows.append(row)
    return rows


def _save_errors(db: Session, run_row: FeedRun, rows: list[feed_rows.ParsedRow]) -> None:
    errors = [FeedRowError(run_id=run_row.id, row_number=r.number, field=f, reason=reason[:300], raw={**r.raw, "": r.sku})
              for r in rows for f, reason in r.errors]
    db.add_all(errors[:MAX_SAVED_ERRORS])
    db.flush()


def _check_was_tested(db: Session, feed: Feed, mapping: FeedMapping) -> None:
    test = db.scalar(select(FeedRun).where(FeedRun.feed_id == feed.id, FeedRun.file_sha256 == feed.file_sha256,
                                           FeedRun.mode == "test").order_by(FeedRun.created_at.desc()).limit(1))
    if test is None or test.created_at < mapping.created_at:
        raise conflict("TEST_REQUIRED", "Run a test with this file and mapping first")


def _rows(n: int) -> str:
    return f"{n:,} row" if n == 1 else f"{n:,} rows"


def _message(r: FeedRun, last_total: int | None) -> str:
    if last_total is not None:
        return (f"Fewer rows than expected: {r.total_rows:,} rows instead of {last_total:,}. Nothing was changed")
    if r.status == "blocked":
        return "Too many rows have errors, so nothing was changed. Your existing offers are safe"
    if r.status == "passed":
        return f"Test only, nothing was changed. {_rows(r.accepted_rows)} accepted, {r.rejected_rows:,} rejected"
    parts = [f"{_rows(r.accepted_rows)} accepted", f"{r.changed_offers:,} offers changed"]
    for count, text in ((r.rejected_rows, "rejected"), (r.held_rows, "held because the price changed by more than 50%"),
                        (r.waiting_rows, "waiting for a product decision"), (r.stale_stock_rows, "ignored as older data"),
                        (r.missing_offers, "offers missing from the file")):
        if count:
            parts.append(f"{count:,} {text}")
    return ", ".join(parts)


def needs_worker(feed: Feed) -> bool:
    """Large files would block the browser, so they run in the background job."""
    content = get_storage().read(feed.file_key)
    return len(content) > 200_000 and len(feed_reader.read_rows(content, feed.file_format)[1]) \
        > get_settings().feed_rows_in_request


def enqueue(db: Session, feed: Feed, mode: str, confirm_fewer_rows: bool) -> Job:
    job = Job(kind="feed_run", run_after=utcnow(), payload={
        "feed_id": str(feed.id), "merchant_id": str(feed.merchant_id), "mode": mode, "confirm": confirm_fewer_rows})
    db.add(job)
    db.flush()
    return job


# ---- Prices that wait for the merchant ----
def held_offers(db: Session, merchant: Merchant) -> list[Offer]:
    return list(db.scalars(select(Offer).where(Offer.merchant_id == merchant.id, Offer.held_price_paise.is_not(None))
                           .order_by(Offer.merchant_sku)))


def decide_held(db: Session, merchant: Merchant, offer_id: UUID, accept: bool, user: AppUser) -> None:
    offer = db.scalar(select(Offer).where(Offer.id == offer_id, Offer.merchant_id == merchant.id,
                                          Offer.held_price_paise.is_not(None)).with_for_update(of=Offer, key_share=True))
    if offer is None:
        raise not_found("Held price")
    if accept:
        if offer.mrp_paise and offer.held_price_paise > offer.mrp_paise:
            raise invalid("PRICE_ABOVE_MRP", "The new price is above the MRP. Correct the MRP first")
        old, offer.price_paise = offer.price_paise, offer.held_price_paise
        offer.stock_updated_at = utcnow()
        db.add(PriceHistory(offer_id=offer.id, price_paise=offer.price_paise))
        audit_service.record(db, Actor.user(user), "offer.price_confirmed", "offer", offer.id,
                             before={"price_paise": old}, after={"price_paise": offer.price_paise})
    offer.held_price_paise = None
    db.flush()


# ---- The merchant's own system ----
def push(db: Session, merchant: Merchant, rows: list[dict], kind: str) -> FeedRun:
    """The same checks as a file, with our own field names as columns."""
    content = json.dumps(rows, ensure_ascii=False, sort_keys=True, default=str).encode()
    feed = upload(db, merchant, "API feed" if kind == "full" else "API changes", "api-push.json", content, kind)
    known = {f.name for f in feed_rows.all_fields(catalogue.categories(db))}
    save_mapping(db, feed, {c: c for c in feed.columns if c in known})
    return run(db, feed, merchant, "publish", Actor("system", None, merchant.org_id), tested=True)


def patch_stock(db: Session, merchant: Merchant, items: list[StockItem]) -> StockPatchResult:
    offers = {o.merchant_sku: o for o in db.scalars(select(Offer).where(
        Offer.merchant_id == merchant.id, Offer.merchant_sku.in_([i.sku for i in items])).order_by(Offer.id)
        .with_for_update(of=Offer, key_share=True))}
    out = StockPatchResult(updated=0, ignored_older=0, unknown_sku=[])
    for item in items:
        offer = offers.get(item.sku)
        if item.updated_at.tzinfo is None or item.updated_at > utcnow() + timedelta(minutes=5):
            raise invalid("INVALID_TIME", f"{item.sku}: updated_at needs a time zone and must not be in the future")
        if offer is None:
            out.unknown_sku.append(item.sku)
        elif item.updated_at <= offer.stock_updated_at:
            out.ignored_older += 1
        else:
            offer.stock_qty, offer.stock_updated_at = max(item.stock, offer.reserved_qty), item.updated_at
            out.updated += 1
    db.flush()
    return out


# ---- Answers ----
def to_out(db: Session, feed: Feed) -> FeedOut:
    saved = saved_mapping(db, feed)
    return FeedOut(
        id=feed.id, name=feed.name, state=feed.state, kind=feed.kind, file_name=feed.file_name,
        file_format=feed.file_format, columns=feed.columns, data_as_of=feed.data_as_of, created_at=feed.created_at,
        examples=feed.examples, mapping_saved=saved is not None,
        mapping_version=saved.version if saved else 0,
        already_published=_published_run(db, feed, feed.file_sha256) is not None, source_url=feed.source_url,
        every_hours=feed.every_hours, next_run_at=feed.next_run_at, last_message=feed.last_message,
        mapping=saved.mapping if saved else feed_rows.guess_mapping(feed.columns, catalogue.categories(db)))


def errors_of(db: Session, run_id: UUID) -> list[FeedRowError]:
    return list(db.scalars(select(FeedRowError).where(FeedRowError.run_id == run_id)
                           .order_by(FeedRowError.row_number, FeedRowError.field)))


def run_out(db: Session, r: FeedRun) -> FeedRunDetail:
    return FeedRunDetail(**FeedRunOut.model_validate(r).model_dump(), errors=[
        RowErrorOut(row_number=e.row_number, field=e.field, reason=e.reason, sku=e.raw.get("", ""))
        for e in errors_of(db, r.id)])
