"""Company buying: request, sealed quotations, comparison, approval, purchase order, matching (SS-M8)."""
import io
import uuid
from datetime import timedelta

import pytest
from openpyxl import load_workbook
from sqlalchemy import func, select

from app.db.session import SessionLocal, set_scope
from app.models import Merchant, PurchaseOrder, Rfq, SupplierQuoteVersion
from app.utils.time import business_today, utcnow

REASON = "9 days is enough. Saves ₹5,500."


@pytest.fixture
def demo_rfq(api, login):
    return next(r for r in api("GET", "/rfqs", login("requester"))["items"] if r["quantity"] == 500)


@pytest.fixture
def new_rfq(api, login, merchant_id):
    def do(suppliers=("s1", "s2", "s3"), quantity=100, expect=201, code=None, **changes):
        body = {"title": "Lights for the office", "description": "LED batten 20 W", "specifications": ["20 W", "4 ft", "6500 K"],
                "quantity": quantity, "deliveries": [{"label": "Office", "pincode": "411057", "quantity": quantity}],
                "required_by": str(business_today() + timedelta(days=15)), "deadline_at": (utcnow() + timedelta(days=3)).isoformat(),
                "supplier_ids": [merchant_id(s) for s in suppliers], "send_now": True, **changes}
        return api("POST", "/rfqs", login("requester"), body, expect, code)
    return do


@pytest.fixture
def answer(api, login, merchant_id):
    def do(rfq, supplier, unit=20_000, expect=201, code=None, **changes):
        body = {"pack_price_paise": unit, "offered_quantity": rfq["quantity"], "freight_paise": 0, "delivery_days": 5,
                "warranty_months": 24, "valid_until": str(business_today() + timedelta(days=40)), **changes}
        return api("POST", f"/rfqs/{rfq['id']}/suppliers/{merchant_id(supplier)}/quotes", login(f"supplier{supplier[1]}"),
                   body, expect, code)
    return do


@pytest.fixture
def close(db):
    def do(rfq):
        db.commit()
        db.get(Rfq, uuid.UUID(rfq["id"])).deadline_at = utcnow() - timedelta(seconds=1)
        db.commit()
    return do


def recommend(api, headers, rfq, merchant, expect=200, code=None, **changes):
    return api("POST", f"/rfqs/{rfq['id']}/recommend", headers, {"merchant_id": merchant, "reason": REASON, **changes}, expect, code)


def test_ac1_the_three_quotations_of_the_prd(api, login, demo_rfq):
    data = api("GET", f"/rfqs/{demo_rfq['id']}/comparison", login("requester"))
    rows = {r["supplier_name"]: r for r in data["rows"]}
    p, u, n = rows["Prakash Lighting"], rows["Ujjwal Electricals"], rows["Nova Lumen"]
    assert [r["landed_paise"] for r in (p, u, n)] == [11_200_000, 10_850_000, 10_650_000]
    assert [r["points"] for r in (p, u, n)] == [96.5, 83.6, 92.4]
    assert [r["per_unit_paise"] for r in (p, u, n)] == [22_400, 21_700, 21_300]
    assert [r["on_time_pct"] for r in (p, u, n)] == [96, 88, 92]
    assert u["unmet"] == ["14 days, required 12"] and p["unmet"] == n["unmet"] == []
    assert (n["gst_paise"], n["total_paise"]) == (1_917_000, 12_567_000)
    assert data["best"]["landed"] == n["merchant_id"] and data["best"]["delivery"] == p["merchant_id"]
    assert "Nova Lumen costs ₹5,500 less than Prakash Lighting and arrives 2 days later." in data["explanation"]
    assert demo_rfq["quotes_received"] == 3 and len(demo_rfq["suppliers"]) == 5


def test_workflow_d_from_recommendation_to_payment_check(api, client, login, demo_rfq, merchant_id, db):
    """AC3 and AC4: 1,25,670 is above the limit of 1,00,000; 500 ordered, 496 accepted, 500 invoiced."""
    requester, approver, nova = login("requester"), login("approver"), merchant_id("s3")
    path = f"/rfqs/{demo_rfq['id']}"
    recommend(api, requester, demo_rfq, nova, 422, reason="cheap")
    rfq = recommend(api, requester, demo_rfq, nova)
    assert rfq["status"] == "awaiting_approval"
    api("POST", f"{path}/purchase-order", requester, None, 409, "APPROVAL_REQUIRED")
    assert db.scalar(select(func.count()).select_from(PurchaseOrder)) == 0
    checks = {c["title"]: c for c in rfq["award"]["checks"]}
    assert checks["3 quotations"]["ok"]
    assert checks["Budget"]["text"] == "₹1,25,670 of ₹3,00,000 left for lighting" and checks["No split"]["ok"]
    assert "Prakash Lighting has 96.5" in checks["Not the most points"]["text"]
    api("POST", f"{path}/approve", requester, {"decision": "approve"}, 403)  # T-21: wrong role
    api("POST", f"{path}/approve", approver, {"decision": "reject"}, 422, "NOTE_REQUIRED")
    asked = api("POST", f"{path}/approve", approver, {"decision": "ask", "note": "Is the shorter warranty a problem?"})
    assert asked["status"] == "awaiting_approval" and asked["award"]["question"]
    api("POST", f"{path}/approval-answer", requester, {"answer": "No, it is two years as well."})
    rfq = api("POST", f"{path}/approve", approver, {"decision": "approve", "note": "Good price"})
    assert (rfq["award"]["decided_by"], rfq["award"]["reason"]) == ("Shalini Nair", REASON)
    po = api("POST", f"{path}/purchase-order", requester, None, 201)
    assert api("POST", f"{path}/purchase-order", requester, None, 201)["po_no"] == po["po_no"]  # never a second one
    assert po["po_no"].startswith(f"PO-{business_today().year}-") and po["total_paise"] == 12_567_000
    assert [d["quantity"] for d in po["deliveries"]] == [200, 200, 100]
    assert client.get(f"/api/v1/purchase-orders/{po['id']}/order.pdf", headers=approver).content.startswith(b"%PDF")
    supplier = login("supplier3")
    assert api("GET", "/supplier/purchase-orders", supplier)["items"][0]["po_no"] == po["po_no"]
    api("GET", f"/purchase-orders/{po['id']}", supplier, None, 403)
    # 300 and later 196 good pieces, 4 broken
    api("POST", f"/purchase-orders/{po['id']}/receipts", requester, {"quantity_accepted": 300}, 201)
    api("POST", f"/purchase-orders/{po['id']}/receipts", requester,
        {"quantity_accepted": 196, "quantity_rejected": 4, "notes": "Broken"}, 201)
    invoice = {"invoice_no": "NL-77", "quantity": 500, "unit_price_paise": 20_500, "freight_paise": 400_000, "gst_paise": 1_917_000}
    done = api("POST", f"/supplier/purchase-orders/{po['id']}/invoices", supplier, invoice, 201)["match"]
    assert done["status"] == "differences" and done["rows"][0]["difference"] == "Difference of 4 pieces, ₹820"
    assert done["payable_goods_paise"] == 10_168_000  # 496 x 205
    budget = api("GET", "/budgets", approver)[0]
    assert (budget["used_paise"], budget["left_paise"]) == (12_567_000, 30_000_000 - 12_567_000)
    report = api("GET", f"/reports/sourcing?start={business_today()}&end={business_today()}", approver)
    assert (report["orders"], report["by_supplier"][0]["supplier"]) == (1, "Nova Lumen")


def test_ac2_t15_prices_are_sealed_until_the_deadline(api, login, new_rfq, answer, close, db):
    rfq = new_rfq()
    answer(rfq, "s1", 21_200)
    requester, path = login("requester"), f"/rfqs/{rfq['id']}/comparison"
    error = api("GET", path, requester, None, 403, "SEALED_UNTIL")["error"]
    assert error["details"]["until"] and "open at" in error["message"]
    seen = api("GET", f"/rfqs/{rfq['id']}", requester)
    assert seen["sealed"] and seen["quotes_received"] == 1 and "21200" not in str(seen)
    assert "21200" not in str(api("GET", "/audit", requester)) and "21200" not in str(api("GET", "/audit", login("supplier2")))
    # The database itself hides the row from the buyer, from other suppliers and even from system steps.
    company, others = db.get(Rfq, uuid.UUID(rfq["id"])).org_id, db.scalar(select(Merchant).where(Merchant.display_name == "Nova Lumen"))
    mine = select(SupplierQuoteVersion).where(SupplierQuoteVersion.unit_price_paise == 21_200, SupplierQuoteVersion.offered_quantity == 100)
    for org, merchant, system in ((company, None, False), (others.org_id, others.id, False), (company, None, True)):
        with SessionLocal() as other:
            set_scope(other, org, merchant, system=system)
            assert other.scalars(mine).all() == []
    close(rfq)
    assert len(api("GET", path, requester)["rows"]) == 1


def test_suppliers_do_not_see_each_other(api, login, new_rfq, answer, merchant_id):
    rfq = new_rfq(("s1", "s2"))
    answer(rfq, "s1")
    seen = api("GET", "/supplier/rfqs", login("supplier2"))
    mine = next(r for r in seen if r["id"] == rfq["id"])
    assert "Prakash" not in str(mine) and "Imtiaz" not in str(mine) and mine["my_status"] == "invited"
    api("GET", f"/supplier/quotes/{rfq['id']}", login("supplier2"), None, 404)
    answer(rfq, "s3", expect=404)  # not invited
    body = {"pack_price_paise": 1, "offered_quantity": 100, "delivery_days": 1, "valid_until": str(business_today() + timedelta(days=40))}
    api("POST", f"/rfqs/{rfq['id']}/suppliers/{merchant_id('s1')}/quotes", login("supplier2"), body, 403)


def test_question_is_answered_for_everybody_without_a_name(api, login, new_rfq):
    rfq = new_rfq(("s1", "s2"))
    api("POST", f"/supplier/rfqs/{rfq['id']}/questions", login("supplier1"), {"text": "With or without clips?"}, 201)
    question = api("GET", f"/rfqs/{rfq['id']}", login("requester"))["questions"][0]
    api("POST", f"/rfqs/{rfq['id']}/questions/{question['id']}", login("requester"), {"answer": "With clips, please"})
    other = next(r for r in api("GET", "/supplier/rfqs", login("supplier2")) if r["id"] == rfq["id"])
    assert other["questions"][0]["answer"] == "With clips, please" and "Prakash" not in str(other)


def test_rules_before_sending(new_rfq):
    new_rfq(("s1",), expect=422, code="TOO_FEW_SUPPLIERS")
    new_rfq(specifications=["20 W"], expect=422)
    new_rfq(deadline_at=(utcnow() + timedelta(hours=5)).isoformat(), expect=422, code="DEADLINE_TOO_EARLY")
    new_rfq(required_by=str(business_today() + timedelta(days=1)), expect=422, code="REQUIRED_DATE_TOO_EARLY")
    new_rfq(weight_price=60, expect=422)
    new_rfq(deliveries=[{"label": "Office", "pincode": "411057", "quantity": 90}], expect=422)


def test_conditions_partial_quantity_and_boxes(api, login, new_rfq, answer, close, merchant_id):
    rfq = new_rfq(("s1", "s2"), quantity=100, min_warranty_months=24)
    answer(rfq, "s1", 240_000, pack_size=12, offered_quantity=96)            # a box of 12 for 2,400 = 200 each
    answer(rfq, "s2", 19_000, warranty_months=12)
    close(rfq)
    rows = {r["supplier_name"]: r for r in api("GET", f"/rfqs/{rfq['id']}/comparison", login("requester"))["rows"]}
    assert (rows["Prakash Lighting"]["unit_price_paise"], rows["Prakash Lighting"]["goods_paise"]) == (20_000, 1_920_000)
    assert rows["Prakash Lighting"]["unmet"] == ["partial quantity: 96 of 100"]
    assert rows["Ujjwal Electricals"]["unmet"] == ["12 months warranty, required 24"]
    recommend(api, login("requester"), rfq, merchant_id("s2"), 422, "EXTRA_REASON_NEEDED")
    done = recommend(api, login("requester"), rfq, merchant_id("s2"), extra_reason="One year is enough for this office")
    assert done["status"] == "approved"  # below the requester's own limit: no second person


def test_two_small_orders_are_added_for_the_limit(api, login, new_rfq, answer, close, merchant_id):
    """Splitting one need into two orders of 70,800 does not avoid the limit of 1,00,000."""
    results = []
    for _ in range(2):
        rfq = new_rfq(("s1", "s2"), quantity=300)
        answer(rfq, "s1", 20_000)
        answer(rfq, "s2", 21_000)
        close(rfq)
        results.append(recommend(api, login("requester"), rfq, merchant_id("s1")))
    assert [r["status"] for r in results] == ["approved", "awaiting_approval"]
    assert any(c["title"] == "Possible split" and not c["ok"] for c in results[1]["award"]["checks"])


def test_only_one_answer_and_late_answer(api, login, new_rfq, answer, close, merchant_id):
    rfq = new_rfq(("s1", "s2"))
    answer(rfq, "s1")
    close(rfq)
    requester = login("requester")
    assert api("GET", f"/rfqs/{rfq['id']}/comparison", requester)["warnings"][0].startswith("Only one supplier answered")
    recommend(api, requester, rfq, merchant_id("s1"), 422, "EXTRA_REASON_NEEDED")
    assert answer(rfq, "s2", 15_000)["versions"][0]["is_late"]
    data = api("GET", f"/rfqs/{rfq['id']}/comparison", requester)
    assert len(data["rows"]) == 1 and "late quotation" in data["warnings"][1]
    api("POST", f"/rfqs/{rfq['id']}/late-quotes/{merchant_id('s2')}", requester, None, 403)
    api("POST", f"/rfqs/{rfq['id']}/late-quotes/{merchant_id('s2')}", login("approver"))
    assert len(api("GET", f"/rfqs/{rfq['id']}/comparison", requester)["rows"]) == 2


def test_one_round_of_revised_offers(api, login, new_rfq, answer, close):
    rfq = new_rfq(("s1", "s2"))
    answer(rfq, "s1", 20_000)
    answer(rfq, "s2", 21_000)
    close(rfq)
    requester, path = login("requester"), f"/rfqs/{rfq['id']}/reopen"
    later = {"deadline_at": (utcnow() + timedelta(days=2)).isoformat()}
    again = api("POST", path, requester, later)
    assert (again["round_no"], again["sealed"], again["required_days"]) == (2, True, rfq["required_days"])
    versions = answer(rfq, "s2", 19_000)["versions"]
    assert [v["unit_price_paise"] for v in versions] == [21_000, 19_000]
    close(rfq)
    assert api("GET", f"/rfqs/{rfq['id']}/comparison", requester)["rows"][0]["supplier_name"] == "Ujjwal Electricals"
    api("POST", path, requester, later, 409, "ALREADY_REVISED")


def test_quotation_that_has_ended_cannot_be_approved(api, login, demo_rfq, merchant_id, db):
    recommend(api, login("requester"), demo_rfq, merchant_id("s3"))
    for v in db.scalars(select(SupplierQuoteVersion).where(SupplierQuoteVersion.unit_price_paise == 20_500)):
        v.valid_until = business_today() - timedelta(days=1)
    db.commit()
    api("POST", f"/rfqs/{demo_rfq['id']}/approve", login("approver"), {"decision": "approve"}, 409, "QUOTATION_EXPIRED")


def test_t21_nobody_approves_their_own_recommendation(api, login, demo_rfq, merchant_id, db):
    from app.models import AppUser
    recommend(api, login("requester"), demo_rfq, merchant_id("s3"))
    db.scalar(select(AppUser).where(AppUser.email == "requester@shopsherpa.demo")).role = "approver"  # promoted meanwhile
    db.commit()
    api("POST", f"/rfqs/{demo_rfq['id']}/approve", login("requester"), {"decision": "approve"}, 403, "OWN_REQUEST")


def test_other_companies_see_nothing(api, client, demo_rfq):
    r = client.post("/api/v1/auth/register", json={"email": "other@example.com", "password": "a-long-password",
                                                   "full_name": "Other", "account_type": "business", "organization_name": "Other Ltd"})
    other = {"Cookie": f"shopsherpa_session={r.cookies['shopsherpa_session']}"}
    client.cookies.clear()
    assert api("GET", "/rfqs", other)["total"] == 0
    api("GET", f"/rfqs/{demo_rfq['id']}", other, None, 404)


def test_downloads(client, login, demo_rfq):
    path, headers = f"/api/v1/rfqs/{demo_rfq['id']}/comparison", login("approver")
    sheet = load_workbook(io.BytesIO(client.get(f"{path}.xlsx", headers=headers).content)).active
    cells = [c.value for row in sheet.iter_rows() for c in row]
    assert 106500 in cells and 92.4 in cells
    assert client.get(f"{path}.pdf", headers=headers).content.startswith(b"%PDF")


def test_draft_from_a_sentence(api, login):
    draft = api("POST", "/rfqs/draft-from-text", login("requester"), {"text": "500 LED battens 20W for our warehouses"})
    assert draft["quantity"] == 500 and "Power 20 W" in draft["specifications"] and draft["open_questions"]
