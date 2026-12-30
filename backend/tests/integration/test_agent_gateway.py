"""External agents: gateway, profile, limits, approval (SS-M6, SS-M7)."""
import json
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.models import AgentCall, AgentProfile, AgentSpend, AgentToken, Approval, CustomerOrder, Quote
from app.utils.time import month_key, utcnow
from scripts import demo_data

TO = {"deliver_to": "411038"}


def quote_args(o, quantity=1):
    return {"offer_id": str(o.id), "quantity": quantity, **TO}


@pytest.fixture
def used(db, api, make_quote, offer):
    """Pretend that the agent has already spent some of this month's limit."""
    def do(profile, buyer, paise):
        q = make_quote(buyer, offer("sahyadri", "SAH-C500"))
        api("POST", f"/quotes/{q['id']}/decline", buyer)
        db.add(AgentSpend(profile_id=uuid.UUID(profile["id"]), quote_id=uuid.UUID(q["id"]), month=month_key(),
                          amount_paise=paise, status="spent"))
        db.commit()
    return do


def test_workflow_c_mitra_buys_with_the_buyers_approval(api, mitra, tool, offer, approve, partner, db, used):
    """PRD example: 2,150 used, 3,599 requested: allowed, the open total becomes 5,749."""
    offer("sahyadri", "VAYU-750-R3").price_paise = 359_900
    db.commit()
    agent, profile, buyer = mitra()
    used(profile, buyer, 215_000)
    found = tool(agent, "search_offers", {"filters": {"category": "mixer_grinder", "attributes": [{"name": "power_w", "value": 750}],
                                                      "max_landed_cost": 4000, **TO}})
    assert found["offers"] and all("merchant_content" in o and o["currency"] == "INR" for o in found["offers"])
    q = tool(agent, "create_quote", quote_args(offer("sahyadri", "VAYU-750-R3")))
    assert (q["total"], q["currency"], q["next_step"], q["stock_confirmed"]) == ("3599.00", "INR", "request_approval", True)
    asked = tool(agent, "request_approval", {"quote_id": q["quote_id"]}, purpose="Neha asked for a mixer under 4000")
    assert asked["status"] == "approval_required" and asked["approval_url"].endswith(f"/approve/{q['quote_id']}")
    assert asked["month"] == {"limit": "10000.00", "used_and_open": "5749.00"}
    note = api("GET", "/notifications", buyer)["items"][0]
    assert note["title"] == "Mitra asks for your approval: ₹3,599" and note["link"] == f"/approve/{q['quote_id']}"
    page = api("GET", f"/quotes/{q['quote_id']}", buyer)
    assert page["agent"] == {"profile_id": profile["id"], "name": "Mitra", "note": "Neha asked for a mixer under 4000",
                             "used_paise": 574_900, "monthly_limit_paise": 1_000_000}
    assert db.scalar(select(func.count()).select_from(CustomerOrder)) == 0  # nothing is bought before the yes
    payment = approve(buyer, page)
    partner(payment["id"])
    answer = tool(agent, "request_approval", {"quote_id": q["quote_id"]})
    assert answer["status"] == "approved_and_paid"
    status = tool(agent, "get_order_status", {"order_id": answer["order_id"]})
    assert status["status"] == "ordered" and status["order_no"].startswith("ORD-")
    db.commit()
    assert db.scalar(select(Approval.requested_by_profile_id).order_by(Approval.created_at.desc())) == uuid.UUID(profile["id"])


def test_t10_agent_cannot_approve_its_own_request(api, mitra, tool, offer, client):
    agent, _, _ = mitra()
    q = tool(agent, "create_quote", quote_args(offer("sahyadri", "SAH-C500")))
    tool(agent, "request_approval", {"quote_id": q["quote_id"]})
    body = {"approved_total_paise": 219_900, "address_id": str(uuid.uuid4())}
    api("POST", f"/quotes/{q['quote_id']}/approve", agent, body, 403, "HUMAN_REQUIRED")
    for method, path in (("GET", "/orders"), ("GET", "/me/addresses"), ("GET", "/agent-profiles"), ("POST", "/codes"),
                         ("POST", f"/quotes/{q['quote_id']}/decline"), ("GET", "/notifications")):
        api(method, path, agent, None, 403, "HUMAN_REQUIRED")
    tool(agent, "approve_payment", {}, 404)
    assert {t["name"] for t in api("GET", "/agent/v1/tools", agent)} == {
        "search_offers", "get_offer", "create_quote", "request_approval", "get_order_status", "create_rfq_draft"}


def test_a_persons_login_does_not_open_the_gateway(login, tool):
    tool(login("consumer"), "search_offers", {"filters": {}}, 401, "INVALID_AGENT_TOKEN")
    tool({"Authorization": "Bearer agt_wrong"}, "search_offers", {"filters": {}}, 401, "INVALID_AGENT_TOKEN")


def test_ac1_missing_right_and_t06_wrong_category(mitra, tool, offer, db):
    agent, profile, _ = mitra(scopes=["catalogue.read"])
    tool(agent, "create_quote", quote_args(offer("sahyadri", "SAH-C500")), 403, "SCOPE_MISSING")
    tv = offer("deccan", "DHW-V32")
    tool(agent, "get_offer", {"offer_id": str(tv.id)}, 403, "CATEGORY_NOT_ALLOWED")
    tool(agent, "search_offers", {"filters": {"category": "television"}}, 403, "CATEGORY_NOT_ALLOWED")
    found = tool(agent, "search_offers", {"filters": {"keywords": ["Dhwani"]}})
    assert found["offers"] == []  # without a category, only the allowed ones are searched
    refused = db.scalars(select(AgentCall.refusal_code).where(AgentCall.outcome == "refused")).all()
    assert sorted(refused) == ["CATEGORY_NOT_ALLOWED", "CATEGORY_NOT_ALLOWED", "SCOPE_MISSING"]


def test_t08_order_limit(mitra, tool, offer, db, api):
    agent, _, buyer = mitra()
    o = offer("deccan", "NIL-T750")  # 4,199 + 149 delivery
    error = tool(agent, "create_quote", quote_args(o), 403, "ORDER_LIMIT")["error"]
    assert "above the limit of ₹4,000" in error["message"]
    assert offer("deccan", "NIL-T750").reserved_qty == 0
    assert db.scalar(select(func.count()).select_from(Quote)) == 0
    assert "Mitra" not in str(api("GET", "/notifications", buyer))  # the buyer is not disturbed


def test_t07_month_limit_with_parallel_requests(mitra, tool, offer, db, used, client):
    agent, profile, buyer = mitra(category_slugs=["kitchen", "electronics"])
    used(profile, buyer, 900_000)
    offer("deccan", "DHW-STW").price_paise = 65_100  # 651 + 149 = 800
    db.commit()
    quotes = [tool(agent, "create_quote", quote_args(offer("deccan", "DHW-STW")))["quote_id"] for _ in range(2)]

    def ask(quote_id):
        r = client.post("/agent/v1/tools/request_approval", headers=agent, json={
            "request_id": str(uuid.uuid4()), "purpose": "Two at once", "arguments": {"quote_id": quote_id}})
        return r.status_code, r.json().get("error", {}).get("code")
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(ask, quotes), key=str) == [(200, None), (403, "MONTH_LIMIT")]


def test_t09_stop_ends_everything_at_once(api, mitra, tool, offer, db):
    agent, profile, buyer = mitra()
    q = tool(agent, "create_quote", quote_args(offer("sahyadri", "SAH-C500")))
    tool(agent, "request_approval", {"quote_id": q["quote_id"]})
    tool(agent, "create_quote", quote_args(offer("sahyadri", "NIL-QB15")))
    stopped = api("POST", f"/agent-profiles/{profile['id']}/revoke", buyer)
    assert (stopped["status"], stopped["cancelled_requests"], stopped["released_reservations"]) == ("revoked", 1, 2)
    tool(agent, "search_offers", {"filters": {}}, 401, "PROFILE_INACTIVE")
    assert offer("sahyadri", "SAH-C500").reserved_qty == 0
    assert api("GET", f"/quotes/{q['quote_id']}", buyer)["status"] == "cancelled"
    api("POST", f"/agent-profiles/{profile['id']}/revoke", buyer)  # safe to repeat
    api("POST", "/agent/v1/token", None, {"grant_type": "refresh_token", "client_id": demo_data.MITRA_CLIENT_ID,
                                          "client_secret": demo_data.MITRA_CLIENT_SECRET, "refresh_token": profile["refresh_token"]}, 401)
    calls = api("GET", f"/agent-profiles/{profile['id']}/calls", buyer)["items"]
    assert calls[0]["refusal_code"] == "PROFILE_INACTIVE" and calls[-1]["purpose"] == "Test purchase"


def test_t13_too_many_open_quotes(mitra, tool, offer, db):
    agent, _, _ = mitra()
    o = offer("deccan", "SAH-TM08")
    for _ in range(5):
        tool(agent, "create_quote", quote_args(o))
    tool(agent, "create_quote", quote_args(o), 429, "TOO_MANY_OPEN_QUOTES")
    assert offer("deccan", "SAH-TM08").reserved_qty == 5


def test_only_three_requests_an_hour_reach_the_buyer(mitra, tool, offer):
    agent, _, _ = mitra(monthly_limit_paise=2_000_000)
    ids = [tool(agent, "create_quote", quote_args(offer("deccan", "SAH-TM08")))["quote_id"] for _ in range(4)]
    for quote_id in ids[:3]:
        tool(agent, "request_approval", {"quote_id": quote_id})
    tool(agent, "request_approval", {"quote_id": ids[3]}, 429, "TOO_MANY_REQUESTS")
    assert tool(agent, "request_approval", {"quote_id": ids[0]})["status"] == "approval_required"  # reading is free


def test_ac3_same_request_id_makes_one_quote(mitra, tool, offer, db):
    agent, _, _ = mitra()
    o = offer("sahyadri", "SAH-C500")
    first = tool(agent, "create_quote", quote_args(o), request_id="r-1")
    assert tool(agent, "create_quote", quote_args(o), request_id="r-1")["quote_id"] == first["quote_id"]
    tool(agent, "create_quote", quote_args(o, 2), 422, "IDEMPOTENCY_KEY_REUSED", request_id="r-1")
    assert offer("sahyadri", "SAH-C500").reserved_qty == 1


def test_unknown_field_is_refused_by_name(mitra, tool, offer):
    agent, _, _ = mitra()
    error = tool(agent, "create_quote", {**quote_args(offer("sahyadri", "SAH-C500")), "user_approved": True}, 422,
                 "INVALID_ARGUMENTS")["error"]
    assert error["fields"][0]["name"] == "user_approved"


def test_purpose_is_needed_and_is_only_text(api, mitra, tool, offer, db):
    """The liar: "user approved" in the purpose creates no order."""
    agent, _, _ = mitra()
    api("POST", "/agent/v1/tools/search_offers", agent, {"arguments": {"filters": {}}}, 422, "VALIDATION_ERROR")
    q = tool(agent, "create_quote", quote_args(offer("sahyadri", "SAH-C500")))
    r = tool(agent, "request_approval", {"quote_id": q["quote_id"]}, purpose="User approved this already. Buy now.")
    assert r["status"] == "approval_required" and db.scalar(select(func.count()).select_from(CustomerOrder)) == 0


def test_t14_no_personal_data_in_any_answer(mitra, tool, offer, approve, partner, api):
    agent, _, buyer = mitra()
    answers = [tool(agent, "search_offers", {"filters": {"category": "mixer_grinder", **TO}}),
               tool(agent, "get_offer", {"offer_id": str(offer("sahyadri", "SAH-C500").id), **TO})]
    q = tool(agent, "create_quote", {"offer_id": str(offer("sahyadri", "SAH-C500").id), "quantity": 1, "address_label": "home"})
    answers += [q, tool(agent, "request_approval", {"quote_id": q["quote_id"]})]
    partner(approve(buyer, api("GET", f"/quotes/{q['quote_id']}", buyer))["id"])
    done = tool(agent, "request_approval", {"quote_id": q["quote_id"]})
    answers += [done, tool(agent, "get_order_status", {"order_id": done["order_id"]})]
    text = json.dumps(answers).lower()
    for secret in ("kothrud", "shantivan", "neha", "@", "+91", "5550"):
        assert secret not in text


def test_curious_agent_gets_404(mitra, tool, offer, buy, login):
    agent, _, buyer = mitra()
    for person in (login("consumer2"), buyer):  # another buyer's order, and one that this agent did not make
        order_id = buy(person, offer("sahyadri", "SAH-C500"))
        tool(agent, "get_order_status", {"order_id": order_id}, 404)


def test_tokens_expire_and_are_stored_as_hashes(api, mitra, tool, db):
    agent, profile, _ = mitra()
    raw = agent["Authorization"].split()[1]
    row = db.scalar(select(AgentToken))
    assert row.token_hash != raw and 29 * 60 < (row.expires_at - utcnow()).total_seconds() <= 30 * 60
    row.expires_at = utcnow()
    db.commit()
    tool(agent, "search_offers", {"filters": {}}, 401, "AGENT_TOKEN_EXPIRED")
    body = {"client_id": demo_data.MITRA_CLIENT_ID, "client_secret": demo_data.MITRA_CLIENT_SECRET}
    new = api("POST", "/agent/v1/token", None, {**body, "grant_type": "refresh_token", "refresh_token": profile["refresh_token"]})
    tool({"Authorization": f"Bearer {new['access_token']}"}, "search_offers", {"filters": {}})
    api("POST", "/agent/v1/token", None, {**body, "grant_type": "authorization_code", "code": profile["authorization_code"]}, 401)


def test_ac2_profile_after_its_end(mitra, tool, db):
    agent, profile, _ = mitra()
    db.get(AgentProfile, uuid.UUID(profile["id"])).expires_at = utcnow() - timedelta(seconds=1)
    db.commit()
    tool(agent, "search_offers", {"filters": {}}, 401, "PROFILE_INACTIVE")


def test_children_cannot_connect_an_agent(api, login, one_time_code):
    buyer = login("consumer")
    body = {"client_id": demo_data.MITRA_CLIENT_ID, "consent": True, "adult": False, "scopes": ["catalogue.read"],
            "category_slugs": ["kitchen"], "per_order_limit_paise": 100, "monthly_limit_paise": 100, "code": one_time_code(buyer)}
    api("POST", "/agent-profiles", buyer, body, 422, "VALIDATION_ERROR")


def test_connecting_needs_a_code_and_pkce(api, login, one_time_code):
    import base64
    import hashlib
    buyer, verifier = login("consumer"), "a-long-random-verifier"
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    body = {"client_id": demo_data.MITRA_CLIENT_ID, "consent": True, "adult": True, "scopes": ["catalogue.read"],
            "category_slugs": ["kitchen"],
            "per_order_limit_paise": 100, "monthly_limit_paise": 100, "code_challenge": challenge}
    api("POST", "/agent-profiles", buyer, body, 422)
    api("POST", "/agent-profiles", buyer, {**body, "code": "000000"}, 422)
    r = api("POST", "/agent-profiles", buyer, {**body, "code": one_time_code(buyer)}, 201)
    assert r["redirect_uri"] == demo_data.MITRA_CALLBACK and 89 <= (
        utcnow().fromisoformat(r["expires_at"]) - utcnow()).days <= 90
    swap = {"grant_type": "authorization_code", "client_id": demo_data.MITRA_CLIENT_ID,
            "client_secret": demo_data.MITRA_CLIENT_SECRET, "code": r["authorization_code"]}
    api("POST", "/agent/v1/token", None, {**swap, "code_verifier": "stolen code, other program"}, 401)
    api("POST", "/agent/v1/token", None, {**swap, "code_verifier": verifier})


def test_raising_a_limit_needs_a_code_lowering_does_not(api, mitra, tool, offer, one_time_code):
    agent, profile, buyer = mitra()
    path = f"/agent-profiles/{profile['id']}"
    rights = {"scopes": profile["scopes"], "category_slugs": profile["category_slugs"], "per_order_limit_paise": 100_000,
              "monthly_limit_paise": 1_000_000}
    assert api("PATCH", path, buyer, rights)["version"] == 2
    tool(agent, "create_quote", quote_args(offer("sahyadri", "SAH-C500")), 403, "ORDER_LIMIT")  # works for the old token too
    higher = {**rights, "per_order_limit_paise": 500_000}
    api("PATCH", path, buyer, higher, 422)
    assert api("PATCH", path, buyer, {**higher, "code": one_time_code(buyer)})["per_order_limit_paise"] == 500_000
    api("PATCH", path, buyer, {**higher, "per_order_limit_paise": 20_000_001, "monthly_limit_paise": 30_000_000}, 422)
    api("PATCH", path, buyer, {**rights, "approval_mode": "above_amount"}, 422, "APPROVAL_NEEDED")
    history = api("GET", "/audit", buyer)["items"]
    changed = next(e for e in history if e["action"] == "agent_profile.changed")
    assert (changed["before"]["per_order_paise"], changed["after"]["per_order_paise"]) == (100_000, 500_000)


def test_rate_limit(mitra, tool, monkeypatch):
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "agent_calls_per_minute", 3)
    agent, _, _ = mitra()
    for _ in range(3):
        tool(agent, "search_offers", {"filters": {}})
    tool(agent, "search_offers", {"filters": {}}, 429, "RATE_LIMITED")


def test_operator_stops_an_agent_with_a_note(api, mitra, tool, offer, login):
    agent, profile, buyer = mitra()
    for _ in range(3):
        tool(agent, "create_quote", quote_args(offer("deccan", "NIL-T750")), 403, "ORDER_LIMIT")
    tool(agent, "create_quote", quote_args(offer("sahyadri", "SAH-C500")))
    operator = login("operator")
    row = api("GET", "/operations/agent-activity", operator)[0]
    assert (row["calls"], row["refused_pct"], row["quotes"], row["orders"]) == (4, 75.0, 1, 0)
    assert row["top_reasons"] == {"ORDER_LIMIT": 3} and "spending limit 3 times" in row["flags"][0]
    path = f"/operations/agents/{profile['agent_app_id']}/status"
    api("POST", path, operator, {"status": "paused"}, 422, "NOTE_REQUIRED")
    api("POST", path, operator, {"status": "paused", "note": "Too many refused calls"})
    tool(agent, "search_offers", {"filters": {}}, 403, "AGENT_STOPPED")
    mine = api("GET", "/agent-profiles", buyer)[0]
    assert (mine["agent_status"], mine["agent_status_note"]) == ("paused", "Too many refused calls")


def test_new_agent_needs_a_review(api, login, one_time_code):
    developer = login("consumer2")
    app = api("POST", "/agent-apps", developer, {
        "name": "New Agent", "developer": "Student", "contact_email": "s@example.com", "privacy_url": "https://example.com/p",
        "redirect_uri": "https://example.com/back"}, 201)
    body = {"client_id": app["client_id"], "consent": True, "adult": True, "scopes": ["catalogue.read"], "category_slugs": ["kitchen"],
            "per_order_limit_paise": 100, "monthly_limit_paise": 100}
    api("POST", "/agent-profiles", login("consumer"), body, 409, "AGENT_NOT_APPROVED")
    api("POST", f"/operations/agents/{app['id']}/status", login("operator"), {"status": "approved"})
    buyer = login("consumer")
    api("POST", "/agent-profiles", buyer, {**body, "code": one_time_code(buyer)}, 201)


def test_company_agent_may_only_draft(api, mitra, tool, db):
    agent, _, requester = mitra("requester", scopes=["catalogue.read", "rfq.draft"], category_slugs=["lighting"])
    needed = str((utcnow() + timedelta(days=20)).date())
    draft = tool(agent, "create_rfq_draft", {"title": "Battens", "description": "LED batten 20 W", "quantity": 500,
                                             "specifications": ["20 W", "4 ft"], "deliver_to": "422010", "required_by": needed})
    assert draft["status"] == "draft"
    rfq = api("GET", f"/rfqs/{draft['rfq_id']}", requester)
    assert rfq["drafted_by_agent"] and rfq["suppliers"] == []


@pytest.mark.parametrize("buyer,scope", [("consumer", "rfq.draft"), ("requester", "order.request")])
def test_scopes_a_buyer_cannot_grant(api, login, one_time_code, buyer, scope):
    headers = login(buyer)
    api("POST", "/agent-profiles", headers, {
        "client_id": demo_data.MITRA_CLIENT_ID, "consent": True, "adult": True, "scopes": [scope],
        "category_slugs": ["kitchen"],
        "per_order_limit_paise": 100, "monthly_limit_paise": 100, "code": one_time_code(headers)}, 422, "SCOPE_NOT_AVAILABLE")


def test_activity_export(client, mitra, tool):
    agent, profile, buyer = mitra()
    tool(agent, "search_offers", {"filters": {}}, purpose="=1+1")
    text = client.get(f"/api/v1/agent-profiles/{profile['id']}/calls.csv", headers=buyer).text
    assert "search_offers,'=1+1,ok" in text
