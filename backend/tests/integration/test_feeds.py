"""Product feeds (SS-M3) and product matching (SS-M2)."""
import json
import time
from datetime import timedelta
from pathlib import Path

import pytest
from openpyxl import Workbook
from sqlalchemy import func, select

from app.core.crypto import sign
from app.db.session import SessionLocal, set_scope
from app.jobs import feed_jobs
from app.models import Feed, MatchDecision, Merchant, Offer, OfferChange, OpsCase, PriceHistory, Product
from app.services import export_service
from app.utils.time import utcnow

SAMPLE = Path(__file__).parents[3] / "docs" / "samples" / "sahyadri_stock.csv"
HEAD = "sku,title,category,variant,price,stock,updated_at,brand,model,power_w,jars"


def line(sku, title="Vindhya Easy 600 W Mixer Grinder", variant="White", price="2799", stock="10", when=None, brand="Vindhya",
         model="EG-600", power="600", jars="3"):
    return ",".join([sku, title, "Mixer grinders", variant, price, stock, (when or utcnow()).isoformat(), brand, model, power, jars])


def csv(*lines):
    return "\n".join([HEAD, *lines])


@pytest.fixture
def feed(client, login, api):
    merchant = login("merchant")

    def upload(content, name="Main", file_name="feed.csv", kind="full", expect=201):
        content = content.encode() if isinstance(content, str) else content
        r = client.post("/api/v1/feeds/upload", headers=go.headers, data={"name": name, "kind": kind},
                        files={"file": (file_name, content)})
        assert r.status_code == expect, r.text
        return r.json()

    def go(content, expect=200, code=None, confirm=False, **kwargs):
        """Upload, map, test, activate. Returns feed, test result, publish result."""
        f = upload(content, **kwargs)
        api("PUT", f"/feeds/{f['id']}/mapping", go.headers, {"mapping": f["mapping"]})
        test = api("POST", f"/feeds/{f['id']}/test", go.headers)
        return f, test, api("POST", f"/feeds/{f['id']}/run", go.headers, {"confirm_fewer_rows": confirm}, expect, code)
    go.upload, go.headers = upload, merchant
    return go


def test_t05_sample_file_from_the_prd(feed, api, db):
    f = feed.upload(SAMPLE.read_bytes(), file_name=SAMPLE.name)
    assert f["mapping"]["price"] == "price" and f["mapping"]["pin_codes"] == "pin_codes"
    api("PUT", f"/feeds/{f['id']}/mapping", feed.headers, {"mapping": f["mapping"]})
    before = db.scalar(select(func.count()).select_from(Offer))
    test = api("POST", f"/feeds/{f['id']}/test", feed.headers)
    assert (test["total_rows"], test["accepted_rows"], test["rejected_rows"]) == (3, 2, 1)
    assert [(e["row_number"], e["sku"], e["reason"]) for e in test["errors"]] == [
        (4, "KET-15L", "price must be above 0")]
    db.commit()
    assert db.scalar(select(func.count()).select_from(Offer)) == before
    assert db.scalar(select(func.count()).select_from(OfferChange)) == 0


def test_only_differences_are_written(feed, offer, db):
    now = utcnow()
    row = "VAYU-750-R3,Vayu 750 W Mixer Grinder,Mixer grinders,\"Red, 3 jars\",{},{},{},Vayu,MG-750,750,3"
    _, _, run = feed(csv(row.format(3599, 11, now.isoformat())))
    assert (run["status"], run["changed_offers"]) == ("published", 1)
    o = offer("sahyadri", "VAYU-750-R3")
    assert (o.price_paise, o.stock_qty) == (359_900, 11)
    changes = {c.field: (c.old_value, c.new_value) for c in db.scalars(select(OfferChange))}
    assert changes["price_paise"] == ("349900", "359900") and changes["stock_qty"] == ("12", "11")
    assert db.scalar(select(func.count()).select_from(PriceHistory).where(PriceHistory.offer_id == o.id)) == 5


def test_the_same_file_twice_writes_nothing(feed, api, db):
    f, _, first = feed(csv(line("NEW-1")))
    again = api("POST", f"/feeds/{f['id']}/run", feed.headers)
    assert again["id"] == first["id"]


def test_t18_older_data_is_ignored(feed, offer):
    now = utcnow()
    feed(csv(line("NEW-1", stock="10", when=now - timedelta(hours=1))))
    _, _, run = feed(csv(line("NEW-1", stock="99", when=now - timedelta(hours=2))))
    assert run["stale_stock_rows"] == 1 and "ignored as older data" in run["message"]


def test_t17_a_short_file_stops_and_keeps_all_offers(feed, api, db, login):
    now = utcnow()

    def many(n, minutes):
        return csv(*[line(f"BULK-{i}", f"Vindhya Bulk Item {i} Mixer Grinder", model=f"B{i}X", when=now + timedelta(seconds=minutes))
                     for i in range(n)])
    feed(many(1240, 0))
    f, _, run = feed(many(600, 1))
    assert run["status"] == "blocked" and run["message"].startswith("Fewer rows than expected: 600 rows instead of 1,240")
    db.commit()
    assert db.scalar(select(func.count()).select_from(Offer).where(Offer.merchant_sku.startswith("BULK"), Offer.stock_qty == 10)) == 1240
    assert "Fewer rows" in api("GET", "/notifications", feed.headers)["items"][0]["title"]
    run = api("POST", f"/feeds/{f['id']}/run", feed.headers, {"confirm_fewer_rows": True})  # the merchant checked it
    assert run["status"] == "published" and run["missing_offers"] == 640
    db.commit()
    assert db.scalar(select(Offer.stock_qty).where(Offer.merchant_sku == "BULK-1000")) == 10  # after one run: not yet 0
    feed(many(601, 2))
    db.commit()
    assert db.scalar(select(Offer.stock_qty).where(Offer.merchant_sku == "BULK-1000")) == 0   # after two runs


def test_big_price_change_is_held(feed, api, offer):
    row = line("SAH-C500", "Sahyadri Compact 500 Mixer Grinder", "Blue", "219", brand="Sahyadri", model="C-500", power="500", jars="2")
    _, _, run = feed(csv(row))
    assert run["held_rows"] == 1 and offer("sahyadri", "SAH-C500").price_paise == 219_900
    held = api("GET", "/feeds/held-prices", feed.headers)[0]
    assert held["held_price_paise"] == 21_900
    api("POST", f"/feeds/held-prices/{held['offer_id']}", feed.headers, {"decision": "accept"}, 204)
    assert offer("sahyadri", "SAH-C500").price_paise == 21_900


def test_rows_with_mistakes(feed, client, api):
    f, test, run = feed(csv(line("OK-1"), line("OK-2", "Vindhya Second 600 W Mixer Grinder", model="EG-601"), line("BAD-1", price=""),
                            line("OK-1"), line("BAD-2", when=utcnow() + timedelta(hours=2)),
                            line("=1+1", "Vindhya Third 600 W Mixer Grinder", model="EG-602")))
    reasons = {(e["row_number"], e["field"]) for e in test["errors"]}
    assert {(4, "price"), (5, "sku"), (6, "updated_at")} <= reasons
    assert run["status"] == "partial"
    report = client.get(f"/api/v1/feeds/{f['id']}/runs/{run['id']}/errors.csv", headers=feed.headers).text
    header = report.lstrip("\ufeff").splitlines()[0]
    assert header == f"row,{HEAD},reason"
    export = client.get("/api/v1/merchant/offers/export", headers=feed.headers).text
    assert "'=1+1" in export or "=1+1" not in export  # T-16: never a live formula


def test_t16_formula_text_is_exported_as_text():
    assert export_service.safe_cell("=1+1") == "'=1+1" and export_service.safe_cell("-899") == "-899"
    assert export_service.safe_cell("-1+cmd") == "'-1+cmd"
    assert b"'=1+1" in export_service.to_csv(["title"], [["=1+1"]])


def test_two_shops_one_product(feed, api, login, db):
    """SS-M2 example D: 30 + 40 + 15 + 10 = 95 points, so both offers belong to one product."""
    feed(csv(line("A-1", "Orbit Compact 650 W Mixer", "Red", brand="Orbit", model="OX-650", power="650")))
    feed.headers = login("merchant2")
    feed(csv(line("B-1", "ORBIT mixer grinder OX650 for the kitchen red", "RED colour", brand="Orbit", model="OX650", power="650")))
    db.commit()
    assert db.scalar(select(func.count()).select_from(Product).where(Product.brand == "Orbit")) == 1
    decision = db.scalar(select(MatchDecision).order_by(MatchDecision.created_at.desc()))
    assert (decision.points, decision.status) == (95, "auto_joined")
    product = db.scalar(select(Product).where(Product.brand == "Orbit"))
    assert len(api("GET", f"/products/{product.id}")["offers"]) == 2


@pytest.mark.parametrize("choice,products", [("join", 1), ("separate", 2)])
def test_unclear_match_waits_for_an_operator(feed, api, login, db, choice, products):
    """70 to 89 points: no public product until a person decides."""
    feed(csv(line("A-1", "Orbit Compact 650 W Mixer", "Red", brand="Orbit", model="OX-650", power="650")))
    feed.headers = login("merchant2")
    _, _, run = feed(csv(line("B-1", "Orbit OX kitchen machine", "Green", brand="Orbit", model="OX650", power="650")))
    assert run["waiting_rows"] == 1 and db.scalar(select(Offer.id).where(Offer.merchant_sku == "B-1")) is None
    operator = login("operator")
    waiting = api("GET", "/operations/joins", operator)[0]
    assert waiting["points"] == 85 and waiting["row"]["variant"] == "Green"
    api("POST", f"/operations/joins/{waiting['id']}", operator, {"decision": choice})
    db.commit()
    assert db.scalar(select(func.count()).select_from(Product).where(Product.brand == "Orbit")) == products
    assert db.scalar(select(Offer.price_paise).where(Offer.merchant_sku == "B-1")) == 279_900


def test_barcode_rules(feed, db):
    head = HEAD + ",gtin"

    def rows(sku, brand, gtin, category="Mixer grinders", power="750"):
        when = utcnow().isoformat()
        return f"{head}\n{sku},{brand} Some Kitchen Item 750,{category},Red,3000,4,{when},{brand},Z9,{power},3,{gtin}"
    _, test, _ = feed(rows("G-1", "Orbit", "8900000012345"), name="wrong check digit")
    assert "check digit" in test["errors"][0]["reason"]  # the barcode printed in the PRD
    _, _, run = feed(rows("G-2", "Orbit", "8900000012343", "Backpacks", ""), name="copied barcode")
    assert run["errors"][0]["reason"] == "this barcode belongs to a different product"


def test_different_facts_make_a_task(feed, login, db):
    feed(csv(line("A-1", "Orbit Compact 650 W Mixer", "Red", brand="Orbit", model="OX-650", power="650", jars="3")))
    feed.headers = login("merchant2")
    feed(csv(line("B-1", "Orbit Compact 650 W Mixer", "Red", brand="Orbit", model="OX-650", power="650", jars="4")))
    db.commit()
    case = db.scalar(select(OpsCase).where(OpsCase.kind == "fact_conflict"))
    assert "jars: 3 in the catalogue, 4 from Deccan Appliances" in case.details


def test_file_types(feed, client):
    feed.upload("x", file_name="feed.exe", expect=422)
    feed.upload(b"PK\x03\x04junk", file_name="feed.csv", expect=422)
    feed.upload("sku,title\n1,\u00e0\u00a4\u00ae", expect=422)  # wrong character set
    feed.upload("sku,title\n1,\xe9".encode("latin-1"), expect=422)
    book = Workbook()
    book.active.append(HEAD.split(","))
    book.active.append(line("X-1").split(","))
    path = "/tmp/feed-test.xlsx"
    book.save(path)
    _, test, _ = feed(Path(path).read_bytes(), file_name="feed.xlsx", name="Excel")
    assert test["accepted_rows"] == 1
    rows = [dict(zip(HEAD.split(","), line("J-1", "Vindhya Json 600 W Mixer Grinder", model="J1").split(",")))]
    _, test, _ = feed(json.dumps(rows), file_name="feed.json", name="JSON")
    assert test["accepted_rows"] == 1


def test_the_test_run_is_required(feed, api):
    f = feed.upload(csv(line("NEW-1")))
    api("POST", f"/feeds/{f['id']}/run", feed.headers, None, 422, "MAPPING_MISSING")
    api("PUT", f"/feeds/{f['id']}/mapping", feed.headers, {"mapping": f["mapping"]})
    api("POST", f"/feeds/{f['id']}/run", feed.headers, None, 409, "TEST_REQUIRED")


def signed(client, secret, merchant_id, method, path, body):
    raw, stamp = json.dumps(body).encode(), str(int(time.time()))
    return client.request(method, f"/api/v1{path}", content=raw, headers={
        "X-Merchant-Id": merchant_id, "X-Timestamp": stamp, "X-Signature": sign(secret, stamp, raw), "Content-Type": "application/json"})


def test_merchant_system_sends_changes(client, api, login, offer):
    keys = api("POST", "/merchant/api-secret/new", login("merchant"))
    later = (utcnow() + timedelta(seconds=5)).isoformat()
    items = [{"sku": "SAH-C500", "stock": 7, "updated_at": later}, {"sku": "SAH-C500X", "stock": 7, "updated_at": later},
             {"sku": "NIL-T750", "stock": 1, "updated_at": (utcnow() - timedelta(days=1)).isoformat()}]
    r = signed(client, keys["api_secret"], keys["merchant_id"], "PATCH", "/merchant/offers/stock", {"items": items})
    assert r.json() == {"updated": 1, "ignored_older": 1, "unknown_sku": ["SAH-C500X"]}, r.text
    assert offer("sahyadri", "SAH-C500").stock_qty == 7
    assert signed(client, "wrong", keys["merchant_id"], "PATCH", "/merchant/offers/stock", {"items": items}).status_code == 401
    r = signed(client, keys["api_secret"], keys["merchant_id"], "PATCH", "/merchant/offers/stock", {"items": items * 200})
    assert r.status_code == 422  # more than 500
    row = {"sku": "API-1", "title": "Vindhya Api 600 W Mixer Grinder", "category": "mixer_grinder", "price": 2799, "stock": 3,
           "updated_at": utcnow().isoformat(), "brand": "Vindhya"}
    r = signed(client, keys["api_secret"], keys["merchant_id"], "POST", "/merchant-api/feed", {"rows": [row]})
    assert r.json()["accepted_rows"] == 1, r.text


def test_schedule_and_retries(feed, api, db, monkeypatch):
    f, _, _ = feed(csv(line("NEW-1")))
    api("PUT", f"/feeds/{f['id']}/schedule", feed.headers, {"source_url": "https://127.0.0.1/feed.csv"}, 422, "INVALID_ADDRESS")
    monkeypatch.setattr("app.integrations.feed_source.check_address", lambda url: None)
    api("PUT", f"/feeds/{f['id']}/schedule", feed.headers, {"source_url": "https://shop.example/feed.csv", "every_hours": 4})

    def tick():
        with SessionLocal() as worker:
            set_scope(worker, system=True)
            feed_jobs.start_due_feeds(worker)
            worker.commit()
        db.expire_all()
        return db.scalar(select(Feed).where(Feed.name == "Main").execution_options(populate_existing=True))

    def down(url):
        raise feed_jobs.feed_source.FeedSourceError("The address could not be reached")
    monkeypatch.setattr(feed_jobs.feed_source, "download", down)
    waits = []
    for _ in range(4):
        row = tick()
        waits.append(round((row.next_run_at - utcnow()).total_seconds() / 60))
        row.next_run_at = utcnow() - timedelta(seconds=1)
        db.commit()
    assert waits == [5, 15, 45, 240]
    assert "could not be read" in api("GET", "/notifications", feed.headers)["items"][0]["title"]
    monkeypatch.setattr(feed_jobs.feed_source, "download", lambda url: ("feed.csv", csv(line("NEW-1", stock="3")).encode()))
    tick()
    assert db.scalar(select(Offer.stock_qty).where(Offer.merchant_sku == "NEW-1")) == 3
    api("POST", f"/feeds/{f['id']}/pause", feed.headers)
    assert api("GET", "/feeds", feed.headers)[0]["state"] == "paused"


def test_large_file_runs_in_the_background(feed, api, db):
    rows = csv(*[line(f"BIG-{i}", f"Vindhya Large List Item {i} Mixer", model=f"L{i}Q") for i in range(2100)])
    f = feed.upload(rows)
    api("PUT", f"/feeds/{f['id']}/mapping", feed.headers, {"mapping": f["mapping"]})
    job = api("POST", f"/feeds/{f['id']}/test", feed.headers, None, 202)
    assert job["status"] == "waiting" and feed_jobs.run_next_job() and not feed_jobs.run_next_job()
    job = api("GET", f"/jobs/{job['id']}", feed.headers)
    run = api("GET", f"/feeds/{f['id']}/runs/{job['result']['run_id']}", feed.headers)
    assert job["status"] == "done" and run["accepted_rows"] == 2100


def test_example_file_shows_every_case(feed, client):
    content = client.get("/api/v1/feeds/example.csv", headers=feed.headers).content
    _, test, run = feed(content)
    assert (test["accepted_rows"], test["rejected_rows"]) == (4, 2)
    assert (run["held_rows"], run["waiting_rows"], run["changed_offers"]) == (1, 1, 2)


def test_ac4_stock_older_than_72_hours_is_not_shown(api, db):
    for o in db.scalars(select(Offer).join(Merchant).where(Merchant.display_name == "Sahyadri Home Store")):
        o.stock_updated_at = utcnow() - timedelta(hours=80)
    db.commit()
    found = api("POST", "/search", None, {"filters": {"category": "mixer_grinder", "deliver_to": "411038"}})
    assert "Sahyadri Home Store" not in {r["merchant_name"] for r in found["results"]}


def test_channel_export(client, login):
    data = client.get("/api/v1/merchant/offers/channels.json", headers=login("merchant")).json()
    assert data[0]["@type"] == "Product" and data[0]["offers"]["priceCurrency"] == "INR"
