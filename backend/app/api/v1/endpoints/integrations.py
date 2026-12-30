"""Doors for other companies' systems. Each message must be signed; there is no login."""
import json

from fastapi import APIRouter, Request
from pydantic import ValidationError

from app.core import rate_limit
from app.core.config import get_settings
from app.core.crypto import decrypt, signature_ok
from app.core.errors import AppError, invalid
from app.core.permissions import DB, client_ip, is_blocked_demo
from app.db.session import set_scope, system_scope
from app.models import Merchant
from app.schemas.checkout import DeliveryMessage
from app.schemas.feeds import ApiFeedPush, FeedRunDetail, StockPatch, StockPatchResult
from app.services import feed_service, merchant_service, order_service, payment_service

router = APIRouter(tags=["Signed partner messages"])
MAX_BODY = 2_000_000


def _body(model, example: dict | None = None) -> dict:
    schema = model.model_json_schema(ref_template="#/components/schemas/{model}") if model else {"type": "object"}
    schema.pop("$defs", None)
    return {"requestBody": {"required": True, "content": {"application/json": {"schema": schema, **(
        {"example": example} if example else {})}}}}


async def _signed(request: Request) -> tuple[bytes, str | None, str | None]:
    rate_limit.check(f"partner:{client_ip(request)}", 300)
    body = await request.body()
    if len(body) > MAX_BODY:
        raise AppError(413, "TOO_LARGE", "The message is too large")
    return body, request.headers.get("x-timestamp"), request.headers.get("x-signature")


def _bad_signature() -> AppError:
    return AppError(401, "BAD_SIGNATURE", "The signature is wrong or the message is older than five minutes")


def _read(model, body: bytes):
    try:
        return model.model_validate(json.loads(body))
    except ValidationError as exc:
        first = exc.errors()[0]
        raise invalid("VALIDATION_ERROR", f"{'.'.join(map(str, first['loc']))}: {first['msg']}") from exc
    except ValueError as exc:
        raise invalid("INVALID_MESSAGE", "The message is not valid JSON") from exc


@router.post("/integrations/payment-events", openapi_extra=_body(None, {
    "event_id": "evt_1", "payment_id": "sim_pay_...", "status": "paid", "amount": "3499.00"}))
async def payment_events(request: Request, db: DB) -> dict[str, str | None]:
    """Signature = HMAC-SHA256(secret, timestamp + "." + body). Sending a message twice changes nothing."""
    message = await _signed(request)
    try:
        with system_scope(db):
            order, is_new = payment_service.receive(db, *message)
    except AppError as exc:
        if payment_service.is_mismatch(exc):
            db.commit()  # keep the case for the operator
        raise
    db.commit()
    return {"status": "accepted" if is_new else "already_known", "order_no": order.order_no if order else None}


@router.post("/integrations/delivery-events", openapi_extra=_body(DeliveryMessage))
async def delivery_events(request: Request, db: DB) -> dict[str, str]:
    body, timestamp, signature = await _signed(request)
    if not signature_ok(get_settings().partner_webhook_secret, timestamp, body, signature):
        raise _bad_signature()
    with system_scope(db):
        is_new = order_service.receive_delivery_message(db, _read(DeliveryMessage, body))
    db.commit()
    return {"status": "accepted" if is_new else "already_known"}


# ---- A merchant's own system ----
async def _merchant_message(request: Request, db) -> tuple[Merchant, bytes]:
    body, timestamp, signature = await _signed(request)
    merchant = merchant_service.by_id_for_api(db, request.headers.get("x-merchant-id", ""))
    if not merchant.api_secret_encrypted or is_blocked_demo(merchant.organization):
        raise _bad_signature()
    secret = decrypt(merchant.api_secret_encrypted)  # None when it was encrypted with another key
    if secret is None or not signature_ok(secret, timestamp, body, signature):
        raise _bad_signature()
    if merchant.status not in ("active", "paused"):
        raise AppError(403, "MERCHANT_NOT_ACTIVE", "This merchant account is not active")
    set_scope(db, merchant.org_id, merchant.id)
    return merchant, body


@router.post("/merchant-api/feed", response_model=FeedRunDetail, openapi_extra=_body(ApiFeedPush), tags=["Merchant feed API"])
async def push_feed(request: Request, db: DB):
    """Same checks as a file upload. Headers: X-Merchant-Id, X-Timestamp, X-Signature."""
    merchant, body = await _merchant_message(request, db)
    data = _read(ApiFeedPush, body)
    run = feed_service.push(db, merchant, data.rows, data.kind)
    db.commit()
    return feed_service.run_out(db, run)


@router.patch("/merchant/offers/stock", response_model=StockPatchResult, openapi_extra=_body(StockPatch), tags=["Merchant feed API"])
async def patch_stock(request: Request, db: DB):
    """Fast stock update for up to 500 items. An older `updated_at` is ignored."""
    merchant, body = await _merchant_message(request, db)
    result = feed_service.patch_stock(db, merchant, _read(StockPatch, body).items)
    db.commit()
    return result
