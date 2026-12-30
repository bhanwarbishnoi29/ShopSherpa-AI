"""Field encryption for personal and secret values, and signatures for partner messages."""
import base64
import hashlib
import hmac
import time
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings

MAX_MESSAGE_AGE_SECONDS = 300


@lru_cache
def _cipher() -> Fernet:
    s = get_settings()
    key = hashlib.sha256((s.field_encryption_key or f"fields:{s.secret_key}").encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt(text: str | None) -> str | None:
    return _cipher().encrypt(text.encode()).decode() if text else None


def decrypt(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return _cipher().decrypt(value.encode()).decode()
    except InvalidToken:
        return None  # the key was changed; never crash a page because of it


def blind_index(text: str) -> str:
    """The same text always gives the same value, so duplicates can be found without storing the text."""
    return hmac.new(get_settings().secret_key.encode(), text.upper().encode(), hashlib.sha256).hexdigest()


def sign(secret: str, timestamp: str, body: bytes) -> str:
    return hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()


def signature_ok(secret: str, timestamp: str | None, body: bytes, signature: str | None) -> bool:
    """The signature must fit and the message must be at most five minutes old."""
    if not timestamp or not signature or not timestamp.isdigit():
        return False
    fresh = abs(time.time() - int(timestamp)) <= MAX_MESSAGE_AGE_SECONDS
    return hmac.compare_digest(sign(secret, timestamp, body), signature) and fresh
