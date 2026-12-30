"""Tests use a REAL PostgreSQL database, because locking and constraints are part of what is tested.

The database name must end in _test. It is emptied before every integration test.
"""
import os
import uuid

TEST_URL = os.getenv("TEST_DATABASE_URL", "postgresql+psycopg://shopsherpa:shopsherpa@localhost:5432/shopsherpa_test")
if not TEST_URL.rsplit("/", 1)[-1].split("?")[0].endswith("_test"):
    raise SystemExit("TEST_DATABASE_URL must point to a database whose name ends in _test")
os.environ.update(DATABASE_URL=TEST_URL, ENVIRONMENT="test", LLM_API_KEY="", LLM_MODEL="", REQUESTS_PER_MINUTE="100000",
                  AI_REQUESTS_PER_MINUTE="100000")

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, make_url, select, text  # noqa: E402

from app.core import rate_limit  # noqa: E402
from app.db.session import SessionLocal, set_scope  # noqa: E402
from app.integrations.payment import get_payment_provider  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Merchant, Offer, PaymentIntent, Variant  # noqa: E402
from scripts import demo_data, seed  # noqa: E402


@pytest.fixture(scope="session")
def database():
    """Create the test database if it is missing, then bring its tables up to date."""
    url = make_url(TEST_URL)
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        if not connection.scalar(text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": url.database}):
            connection.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture
def db(database, tmp_path, monkeypatch):
    """A session that may see everything, to check results. The application itself never works like this."""
    from app.integrations.storage import get_storage
    monkeypatch.setattr(get_storage(), "root", tmp_path.resolve())
    rate_limit.reset()
    with SessionLocal() as session:
        set_scope(session, system=True)
        seed.reset(session)
        seed.create_all(session)
        session.commit()
        yield session


@pytest.fixture
def client(db):
    with TestClient(app) as c:
        yield c


@pytest.fixture
def login(client):
    """login('consumer') returns the Cookie header of a demo user."""
    def do(name: str) -> dict[str, str]:
        r = client.post("/api/v1/auth/login", json={"email": f"{name}@shopsherpa.demo", "password": demo_data.DEMO_PASSWORD})
        assert r.status_code == 200, r.text
        cookie = {"Cookie": f"shopsherpa_session={r.cookies['shopsherpa_session']}"}
        client.cookies.clear()  # several people use this one client
        return cookie
    return do


@pytest.fixture
def api(client):
    """api('POST', '/quotes', headers, {...}, 201) checks the status and returns the JSON."""
    def do(method: str, path: str, headers: dict | None = None, body=None, expect: int = 200, code: str | None = None,
           key: str | None = None):
        headers = {**(headers or {}), **({"Idempotency-Key": key} if key else {})}
        url = path if path.startswith("/agent/v1") else f"/api/v1{path}"
        r = client.request(method, url, headers=headers, json=body)
        assert r.status_code == expect, f"{method} {path}: {r.status_code} {r.text}"
        data = r.json() if r.content else None
        if code:
            assert data["error"]["code"] == code, data
        return data
    return do


@pytest.fixture
def offer(db):
    """offer('sahyadri', 'VAYU-750-R3') loads a seeded offer as it is now."""
    def find(merchant: str, sku: str) -> Offer:
        db.commit()  # see what other sessions have saved
        return db.scalar(select(Offer).join(Offer.merchant).join(Offer.variant).where(
            Merchant.display_name == demo_data.MERCHANTS[merchant][0], Variant.sku == sku)
            .execution_options(populate_existing=True))
    return find


@pytest.fixture
def merchant_id(db):
    return lambda key: str(db.scalar(select(Merchant.id).where(Merchant.display_name == demo_data.MERCHANTS[key][0])))


@pytest.fixture
def make_quote(api):
    def do(headers, offer_row, quantity=1, pincode="411038", expect=201, code=None, **more):
        return api("POST", "/quotes", headers, {"items": [{"offer_id": str(offer_row.id), "quantity": quantity}],
                                                "deliver_to": pincode, **more}, expect, code, key=str(uuid.uuid4()))
    return do


@pytest.fixture
def approve(api):
    """The buyer presses "Approve and pay". Returns the payment."""
    def do(headers, q, expect=201, code=None, key=None, **changes):
        address = api("GET", "/me/addresses", headers)[0]["id"]
        body = {"approved_total_paise": q["total_paise"], "address_id": address, "payment_method": "upi", **changes}
        return api("POST", f"/quotes/{q['id']}/approve", headers, body, expect, code, key=key or str(uuid.uuid4()))
    return do


@pytest.fixture
def partner(client, db):
    """The payment partner sends a signed message to our public address."""
    def do(payment_id, status="paid", amount=None, event_id=None, signature=None):
        db.commit()
        intent = db.get(PaymentIntent, uuid.UUID(payment_id))
        body, timestamp, good = get_payment_provider().make_message(
            intent.provider_ref, status, intent.amount_paise if amount is None else amount, event_id)
        return client.post("/api/v1/integrations/payment-events", content=body, headers={
            "X-Timestamp": timestamp, "X-Signature": signature or good, "Content-Type": "application/json"})
    return do


@pytest.fixture
def buy(api, make_quote, approve, partner):
    """Quote, approve and pay. Returns the order id."""
    def do(headers, offer_row, quantity=1, **more):
        payment = approve(headers, make_quote(headers, offer_row, quantity, **more))
        assert partner(payment["id"]).status_code == 200
        return api("GET", f"/payments/{payment['id']}", headers)["order_id"]
    return do


@pytest.fixture
def one_time_code(api):
    return lambda headers, purpose="agent": api("POST", "/codes", headers, {"purpose": purpose})["simulated_sms"][:6]


BUYER_SCOPES = ["catalogue.read", "quote.create", "order.request", "order.read_own"]


@pytest.fixture
def mitra(api, login, one_time_code):
    """Connect Mitra for a buyer, like the consent page and the agent do. Returns (agent header, profile, buyer header)."""
    def do(buyer="consumer", **changes):
        headers = login(buyer)
        body = {"client_id": demo_data.MITRA_CLIENT_ID, "consent": True, "adult": True, "scopes": BUYER_SCOPES,
                "category_slugs": ["kitchen", "home"], "per_order_limit_paise": 400_000, "monthly_limit_paise": 1_000_000,
                "code": one_time_code(headers), **changes}
        profile = api("POST", "/agent-profiles", headers, body, 201)
        token = api("POST", "/agent/v1/token", None, {
            "grant_type": "authorization_code", "client_id": demo_data.MITRA_CLIENT_ID,
            "client_secret": demo_data.MITRA_CLIENT_SECRET, "code": profile["authorization_code"]})
        return {"Authorization": f"Bearer {token['access_token']}"}, {**profile, **token}, headers
    return do


@pytest.fixture
def tool(api):
    """tool(agent, 'create_quote', {...}) calls the Agent Gateway."""
    def do(agent, name, arguments, expect=200, code=None, request_id=None, purpose="Test purchase"):
        return api("POST", f"/agent/v1/tools/{name}", agent, {
            "request_id": request_id or str(uuid.uuid4()), "purpose": purpose, "arguments": arguments}, expect, code)
    return do
