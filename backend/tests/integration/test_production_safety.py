"""Production refuses public secrets, demo accounts, and everything that was created in a local database."""
import json
import re
import time
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.core.config import DEV_SECRET, Settings, get_settings
from app.core.crypto import sign
from app.core.security import hash_password, hash_token
from app.main import app
from app.models import AgentApp, AgentProfile, AgentToken, AppUser, Merchant, Organization, UserSession
from app.utils.time import utcnow
from scripts import demo_data, seed

GOOD = {"environment": "production", "secret_key": "k" * 40, "partner_webhook_secret": "w" * 40}
PERSON = {"email": "real@example.com", "password": "a-long-password", "full_name": "Real Person"}


@pytest.fixture
def move_to_production(monkeypatch, db):
    """The same database is now used by a production server, as after copying it."""
    def do():
        db.commit()
        monkeypatch.setattr(get_settings(), "environment", "production")
    return do


def cookie(raw):
    return {"Cookie": f"shopsherpa_session={raw}"}


def swap(api, secret, client_id, expect=401, **what):
    code = None if expect == 200 else "INVALID_AGENT_CREDENTIALS"
    return api("POST", "/agent/v1/token", None, {"client_id": client_id, "client_secret": secret, **what}, expect, code)


# ---- Settings ----
def test_good_production_and_local_settings_start():
    assert Settings(_env_file=None, **GOOD).is_production
    for word in ("local", "test"):
        assert not Settings(_env_file=None, environment=word).is_production


@pytest.mark.parametrize("changes, message", [
    ({"secret_key": ""}, "SECRET_KEY"), ({"secret_key": DEV_SECRET}, "SECRET_KEY"), ({"secret_key": " " * 40}, "SECRET_KEY"),
    ({"partner_webhook_secret": ""}, "PARTNER_WEBHOOK_SECRET"), ({"partner_webhook_secret": " " * 40}, "PARTNER_WEBHOOK_SECRET"),
    ({"partner_webhook_secret": "short"}, "PARTNER_WEBHOOK_SECRET"),
    ({"partner_webhook_secret": "local-partner-secret-change-me"}, "PARTNER_WEBHOOK_SECRET"),
    ({"allow_demo_data": True}, "ALLOW_DEMO_DATA"),
])
def test_unsafe_production_settings_do_not_start(changes, message):
    with pytest.raises(ValueError, match=message):
        Settings(_env_file=None, **{**GOOD, **changes})


@pytest.mark.parametrize("word", ["Production", "PRODUCTION", "prod", ""])
def test_a_misspelled_environment_does_not_start(word):
    with pytest.raises(ValueError, match="environment"):
        Settings(_env_file=None, environment=word)


def test_seed_refuses_production(monkeypatch):
    monkeypatch.setattr(get_settings(), "environment", "production")
    monkeypatch.setattr("sys.argv", ["seed"])
    with pytest.raises(SystemExit, match="Refusing"):
        seed.main()


# ---- People ----
def test_no_seeded_account_can_sign_in(client, move_to_production):
    move_to_production()
    for name, *_ in demo_data.USERS:
        r = client.post("/api/v1/auth/login", json={"email": f"{name}@shopsherpa.demo", "password": demo_data.DEMO_PASSWORD})
        assert r.status_code == 401 and r.json()["error"]["code"] == "INVALID_LOGIN", name


@pytest.mark.parametrize("remove", ["password", "flag", "email"])
def test_a_changed_demo_account_stays_blocked(client, db, move_to_production, remove):
    """Another password does not help, and one of the two marks (demo organization, demo e-mail) is enough."""
    user = db.scalar(select(AppUser).where(AppUser.email == "operator@shopsherpa.demo"))
    user.password_hash = hash_password("my-own-password")
    if remove == "flag":
        db.get(Organization, user.org_id).is_demo = False
    if remove == "email":
        user.email = "other@example.com"
    move_to_production()
    r = client.post("/api/v1/auth/login", json={"email": user.email, "password": "my-own-password"})
    assert r.status_code == 401


def test_an_open_demo_session_ends(api, login, db, move_to_production):
    old = login("operator")
    api("GET", "/me", old)
    move_to_production()
    api("GET", "/me", old, None, 401)
    # Even a session that fits this server's key does not help a demo account.
    user = db.scalar(select(AppUser).where(AppUser.email == "operator@shopsherpa.demo"))
    db.add(UserSession(user_id=user.id, token_hash=hash_token("fits"), expires_at=utcnow() + timedelta(hours=1)))
    db.commit()
    api("GET", "/me", cookie("fits"), None, 401)


@pytest.mark.parametrize("name", ["consumer", "merchant", "catalogue", "supplier1", "requester", "approver", "operator"])
def test_a_demo_session_opens_no_protected_address(client, db, move_to_production, name):
    """Every address of the API: with a demo session, the answer is the same as for a visitor without one."""
    user = db.scalar(select(AppUser).where(AppUser.email == f"{name}@shopsherpa.demo"))
    move_to_production()
    db.add(UserSession(user_id=user.id, token_hash=hash_token("fits"), expires_at=utcnow() + timedelta(hours=1)))
    db.commit()
    protected = 0
    for path, methods in app.openapi()["paths"].items():
        if path.endswith("/auth/logout"):
            continue  # it would end the session and hide a mistake
        address = re.sub(r"{[^}]+}", str(uuid.uuid4()), path)
        for method in methods:
            body = None if method == "get" else {}
            visitor = client.request(method, address, json=body)
            demo = client.request(method, address, json=body, headers=cookie("fits"))
            assert demo.status_code == visitor.status_code, f"{method} {path}: {demo.status_code}, visitor {visitor.status_code}"
            protected += visitor.status_code == 401 and visitor.json()["error"]["code"] == "NOT_AUTHENTICATED"
    assert protected > 100


def test_a_real_account_still_works(client, api, move_to_production):
    client.post("/api/v1/auth/register", json=PERSON)
    local = cookie(client.cookies["shopsherpa_session"])
    client.cookies.clear()
    move_to_production()
    api("GET", "/me", local, None, 401)  # the local session has ended
    r = client.post("/api/v1/auth/login", json={"email": PERSON["email"], "password": PERSON["password"]})
    assert r.status_code == 200 and "secure" in r.headers["set-cookie"].lower()
    raw = r.headers["set-cookie"].split("=", 1)[1].split(";")[0]
    assert api("GET", "/me", cookie(raw))["email"] == PERSON["email"]


# ---- Agents ----
def test_old_mitra_tokens_and_secret_are_refused(api, mitra, tool, login, one_time_code, move_to_production):
    agent, profile, _ = mitra()
    buyer = login("consumer2")
    waiting = api("POST", "/agent-profiles", buyer, {
        "client_id": "mitra-demo", "consent": True, "adult": True, "scopes": ["catalogue.read"], "category_slugs": ["kitchen"],
        "per_order_limit_paise": 100, "monthly_limit_paise": 100, "code": one_time_code(buyer)}, 201)
    tool(agent, "search_offers", {"filters": {}})
    move_to_production()
    tool(agent, "search_offers", {"filters": {}}, 401, "INVALID_AGENT_TOKEN")
    api("GET", "/agent/v1/tools", agent, None, 401)
    secret = demo_data.MITRA_CLIENT_SECRET
    swap(api, secret, "mitra-demo", grant_type="refresh_token", refresh_token=profile["refresh_token"])
    swap(api, secret, "mitra-demo", grant_type="authorization_code", code=waiting["authorization_code"])


def test_agents_from_the_local_database_must_register_again(client, api, db, login, one_time_code, tool, move_to_production):
    """A real buyer and an approved agent with its own random secret: the old access ends, a new registration works."""
    client.post("/api/v1/auth/register", json=PERSON)
    me = cookie(client.cookies["shopsherpa_session"])
    client.cookies.clear()

    def connect(name, headers):
        app = api("POST", "/agent-apps", headers, {"name": name, "developer": "Dev", "contact_email": "dev@example.com",
                  "privacy_url": "https://example.com/p", "redirect_uri": "https://example.com/cb"}, 201)
        db.scalar(select(AgentApp).where(AgentApp.client_id == app["client_id"])).status = "approved"
        db.commit()
        p = api("POST", "/agent-profiles", headers, {
            "client_id": app["client_id"], "consent": True, "adult": True, "scopes": ["catalogue.read"], "category_slugs": ["kitchen"],
            "per_order_limit_paise": 100, "monthly_limit_paise": 100, "code": one_time_code(headers)}, 201)
        t = swap(api, app["client_secret"], app["client_id"], 200, grant_type="authorization_code", code=p["authorization_code"])
        return app, t, {"Authorization": f"Bearer {t['access_token']}"}

    app, tokens, agent = connect("Old agent", me)
    tool(agent, "search_offers", {"filters": {}})
    move_to_production()
    tool(agent, "search_offers", {"filters": {}}, 401, "INVALID_AGENT_TOKEN")
    swap(api, app["client_secret"], app["client_id"], grant_type="refresh_token", refresh_token=tokens["refresh_token"])
    r = client.post("/api/v1/auth/login", json={"email": PERSON["email"], "password": PERSON["password"]})
    client.cookies.clear()
    _, _, new = connect("New agent", cookie(r.headers["set-cookie"].split("=", 1)[1].split(";")[0]))
    tool(new, "search_offers", {"filters": {}})


def test_an_agent_cannot_act_for_a_demo_buyer(api, mitra, tool, db, move_to_production):
    _, profile, _ = mitra()
    move_to_production()
    row = db.get(AgentProfile, uuid.UUID(profile["id"]))
    db.add(AgentToken(profile_id=row.id, token_hash=hash_token("fits"), expires_at=utcnow() + timedelta(minutes=5)))
    db.commit()
    agent = {"Authorization": "Bearer fits"}
    tool(agent, "search_offers", {"filters": {}}, 401, "PROFILE_INACTIVE")
    api("GET", "/agent/v1/tools", agent, None, 401, "PROFILE_INACTIVE")


# ---- Signed messages ----
def signed(client, secret, path, body=b"{}", **headers):
    stamp = str(int(time.time()))
    return client.post(f"/api/v1/{path}", content=body, headers={
        "X-Timestamp": stamp, "X-Signature": sign(secret, stamp, body), "Content-Type": "application/json", **headers})


def test_message_signed_with_an_empty_secret_is_refused(client):
    for path in ("integrations/payment-events", "integrations/delivery-events"):
        assert signed(client, "", path).status_code == 401


def test_demo_merchant_key_is_refused(client, api, login, move_to_production):
    keys = api("POST", "/merchant/api-secret/new", login("merchant"))
    body, who = json.dumps({"rows": []}).encode(), {"X-Merchant-Id": keys["merchant_id"]}
    assert signed(client, keys["api_secret"], "merchant-api/feed", body, **who).status_code != 401
    move_to_production()
    assert signed(client, keys["api_secret"], "merchant-api/feed", body, **who).status_code == 401


@pytest.mark.parametrize("stored", [None, "", "encrypted-with-another-key"])
def test_merchant_without_a_usable_api_key_gets_401(client, db, merchant_id, stored):
    """Missing, or not readable any more: the normal answer 401, never a server error."""
    who = {"X-Merchant-Id": merchant_id("sahyadri")}
    db.get(Merchant, uuid.UUID(who["X-Merchant-Id"])).api_secret_encrypted = stored
    db.commit()
    for secret in ("", "None", "guess"):
        r = signed(client, secret, "merchant-api/feed", json.dumps({"rows": []}).encode(), **who)
        assert r.status_code == 401 and r.json()["error"]["code"] == "BAD_SIGNATURE"
