"""Quotes, approval, payment and orders (SS-M5, SS-M9)."""
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from sqlalchemy import func, select

from app.integrations.payment import get_payment_provider
from app.jobs.housekeeping import run_tasks
from app.models import CustomerOrder, OpsCase, PaymentEvent, PaymentIntent, Quote
from app.utils.time import utcnow


def new_key():
    return str(uuid.uuid4())


def age(db, model, row_id, **changes):
    row = db.get(model, uuid.UUID(row_id))
    for name, value in changes.items():
        setattr(row, name, value)
    db.commit()


def expire(db, quote_id):
    age(db, Quote, quote_id, expires_at=utcnow() - timedelta(seconds=1))


def test_t04_two_buyers_cannot_buy_the_last_piece(login, offer, client):
    last = offer("sahyadri", "VAYU-750-B3")
    assert last.available_qty == 1
    body = {"items": [{"offer_id": str(last.id), "quantity": 1}], "deliver_to": "411038"}

    def attempt(headers):
        r = client.post("/api/v1/quotes", headers={**headers, "Idempotency-Key": new_key()}, json=body)
        return r.status_code, r.json().get("error", {}).get("code")
    with ThreadPoolExecutor(8) as pool:
        answers = sorted(pool.map(attempt, [login("consumer"), login("consumer2")] * 4), key=str)
    assert answers == [(201, None)] + [(409, "RESERVED")] * 7  # "somebody else is buying it at the moment"
    assert offer("sahyadri", "VAYU-750-B3").reserved_qty == 1


def test_t03_price_change_needs_a_new_approval(api, login, offer, make_quote, approve, partner):
    buyer, o = login("consumer"), offer("sahyadri", "VAYU-750-R3")
    q = make_quote(buyer, o)
    assert q["total_paise"] == 349_900
    api("PUT", f"/merchant/offers/{o.id}", login("merchant"), {"price_paise": 359_900, "mrp_paise": 429_500, "stock_qty": 12})
    assert api("GET", f"/quotes/{q['id']}/changes", buyer)[0]["new"] == "₹3,599"
    error = approve(buyer, q, 409, "PRICE_CHANGED")["error"]
    assert "₹3,499" in error["message"] and "₹3,599" in error["message"]
    assert error["fields"] == [{"name": "quote.total", "problem": "approve the new total to continue"}]
    new = api("POST", f"/quotes/{q['id']}/refresh", buyer, expect=201)
    assert (new["previous_total_paise"], new["total_paise"], new["status"]) == (349_900, 359_900, "open")
    approve(buyer, q, 409, "QUOTE_CLOSED")
    assert partner(approve(buyer, new)["id"]).json()["order_no"].startswith("ORD-")
    assert offer("sahyadri", "VAYU-750-R3").reserved_qty == 0


def test_t11_forged_and_repeated_payment(login, offer, make_quote, approve, partner, db):
    q = make_quote(login("consumer"), offer("sahyadri", "VAYU-750-R3"))
    payment = approve(login("consumer"), q)
    forged = partner(payment["id"], signature="0" * 64)
    assert (forged.status_code, forged.json()["error"]["code"]) == (401, "BAD_SIGNATURE")
    assert db.scalar(select(func.count()).select_from(CustomerOrder)) == 0
    first, second = partner(payment["id"], event_id="evt_1"), partner(payment["id"], event_id="evt_1")
    third = partner(payment["id"], event_id="evt_2")
    assert first.json()["order_no"] == second.json()["order_no"] == third.json()["order_no"]
    assert [r.json()["status"] for r in (first, second, third)] == ["accepted", "already_known", "accepted"]
    db.commit()
    assert db.scalar(select(func.count()).select_from(CustomerOrder)) == 1
    assert db.scalar(select(func.count()).select_from(PaymentEvent)) == 2
    assert offer("sahyadri", "VAYU-750-R3").stock_qty == 11


def test_the_same_message_in_parallel_makes_one_order(login, offer, make_quote, approve, partner, db):
    buyer = login("consumer")
    payment = approve(buyer, make_quote(buyer, offer("sahyadri", "SAH-C500")))
    db.commit()
    intent = db.get(PaymentIntent, uuid.UUID(payment["id"]))
    ref, amount = intent.provider_ref, intent.amount_paise
    db.commit()
    from fastapi.testclient import TestClient

    from app.main import app

    def send(i):
        body, timestamp, signature = get_payment_provider().make_message(ref, "paid", amount, f"evt_{i % 2}")
        with TestClient(app) as c:
            return c.post("/api/v1/integrations/payment-events", content=body,
                          headers={"X-Timestamp": timestamp, "X-Signature": signature}).status_code
    with ThreadPoolExecutor(6) as pool:
        assert set(pool.map(send, range(6))) == {200}
    assert db.scalar(select(func.count()).select_from(CustomerOrder)) == 1


def test_wrong_amount_makes_no_order_but_a_case(api, login, offer, make_quote, approve, partner, db):
    buyer = login("consumer")
    payment = approve(buyer, make_quote(buyer, offer("sahyadri", "VAYU-750-R3")))
    r = partner(payment["id"], amount=349_800)
    assert (r.status_code, r.json()["error"]["code"]) == (422, "AMOUNT_MISMATCH")
    db.commit()
    assert db.scalar(select(func.count()).select_from(CustomerOrder)) == 0
    assert db.scalar(select(OpsCase.kind)) == "payment_mismatch"
    assert api("GET", "/operations/cases", login("operator"))[0]["kind"] == "payment_mismatch"
    assert offer("sahyadri", "VAYU-750-R3").reserved_qty == 0


def test_old_message_is_refused(client, login, offer, make_quote, approve, monkeypatch):
    import time
    buyer = login("consumer")
    approve(buyer, make_quote(buyer, offer("sahyadri", "SAH-C500")))
    now = time.time()
    monkeypatch.setattr("app.integrations.payment.time.time", lambda: now - 301)
    body, timestamp, signature = get_payment_provider().make_message("x", "paid", 1)
    monkeypatch.undo()
    r = client.post("/api/v1/integrations/payment-events", content=body, headers={"X-Timestamp": timestamp, "X-Signature": signature})
    assert r.status_code == 401


def test_double_click_on_approve_starts_one_payment(api, login, offer, make_quote, client, db):
    buyer = login("consumer")
    q = make_quote(buyer, offer("sahyadri", "SAH-C500"))
    body = {"approved_total_paise": q["total_paise"], "address_id": api("GET", "/me/addresses", buyer)[0]["id"]}

    def click(key):
        return client.post(f"/api/v1/quotes/{q['id']}/approve", headers={**buyer, "Idempotency-Key": key}, json=body)
    with ThreadPoolExecutor(8) as pool:
        same = list(pool.map(click, ["one-key"] * 6))
        others = list(pool.map(click, [new_key() for _ in range(4)]))
    assert {r.status_code for r in same} == {201} and len({r.json()["id"] for r in same}) == 1
    assert {r.status_code for r in others} == {409}
    db.commit()
    assert db.scalar(select(func.count()).select_from(PaymentIntent)) == 1


def test_failed_payment_can_be_tried_again(api, login, offer, make_quote, approve, partner):
    buyer = login("consumer")
    q = make_quote(buyer, offer("sahyadri", "SAH-C500"))
    partner(approve(buyer, q)["id"], status="failed")
    again = api("GET", f"/quotes/{q['id']}", buyer)
    assert again["status"] == "approved" and again["payment_failed"]
    assert partner(approve(buyer, q)["id"]).json()["order_no"]


def test_idempotency_key_rules(api, login, offer):
    buyer, o = login("consumer"), offer("sahyadri", "SAH-C500")
    body = {"items": [{"offer_id": str(o.id), "quantity": 1}], "deliver_to": "411038"}
    api("POST", "/quotes", buyer, body, 400, "IDEMPOTENCY_KEY_REQUIRED")
    first = api("POST", "/quotes", buyer, body, 201, key="k1")
    assert api("POST", "/quotes", buyer, body, 201, key="k1")["id"] == first["id"]
    api("POST", "/quotes", buyer, {**body, "deliver_to": "411001"}, 422, "IDEMPOTENCY_KEY_REUSED", key="k1")
    assert offer("sahyadri", "SAH-C500").reserved_qty == 1


def test_quote_expires_and_frees_the_stock(api, login, offer, make_quote, approve, db):
    buyer = login("consumer")
    q = make_quote(buyer, offer("sahyadri", "VAYU-750-B3"))
    assert 895 < db.scalar(select(func.extract("epoch", Quote.expires_at - Quote.created_at))) < 905
    make_quote(login("consumer2"), offer("sahyadri", "VAYU-750-B3"), expect=409, code="RESERVED")
    expire(db, q["id"])
    approve(buyer, q, 409, "QUOTE_EXPIRED")
    make_quote(login("consumer2"), offer("sahyadri", "VAYU-750-B3"))  # at once, without the background job


def test_background_job_expires_quotes(login, offer, make_quote, db):
    q = make_quote(login("consumer"), offer("sahyadri", "SAH-C500"))
    expire(db, q["id"])
    run_tasks()
    assert offer("sahyadri", "SAH-C500").reserved_qty == 0


def test_money_that_arrives_too_late_is_refunded(api, login, offer, make_quote, approve, partner, db):
    buyer = login("consumer")
    q = make_quote(buyer, offer("sahyadri", "SAH-C500"))
    payment = approve(buyer, q)
    expire(db, q["id"])
    age(db, PaymentIntent, payment["id"], created_at=utcnow() - timedelta(minutes=11))
    run_tasks()  # the partner was silent for ten minutes: the reservation ends
    assert offer("sahyadri", "SAH-C500").reserved_qty == 0
    assert partner(payment["id"]).json()["order_no"] is None
    run_tasks()
    assert api("GET", f"/payments/{payment['id']}", buyer)["status"] == "refunded"


def test_approval_must_match_total_and_address(api, login, offer, make_quote, approve):
    buyer = login("consumer")
    q = make_quote(buyer, offer("sahyadri", "SAH-C500"))
    approve(buyer, q, 409, "TOTAL_MISMATCH", approved_total_paise=1)
    other = api("POST", "/me/addresses", buyer, {"label": "Office", "text": "1 MG Road, Mumbai", "pincode": "400001"}, 201)
    approve(buyer, q, 422, "ADDRESS_MISMATCH", address_id=other["id"])
    assert api("POST", f"/quotes/{q['id']}/decline", buyer)["status"] == "rejected"
    assert offer("sahyadri", "SAH-C500").reserved_qty == 0
    approve(buyer, q, 409, "QUOTE_CLOSED")


def test_cancel_before_the_parcel_leaves(api, login, offer, buy):
    buyer = login("consumer")
    order_id = buy(buyer, offer("sahyadri", "SAH-C500"), 3)
    assert offer("sahyadri", "SAH-C500").stock_qty == 17
    order = api("POST", f"/orders/{order_id}/cancel", buyer, {"reason": "Changed my mind"})
    assert order["status"] == "cancelled" and order["refunds"][0]["status"] == "sent_to_partner"
    assert offer("sahyadri", "SAH-C500").stock_qty == 20
    run_tasks()
    order = api("GET", f"/orders/{order_id}", buyer)
    assert (order["payment_status"], order["refunds"][0]["status"]) == ("refunded", "completed")


def test_quantity_area_and_stock_age_rules(login, offer, make_quote, db):
    buyer = login("consumer")
    make_quote(buyer, offer("sahyadri", "SAH-C500"), 21, expect=409, code="OUT_OF_STOCK")
    make_quote(buyer, offer("s1", "ARA-BL20"), 10, expect=422, code="BELOW_MOQ")
    make_quote(buyer, offer("sahyadri", "SAH-C500"), 0, expect=422)
    make_quote(buyer, offer("sahyadri", "SAH-C500"), pincode="560001", expect=422, code="AREA_NOT_SERVED")
    o = offer("sahyadri", "SAH-C500")
    o.stock_updated_at = utcnow() - timedelta(hours=73)
    db.commit()
    make_quote(buyer, o, expect=409, code="STOCK_TOO_OLD")


def test_stock_cannot_drop_below_reserved(api, login, offer, make_quote):
    o = offer("sahyadri", "SAH-C500")
    make_quote(login("consumer"), o, 5)
    api("PUT", f"/merchant/offers/{o.id}", login("merchant"), {"price_paise": 219_900, "stock_qty": 4}, 409,
        "STOCK_BELOW_RESERVED")


def test_coupon(api, login, offer, make_quote):
    merchant, buyer = login("merchant"), login("consumer")
    until = (utcnow() + timedelta(days=5)).isoformat()
    api("POST", "/merchant/coupons/new", merchant, {"code": "DIWALI150", "amount_paise": 15_000, "minimum_paise": 200_000,
                                                    "valid_until": until}, 201)
    q = make_quote(buyer, offer("sahyadri", "SAH-C500"), coupon="diwali150")
    assert (q["discount_paise"], q["total_paise"]) == (15_000, 219_900 - 15_000)
    make_quote(buyer, offer("deccan", "SAH-C500"), expect=422, code="INVALID_COUPON", coupon="DIWALI150")


def test_cart_with_two_sellers_makes_two_quotes(api, login, offer):
    buyer = login("consumer")
    for seller, sku in (("sahyadri", "SAH-C500"), ("deccan", "DHW-STW"), ("sahyadri", "NIL-QB15")):
        api("PUT", "/cart/items", buyer, {"offer_id": str(offer(seller, sku).id), "quantity": 1})
    groups = {g["merchant_name"]: g for g in api("GET", "/cart?pincode=411038", buyer)}
    assert groups["Sahyadri Home Store"]["total_paise"] == 219_900 + 109_900
    assert groups["Deccan Appliances"]["delivery_paise"] == 14_900
    quotes = api("POST", "/cart/checkout", buyer, {"deliver_to": "411038"}, 201)
    assert len({q["merchant_id"] for q in quotes}) == 2 and api("GET", "/cart", buyer) == []
    assert api("GET", "/cart", login("consumer2")) == []


def test_order_confirmation_and_old_title(api, client, login, offer, buy, db):
    """SS-M2 AC4: the order still shows the title from the day of the purchase."""
    buyer = login("consumer")
    order_id = buy(buyer, offer("sahyadri", "VAYU-750-R3"))
    offer("sahyadri", "VAYU-750-R3").variant.product.name = "Vayu New Name Grinder"
    db.commit()
    order = api("GET", f"/orders/{order_id}", buyer)
    assert order["lines"][0]["title"] == "Vayu 750 W Mixer Grinder (Red, 3 jars)"
    assert "Kothrud" in order["address"] and order["upi_fee_paise"] is None
    pdf = client.get(f"/api/v1/orders/{order_id}/confirmation.pdf", headers=buyer)
    assert pdf.content.startswith(b"%PDF")
