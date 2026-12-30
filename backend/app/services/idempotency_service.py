"""Run an operation once per idempotency key, even if the client sends the request again."""
import hashlib
import json
from collections.abc import Callable
from datetime import timedelta

from fastapi.encoders import jsonable_encoder
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.errors import AppError, invalid
from app.models import IdempotencyKey
from app.utils.time import utcnow


def run_once(db: Session, *, owner: str, operation: str, key: str | None, request: dict,
             action: Callable[[], object]) -> dict:
    """The key row and the result are saved in one transaction.

    A second request with the same key waits on the unique constraint until the first one
    commits, then gets the first result back. If the first one failed, its key row was rolled
    back too, so a retry is allowed.
    """
    if not key or len(key) > 100:
        raise AppError(400, "IDEMPOTENCY_KEY_REQUIRED", "Send an Idempotency-Key header (agents: request_id) of up to 100 characters")
    request_hash = hashlib.sha256(json.dumps(jsonable_encoder(request), sort_keys=True).encode()).hexdigest()

    inserted = db.scalar(insert(IdempotencyKey)
                         .values(owner=owner, operation=operation, key=key, request_hash=request_hash)
                         .on_conflict_do_nothing().returning(IdempotencyKey.id))
    if inserted is None:
        saved = db.scalar(select(IdempotencyKey).where(
            IdempotencyKey.owner == owner, IdempotencyKey.operation == operation, IdempotencyKey.key == key))
        if saved.request_hash != request_hash:
            raise invalid("IDEMPOTENCY_KEY_REUSED", "This key was already used for a different request")
        return saved.response

    response = jsonable_encoder(action())
    db.get(IdempotencyKey, inserted).response = response
    db.flush()
    return response


def purge_old(db: Session) -> None:
    """Keys are remembered for 24 hours."""
    db.execute(delete(IdempotencyKey).where(IdempotencyKey.created_at < utcnow() - timedelta(hours=24)))
