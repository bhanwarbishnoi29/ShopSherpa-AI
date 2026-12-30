"""Database sessions, and the row-level security scope of each session.

Every transaction switches to the restricted role `shopsherpa_app` and tells PostgreSQL which
organization is asking. The policies in migration 0003 then hide other organizations' rows,
even if a query in the code forgets its WHERE clause. Without a scope, private rows are invisible.
"""
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from uuid import UUID

from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

engine = create_engine(get_settings().database_url, pool_pre_ping=True, pool_size=10, max_overflow=20)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, autoflush=True)

_SCOPE = text("SELECT set_config('app.org_id', :org, true), set_config('app.merchant_id', :merchant, true), "
              "set_config('app.system', :system, true)")
_NOBODY = {"org": "", "merchant": "", "system": "off"}


@event.listens_for(SessionLocal, "after_begin")
def _begin(session: Session, transaction, connection) -> None:
    connection.execute(text("SET LOCAL ROLE shopsherpa_app"))
    connection.execute(_SCOPE, session.info.get("scope", _NOBODY))


def _use(db: Session, scope: dict) -> None:
    db.flush()  # finish writes under the old scope first
    db.info["scope"] = scope
    db.execute(_SCOPE, scope)


def set_scope(db: Session, org_id: UUID | None = None, merchant_id: UUID | None = None, *, system: bool = False) -> None:
    _use(db, {"org": str(org_id or ""), "merchant": str(merchant_id or ""), "system": "on" if system else "off"})


@contextmanager
def system_scope(db: Session) -> Iterator[None]:
    """For the few steps that must touch another party's rows, for example telling the merchant about an order."""
    before = db.info.get("scope", _NOBODY)
    _use(db, {**before, "system": "on"})
    try:
        yield
    except Exception:
        db.info["scope"] = before  # the transaction may be broken; whoever catches this must roll back or go on
        with suppress(SQLAlchemyError):
            db.execute(_SCOPE, before)
        raise
    _use(db, before)


def refresh_statistics(db: Session) -> None:
    """After a large import PostgreSQL still believes that the tables are small and searches slowly. Tell it now."""
    db.flush()
    db.execute(text("RESET ROLE"))
    db.execute(text("ANALYZE offer, product, variant, product_attribute"))
    db.execute(text("SET LOCAL ROLE shopsherpa_app"))


def get_db() -> Iterator[Session]:
    """One session per request. Services flush, endpoints commit; anything uncommitted is rolled back here."""
    with SessionLocal() as db:
        yield db
