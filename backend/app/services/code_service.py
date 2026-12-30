"""One-time codes for risky steps: connecting an agent and raising its limits.

There is no SMS partner in this version. The code is returned to the screen as a "simulated SMS",
so this shows the flow but is not a real second factor.
"""
import secrets
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import hash_token
from app.models import AppUser, OneTimeCode
from app.utils.time import utcnow

MINUTES, MAX_ATTEMPTS = 5, 5


def send_code(db: Session, user: AppUser, purpose: str) -> str:
    db.execute(update(OneTimeCode).where(OneTimeCode.user_id == user.id, OneTimeCode.used_at.is_(None))
               .values(used_at=utcnow()))
    code = f"{secrets.randbelow(1_000_000):06d}"
    db.add(OneTimeCode(user_id=user.id, purpose=purpose, code_hash=hash_token(f"{user.id}:{code}"),
                       expires_at=utcnow() + timedelta(minutes=MINUTES)))
    db.flush()
    return code


def check_code(db: Session, user: AppUser, purpose: str, code: str | None) -> None:
    saved = db.scalar(select(OneTimeCode).where(
        OneTimeCode.user_id == user.id, OneTimeCode.purpose == purpose, OneTimeCode.used_at.is_(None),
        OneTimeCode.expires_at > utcnow()).order_by(OneTimeCode.created_at.desc()).with_for_update())
    if saved is None or saved.attempts >= MAX_ATTEMPTS:
        raise AppError(422, "CODE_REQUIRED", "Ask for a one-time code first", field="code")
    if not code or hash_token(f"{user.id}:{code}") != saved.code_hash:
        saved.attempts += 1
        db.commit()  # the failed attempt must count, although this request is refused
        raise AppError(422, "WRONG_CODE", "The one-time code is wrong", field="code")
    saved.used_at = utcnow()
    db.flush()
