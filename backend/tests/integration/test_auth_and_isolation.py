"""Sign-in, roles, and the wall between organizations (section 15)."""
import uuid

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.core import rate_limit
from app.core.config import Settings
from app.db.session import SessionLocal, set_scope
from app.models import Address, AppUser, CustomerOrder, Merchant, Quote, UserSession
from app.utils.tax_ids import gstin_check_character
from scripts.demo_data import DEMO_PASSWORD


def test_register_and_sign_out(client, db):
    body = {"email": "New@Example.com", "password": "a-long-password", "full_name": "New Person"}
    r = client.post("/api/v1/auth/register", json=body)
    assert r.status_code == 201 and "token" not in r.text
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie and f"max-age={10 * 3600}" in cookie
    raw = r.cookies["shopsherpa_session"]
    assert db.scalar(select(UserSession.token_hash).order_by(UserSession.created_at.desc()).limit(1)) != raw
    assert db.scalar(select(AppUser.password_hash).where(AppUser.email == "new@example.com")).startswith("$argon2id$")
    assert client.get("/api/v1/me").json()["email"] == "new@example.com"
    assert client.post("/api/v1/auth/register", json=body).status_code == 409
    client.post("/api/v1/auth/logout")
    client.cookies.set("shopsherpa_session", raw)
    assert client.get("/api/v1/me").status_code == 401  # the old cookie is worthless now


def test_five_wrong_passwords_lock_the_account(api):
    def attempt(password, expect, code=None):
        api("POST", "/auth/login", None, {"email": "consumer@shopsherpa.demo", "password": password}, expect, code)
    for _ in range(5):
        attempt("wrong", 401, "INVALID_LOGIN")
    attempt(DEMO_PASSWORD, 423, "LOGIN_LOCKED")
    api("POST", "/auth/login", None, {"email": "nobody@shopsherpa.demo", "password": "x"}, 401, "INVALID_LOGIN")


def test_requests_without_or_with_a_wrong_session(api):
    api("GET", "/orders", None, None, 401, "NOT_AUTHENTICATED")
    api("GET", "/orders", {"Cookie": "shopsherpa_session=ses_wrong"}, None, 401, "NOT_AUTHENTICATED")


def test_request_from_another_website_is_refused(api, login):
    api("POST", "/notifications/read", {**login("consumer"), "Origin": "https://evil.example"}, None, 403, "WRONG_ORIGIN")
    api("POST", "/notifications/read", {**login("consumer"), "Origin": "http://localhost:5173"}, None, 204)


def test_rate_limit(api, login, monkeypatch):
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "requests_per_minute", 5)
    buyer = login("consumer")
    rate_limit.reset()
    for _ in range(5):
        api("GET", "/me", buyer)
    api("GET", "/me", buyer, None, 429, "RATE_LIMITED")


def test_errors_never_repeat_the_password(client):
    r = client.post("/api/v1/auth/register", json={"email": "x", "password": "short-pw", "full_name": "A"})
    assert r.status_code == 422 and "short-pw" not in r.text and r.json()["error"]["fields"]
    assert client.post("/api/v1/auth/login", content=b"{", headers={"Content-Type": "application/json"}).status_code == 400


@pytest.mark.parametrize("who,method,path", [
    ("consumer", "GET", "/merchant/offers"), ("merchant", "GET", "/orders"), ("merchant", "GET", "/rfqs"),
    ("consumer", "GET", "/operations/summary"), ("approver", "GET", "/supplier/rfqs"), ("supplier1", "GET", "/operations/audit"),
    ("operator", "GET", "/agent-profiles"), ("requester", "POST", "/quotes"), ("consumer", "GET", "/feeds"),
    ("merchant", "GET", "/operations/joins"), ("consumer", "GET", "/budgets"), ("catalogue", "GET", "/merchant/bank-account"),
    ("catalogue", "POST", "/merchant/pause"), ("requester", "PUT", "/budgets"),
])
def test_wrong_role_is_refused(api, login, who, method, path):
    api(method, path, login(who), None, 403)


def test_t23_orders_and_quotes_are_private(api, login, offer, buy, make_quote):
    buyer, stranger = login("consumer"), login("consumer2")
    order_id = buy(buyer, offer("sahyadri", "SAH-C500"))
    q = make_quote(buyer, offer("sahyadri", "SAH-C500"))
    for method, path in (("GET", f"/orders/{order_id}"), ("GET", f"/quotes/{q['id']}"), ("POST", f"/quotes/{q['id']}/decline")):
        api(method, path, stranger, None, 404)
    assert api("GET", "/orders", stranger)["total"] == 0
    api("POST", f"/merchant/orders/{order_id}/accept", login("merchant2"), None, 404)  # another shop, a real order number
    assert api("GET", "/merchant/orders", login("merchant"))["total"] == 1


def test_database_hides_rows_even_from_a_careless_query(login, offer, buy, make_quote, db):
    """Row-level security: a query WITHOUT any WHERE clause returns only the caller's rows."""
    buy(login("consumer"), offer("sahyadri", "SAH-C500"))
    make_quote(login("consumer2"), offer("deccan", "SAH-C500"))
    users = {u.email.split("@")[0]: u for u in db.scalars(select(AppUser))}
    merchants = {m.org_id: m.id for m in db.scalars(select(Merchant))}

    def seen(name, model):
        with SessionLocal() as other:
            org = users[name].org_id
            set_scope(other, org, merchants.get(org))
            return len(other.scalars(select(model)).all())
    assert [seen(n, CustomerOrder) for n in ("consumer", "consumer2", "merchant", "merchant2")] == [1, 0, 1, 0]
    assert [seen(n, Quote) for n in ("consumer", "consumer2", "merchant", "merchant2")] == [1, 1, 1, 1]
    assert [seen(n, Address) for n in ("consumer", "consumer2", "merchant")] == [1, 1, 0]
    with SessionLocal() as nobody:  # no scope at all: private rows do not exist
        assert nobody.scalars(select(CustomerOrder)).all() == []


def test_audit_history_cannot_be_changed(api, login, offer, buy, db):
    buy(login("consumer"), offer("sahyadri", "SAH-C500"))
    actions = {e["action"] for e in api("GET", "/audit?page_size=100", login("consumer"))["items"]}
    assert {"quote.created", "approval.approved", "order.created", "user.signed_in"} <= actions
    assert "order.created" not in {e["action"] for e in api("GET", "/audit", login("consumer2"))["items"]}
    for statement in ("UPDATE audit_event SET action = 'x'", "DELETE FROM audit_event"):
        with pytest.raises(DBAPIError):
            db.execute(text(statement))
        db.rollback()


def test_personal_data_is_encrypted(db):
    stored = db.scalar(select(Address.text_encrypted).limit(1))
    assert "Pune" not in stored and stored.startswith("gAAAA")
    merchant = db.scalar(select(Merchant).where(Merchant.gstin_encrypted.is_not(None)))
    assert "00AAAAA" not in merchant.gstin_encrypted


def test_delete_account(api, login, offer, buy, db):
    buyer = login("consumer")
    buy(buyer, offer("sahyadri", "SAH-C500"))
    assert "orders and payments (tax records)" in api("DELETE", "/me", buyer)["kept"]
    api("GET", "/me", buyer, None, 401)
    assert db.scalar(select(AppUser).where(AppUser.email == "consumer@shopsherpa.demo")) is None
    assert api("GET", "/merchant/orders", login("merchant"))["items"][0]["buyer_name"] == "Deleted user"


def test_merchant_from_registration_to_selling(api, client, login, db):
    """Workflow A, first half (SS-M1): register, details with GST check, review, active, paused."""
    r = client.post("/api/v1/auth/register", json={
        "email": "shop@example.com", "password": "a-long-password", "full_name": "New Shop Owner", "account_type": "merchant",
        "organization_name": "Test Shop"})
    owner = {"Cookie": f"shopsherpa_session={r.cookies['shopsherpa_session']}"}
    client.cookies.clear()
    api("POST", "/merchant/coupons/new", owner, {"code": "ABC", "amount_paise": 1, "valid_until": "2030-01-01T00:00:00Z"}, 403)
    details = {"legal_name": "Test Shop LLP", "trade_name": "Test Shop", "gstin": "00BBBBB0000B1ZJ", "address": "1 Test Road",
               "city": "Pune", "pincode": "411001", "support_phone": "+91 98 7654 3210"}
    api("POST", "/merchant/details", owner, details, 422, "INVALID_GSTIN")  # the last character is wrong
    details["gstin"] = "00BBBBB0000B1Z" + gstin_check_character("00BBBBB0000B1Z")
    assert api("POST", "/merchant/details", owner, details)["status"] == "under_review"
    operator = login("operator")
    waiting = next(m for m in api("GET", "/operations/merchants", operator) if m["status"] == "under_review")
    assert "Trade name and legal name are different" in waiting["review_flags"] and waiting["gstin"] == details["gstin"]
    path = f"/operations/merchants/{waiting['id']}/status"
    api("POST", path, operator, {"status": "send_back"}, 422, "NOTE_REQUIRED")
    api("POST", path, operator, {"status": "send_back", "note": "Please add your shop licence"}, 204)
    assert api("GET", "/merchant/profile", owner)["review_note"] == "Please add your shop licence"
    api("POST", "/merchant/details", owner, details)
    api("POST", path, operator, {"status": "active"}, 204)
    assert api("GET", "/merchant/dashboard", owner)["merchant_status"] == "active"
    assert api("GET", "/notifications", owner)["items"][0]["title"].startswith("Your shop is approved")


def test_paused_shop_disappears(api, login):
    """SS-M1 AC2: only offers of active merchants are visible."""
    owner, search = login("merchant"), {"filters": {"category": "mixer_grinder", "deliver_to": "411038"}}
    names = lambda: {r["merchant_name"] for r in api("POST", "/search", None, search)["results"]}  # noqa: E731
    assert "Sahyadri Home Store" in names()
    api("POST", "/merchant/pause", owner)
    assert "Sahyadri Home Store" not in names()
    api("POST", "/merchant/resume", owner)
    assert "Sahyadri Home Store" in names()


def test_bank_account_change_waits_24_hours(api, login, one_time_code, db, merchant_id):
    """SS-M1 AC3: a settlement in three hours still goes to the old account."""
    from datetime import timedelta

    from app.services.merchant_service import settlement_account
    from app.utils.time import utcnow
    owner, path = login("merchant"), "/merchant/bank-account/change"
    body = {"account_number": "123456781111", "ifsc": "HDFC0001234", "code": "000000"}
    api("POST", path, owner, body, 422)
    api("POST", path, owner, {**body, "code": one_time_code(owner, "bank")})
    accounts = api("POST", path, owner, {**body, "account_number": "123456782222", "code": one_time_code(owner, "bank")})
    assert [(a["last_digits"], a["in_use"]) for a in accounts] == [("2222", False), ("1111", True)]
    merchant = uuid.UUID(merchant_id("sahyadri"))
    assert settlement_account(db, merchant, utcnow() + timedelta(hours=3)).last_digits == "1111"
    assert settlement_account(db, merchant, utcnow() + timedelta(hours=25)).last_digits == "2222"
    assert "bank account was changed" in api("GET", "/notifications", owner)["items"][0]["title"]


def test_owner_adds_a_catalogue_manager(api, login):
    body = {"email": "helper@example.com", "password": "a-long-password", "full_name": "Helper", "role": "catalogue_manager"}
    api("POST", "/auth/colleagues", login("merchant"), body, 201)
    api("POST", "/auth/colleagues", login("merchant"), {**body, "email": "h2@example.com", "role": "approver"}, 422, "ROLE_NOT_ALLOWED")
    api("POST", "/auth/colleagues", login("catalogue"), {**body, "email": "h3@example.com"}, 403)


def test_production_refuses_development_secrets():
    with pytest.raises(ValueError):
        Settings(environment="production", _env_file=None)
    with pytest.raises(ValueError, match="PARTNER"):
        Settings(environment="production", secret_key="x" * 40, _env_file=None)
