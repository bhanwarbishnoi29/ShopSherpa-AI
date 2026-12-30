"""Delivery, returns and refunds (SS-M10). Workflow E."""
import json
import time
import uuid
from datetime import timedelta

import pytest

from app.core.config import get_settings
from app.core.crypto import sign
from app.jobs.housekeeping import SLOW, run_tasks
from app.models import CustomerOrder
from app.utils.time import business_today, utcnow


@pytest.fixture
def courier(client):
    def do(tracking_no, status, at, event_id=None, place="Pune", secret=None):
        body = json.dumps({"event_id": event_id or uuid.uuid4().hex, "tracking_no": tracking_no, "status": status, "place": place,
                           "at": at.isoformat()}).encode()
        stamp = str(int(time.time()))
        return client.post("/api/v1/integrations/delivery-events", content=body, headers={
            "X-Timestamp": stamp, "X-Signature": sign(secret or get_settings().partner_webhook_secret, stamp, body)})
    return do


@pytest.fixture
def shipped(api, login, offer, buy):
    """An order that has left with one parcel. Returns (order id, buyer, merchant)."""
    def do(sku="SAH-C500", quantity=1, tracking="TRK-1001", **more):
        buyer, merchant = login("consumer"), login("merchant")
        order_id = buy(buyer, offer("sahyadri", sku), quantity, **more)
        for step in ("accept", "pack"):
            api("POST", f"/merchant/orders/{order_id}/{step}", merchant)
        api("POST", f"/merchant/orders/{order_id}/ship", merchant, {"carrier": "BlueDart", "tracking_no": tracking})
        return order_id, buyer, merchant
    return do


@pytest.fixture
def delivered(api, shipped):
    def do(*args, **kwargs):
        order_id, buyer, merchant = shipped(*args, **kwargs)
        api("POST", f"/merchant/orders/{order_id}/delivered", merchant)
        return order_id, buyer, merchant
    return do


def ask_return(api, buyer, order_id, expect=201, code=None, **changes):
    body = {"reason_code": "not_as_described", "solution": "refund", "reason": "It is too loud", **changes}
    return api("POST", f"/orders/{order_id}/returns", buyer, body, expect, code)


def test_steps_must_be_in_order(api, login, offer, buy):
    buyer, merchant = login("consumer"), login("merchant")
    order_id = buy(buyer, offer("sahyadri", "SAH-C500"))
    path = f"/merchant/orders/{order_id}"
    api("POST", f"{path}/pack", merchant, None, 409, "INVALID_STATUS")
    order = api("POST", f"{path}/accept", merchant)
    assert order["upi_fee_paise"] is not None and "Kothrud" in order["address"]
    api("POST", f"{path}/ship", merchant, {"carrier": "BlueDart", "tracking_no": "T-1"}, 409)
    api("POST", f"{path}/pack", merchant)
    api("POST", f"{path}/ship", merchant, {"carrier": "BlueDart"}, 422)  # no tracking number, no "shipped"
    api("POST", f"{path}/ship", merchant, {"carrier": "BlueDart", "tracking_no": "TRK-1"})
    seen = api("GET", f"/orders/{order_id}", buyer)
    assert [e["status"] for e in seen["events"]] == ["ordered", "accepted", "packed", "shipped"]
    assert seen["shipments"][0]["tracking_no"] == "TRK-1"


def test_ac4_events_in_the_wrong_order(api, shipped, courier):
    order_id, buyer, _ = shipped()
    base = utcnow() + timedelta(minutes=1)
    assert courier("TRK-1001", "DELIVERED", base + timedelta(minutes=30), "evt-1").status_code == 200
    assert courier("TRK-1001", "OUT_FOR_DELIVERY", base, "evt-2").status_code == 200  # happened earlier, arrives later
    assert courier("TRK-1001", "DELIVERED", base, "evt-1").json()["status"] == "already_known"
    order = api("GET", f"/orders/{order_id}", buyer)
    assert order["status"] == "delivered" and order["shipments"][0]["status"] == "delivered"
    assert [e["status"] for e in order["events"]][-1] == "delivered"
    assert courier("TRK-1001", "DELIVERED", base, secret="wrong").status_code == 401
    assert courier("NOPE", "DELIVERED", base).status_code == 404


def test_two_parcels(api, login, offer, buy, courier):
    buyer, merchant = login("consumer"), login("merchant")
    order_id = buy(buyer, offer("sahyadri", "SAH-C500"), 2)
    path = f"/merchant/orders/{order_id}"
    api("POST", f"{path}/accept", merchant)
    api("POST", f"{path}/pack", merchant)
    assert api("POST", f"{path}/ship", merchant, {"carrier": "X1", "tracking_no": "P-1", "last_parcel": False})["status"] == "part_shipped"
    assert api("POST", f"{path}/ship", merchant, {"carrier": "X1", "tracking_no": "P-2"})["status"] == "shipped"
    at = utcnow() + timedelta(minutes=1)
    courier("P-1", "DELIVERED", at)
    assert api("GET", f"/orders/{order_id}", buyer)["status"] == "shipped"
    courier("P-2", "DELIVERED", at)
    assert api("GET", f"/orders/{order_id}", buyer)["status"] == "delivered"


def test_ac3_no_cancel_after_the_parcel_has_left(api, shipped):
    order_id, buyer, _ = shipped()
    error = api("POST", f"/orders/{order_id}/cancel", buyer, {"reason": "Too late"}, 409, "CANNOT_CANCEL")["error"]
    assert error["details"]["offer"] == "return"


def test_sm1_ac4_unaccepted_order_is_cancelled(api, login, offer, buy, db):
    buyer = login("consumer")
    order_id = buy(buyer, offer("sahyadri", "SAH-C500"), 2)
    db.commit()
    db.get(CustomerOrder, uuid.UUID(order_id)).accept_by = utcnow() - timedelta(seconds=1)
    db.commit()
    run_tasks()
    run_tasks()
    order = api("GET", f"/orders/{order_id}", buyer)
    assert (order["status"], order["payment_status"]) == ("cancelled", "refunded")
    assert offer("sahyadri", "SAH-C500").stock_qty == 20
    # The missed order counts against the merchant: 3 of 101 cancelled now.
    score = api("GET", "/merchant/dashboard", login("merchant"))["reliability"]
    assert score["orders"] == 101 and score["cancelled_pct"] == 3.0
    assert any("cancelled" in n["title"] for n in api("GET", "/notifications", buyer)["items"])


def test_t20_partial_refund(api, login, offer, buy, db):
    """3 pieces of 500 with 150 discount; one goes back: 450."""
    merchant, buyer = login("merchant"), login("consumer")
    kettle = offer("sahyadri", "NIL-QB15")
    kettle.price_paise = 50_000
    db.commit()
    until = (utcnow() + timedelta(days=5)).isoformat()
    api("POST", "/merchant/coupons/new", merchant, {"code": "MINUS150", "amount_paise": 15_000, "valid_until": until}, 201)
    order_id = buy(buyer, kettle, 3, coupon="MINUS150")
    path = f"/merchant/orders/{order_id}"
    for step, body in (("accept", None), ("pack", None), ("ship", {"carrier": "X1", "tracking_no": "K-1"}), ("delivered", None)):
        api("POST", f"{path}/{step}", merchant, body)
    line = api("GET", f"/orders/{order_id}", buyer)["lines"][0]["id"]
    order = ask_return(api, buyer, order_id, items=[{"order_line_id": line, "quantity": 1}])
    assert order["returns"][0]["refund_paise"] == 45_000
    request_id = order["returns"][0]["id"]
    api("POST", f"/merchant/returns/{request_id}", login("merchant2"), {"decision": "approve"}, 404)
    answer = api("POST", f"/merchant/returns/{request_id}", merchant, {"decision": "approve"})
    assert (answer["status"], answer["refund_status"]) == ("completed", "sent_to_partner")
    run_tasks()
    order = api("GET", f"/orders/{order_id}", buyer)
    assert order["refunds"] == [{**order["refunds"][0], "amount_paise": 45_000, "status": "completed"}]
    assert order["status"] == "delivered" and order["payment_status"] == "succeeded"
    ask_return(api, buyer, order_id, 422, "TOO_MANY_ITEMS", items=[{"order_line_id": line, "quantity": 3}])


def test_ac2_refund_never_above_the_payment(db, login, offer, buy, api):
    """3,599 paid and 3,000 refunded: another 1,000 is refused, 599 is possible."""
    from app.core.errors import AppError
    from app.services import refund_service
    offer("sahyadri", "VAYU-750-R3").price_paise = 359_900
    db.commit()
    order_id = buy(login("consumer"), offer("sahyadri", "VAYU-750-R3"))
    db.commit()
    intent_id = db.get(CustomerOrder, uuid.UUID(order_id)).payment_intent_id
    refund_service.create(db, intent_id, 300_000, "First")
    with pytest.raises(AppError) as error:
        refund_service.create(db, intent_id, 100_000, "Second")
    assert (error.value.status, error.value.code, error.value.details["possible_paise"]) == (422, "REFUND_TOO_HIGH", 59_900)


def test_return_rules(api, delivered, client, login, offer, db):
    order_id, buyer, merchant = delivered()
    ask_return(api, buyer, order_id, 422, "PHOTO_REQUIRED", reason_code="damaged")
    ask_return(api, buyer, order_id, 422, "WRONG_SOLUTION", reason_code="changed_mind", solution="repair")
    import io

    from PIL import Image
    picture = io.BytesIO()
    Image.new("RGB", (300, 300), "red").save(picture, "JPEG")
    photo = client.post("/api/v1/files", headers=buyer, data={"kind": "return_photo"},
                        files={"file": ("x.jpg", picture.getvalue())}).json()["id"]
    order = ask_return(api, buyer, order_id, reason_code="damaged", photo_file_id=photo)
    assert order["returns"][0]["refund_paise"] == 219_900
    assert client.get(f"/api/v1/files/{photo}", headers=merchant).status_code == 200      # the seller of this order
    assert client.get(f"/api/v1/files/{photo}", headers=login("merchant2")).status_code == 404
    api("POST", f"/merchant/returns/{order['returns'][0]['id']}", merchant, {"decision": "reject"}, 422)
    api("POST", f"/merchant/returns/{order['returns'][0]['id']}", merchant, {"decision": "approve"})
    assert api("GET", f"/orders/{order_id}", buyer)["status"] == "returned"
    assert api("GET", "/merchant/returns/reasons", merchant) == [{"reason_code": "damaged", "count": 1}]


def test_changed_mind_costs_the_return_and_waits_for_the_goods(api, delivered):
    order_id, buyer, merchant = delivered(tracking="TRK-9")
    row = ask_return(api, buyer, order_id, reason_code="changed_mind")["returns"][0]
    assert (row["status"], row["refund_paise"], row["refund_status"]) == ("approved", 219_900 - 9_900, None)
    done = api("POST", f"/merchant/returns/{row['id']}", merchant, {"decision": "complete"})
    assert (done["status"], done["refund_status"]) == ("completed", "sent_to_partner")


def test_return_period(api, delivered, db):
    order_id, buyer, _ = delivered(tracking="TRK-8")
    db.commit()
    db.get(CustomerOrder, uuid.UUID(order_id)).delivered_at = utcnow() - timedelta(days=9)
    db.commit()
    ask_return(api, buyer, order_id, 409, "RETURN_WINDOW_CLOSED", reason_code="changed_mind")


def test_late_and_quiet_parcels(api, login, offer, buy, db):
    buyer = login("consumer")
    order_id = buy(buyer, offer("sahyadri", "SAH-C500"))
    db.commit()
    db.get(CustomerOrder, uuid.UUID(order_id)).promised_date = business_today()
    db.commit()
    for _ in range(3):
        run_tasks(SLOW)  # however often it runs, one message
    titles = [n["title"] for n in api("GET", "/notifications", buyer)["items"]]
    assert sum("may be late" in t for t in titles) == 1


def test_not_received_goes_to_an_operator(api, delivered, login):
    order_id, buyer, _ = delivered(tracking="TRK-7")
    api("POST", f"/orders/{order_id}/help", buyer, {"kind": "not_received", "text": "It says delivered, I have nothing"}, 201)
    operator = login("operator")
    case = api("GET", "/operations/cases", operator)[0]
    assert case["title"].startswith("Not received: order ORD-")
    api("POST", f"/operations/cases/{case['id']}/close", operator, {"note": "The courier found the parcel at your neighbour"})
    assert "neighbour" in api("GET", "/notifications", buyer)["items"][0]["body"]


def test_orders_export_and_packing_slip(client, delivered):
    order_id, _, merchant = delivered(tracking="TRK-6")
    assert "ORD-" in client.get("/api/v1/merchant/orders.csv", headers=merchant).text

    actions = {e["action"] for e in client.get("/api/v1/audit", headers=merchant).json()["items"]}
    assert "orders.exported" in actions  # exports of private data are recorded

    def total(**filters):
        return client.get("/api/v1/merchant/orders", headers=merchant, params=filters).json()["total"]
    assert total(q="ORD-") >= 1 and total(q="NOTHING") == 0 and total(by_agent=True) == 0
    assert total(since="2999-01-01") == 0 and total(since="2020-01-01", status="delivered") >= 1
    slip = client.get(f"/api/v1/merchant/orders/{order_id}/packing-slip.pdf", headers=merchant)
    assert slip.content.startswith(b"%PDF")
