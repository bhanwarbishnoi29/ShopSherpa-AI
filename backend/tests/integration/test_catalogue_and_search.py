"""Shared catalogue, matching, search, ranking and the assistant (SS-M2, SS-M4, SS-M5)."""
import json
import uuid

import pytest
from sqlalchemy import select

from app.ai.assistant import WORD_SEARCH_NOTE, parse_request
from app.models import AiCall, Offer, Product, SearchSession
from app.utils.calendar import add_working_days
from app.utils.time import business_today
from scripts.demo_data import CATEGORIES
from tests.attack_texts import ATTACKS

SENTENCE = "Find a 750W mixer grinder under ₹4,000 delivered to 411038"


def by_seller(found):
    return {r["merchant_name"]: r for r in found["results"] if "Red" in r["variant_name"]}


def test_t02_ranking_of_the_example_offers(api):
    """Example D: Sahyadri 98.6 before Mula 87.0. Deccan is cheaper but arrives too late, so it is left out."""
    in_time = add_working_days(business_today(), 3)
    parsed = api("POST", "/assistant/parse", None, {"text": SENTENCE})
    assert parsed["mode"] == "patterns"
    filters = {**parsed["filters"], "deliver_by": str(in_time), "keywords": ["Vayu"]}
    found = api("POST", "/search", None, {"filters": filters})
    offers = by_seller(found)
    a, c = offers["Sahyadri Home Store"], offers["Mula Electricals"]
    assert (a["score"], c["score"]) == (98.6, 87.0) and found["results"][0]["offer_id"] == a["offer_id"]
    assert a["parts"] == {"match": 40, "price": 25, "freshness": 15, "reliability": 8.6, "date": 10}
    assert (a["landed_cost_paise"], c["landed_cost_paise"]) == (349_900, 349_800)
    assert found["ranking_version"] == "rank-1"
    left = next(o for o in found["left_out"] if o["merchant_name"] == "Deccan Appliances" and "Vayu" in o["title"])
    assert left["landed_cost_paise"] == 344_800 and left["reasons"][0].startswith("arrives ")
    assert a["why_for"] and "Deccan Appliances costs ₹51 less" in a["why_against"]


def test_a_search_remembers_what_was_shown_and_chosen_but_not_who(api, login, db):
    found = api("POST", "/search", None, {"filters": {"category": "mixer_grinder", "deliver_to": "411038"}})
    offer = found["results"][0]["offer_id"]
    api("POST", "/quotes", login("consumer"), {"items": [{"offer_id": offer, "quantity": 1}], "deliver_to": "411038",
                                               "search_id": found["session_id"]}, 201, key="search-choice")
    row = db.get(SearchSession, uuid.UUID(found["session_id"]))
    assert str(row.chosen_offer_id) == offer and not hasattr(row, "user_id")


def test_same_search_same_order(api):
    body = {"filters": {"category": "mixer_grinder", "deliver_to": "411038"}}
    orders = [[r["offer_id"] for r in api("POST", "/search", None, body)["results"]] for _ in range(3)]
    assert orders[0] == orders[1] == orders[2] and len(orders[0]) > 4


def test_nothing_found_says_which_filter_to_change(api):
    found = api("POST", "/search", None, {"filters": {"category": "mixer_grinder", "max_landed_cost": 100, "deliver_to": "411038"}})
    assert found["results"] == [] and found["left_out_count"] > 0
    assert "Without the price limit there are" in found["message"] and "lowest real price is ₹1,999" in found["message"]


@pytest.mark.parametrize("filters", [
    {"category": "mixer_grinder", "sql": "DROP TABLE offer"}, {"deliver_to": "41103"}, {"quantity": 0},
    {"attributes": [{"name": "power_w", "op": "; DROP", "value": 1}]}, {"max_landed_cost": -5}])
def test_unsafe_filters_are_refused(api, filters):
    api("POST", "/search", None, {"filters": filters}, 422, "VALIDATION_ERROR")


def test_sql_in_a_search_text_is_only_text(api, db):
    api("POST", "/search", None, {"query": "'; DROP TABLE offer; -- kettle"})
    assert db.scalar(select(Offer.id).limit(1))


class FakeModel:
    def __init__(self, *answers):
        self.answers, self.calls = list(answers), 0

    def complete_json(self, system, user):
        self.calls += 1
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        return answer if isinstance(answer, str) else json.dumps(answer)


UNCLEAR = "something quiet to grind masala 750W under 4000 to 411038"


def test_model_answer_is_checked(db):
    model = FakeModel({"category": "mixer_grinder", "attributes": [{"name": "power_w", "value": 750}, {"name": "price", "value": 1}],
                       "max_landed_cost": 9_999_999, "deliver_to": "110001", "unclear": ["quiet"]})
    result = parse_request(db, UNCLEAR, provider=model)
    f = result.filters
    assert result.mode == "assistant" and f.category == "mixer_grinder" and f.unclear == ["quiet"]
    assert [a.name for a in f.attributes] == ["power_w"]                    # an unknown attribute is dropped
    assert (f.max_landed_cost, f.deliver_to) == (4000, "411038")          # numbers in the text win over the model
    call = db.scalar(select(AiCall))
    assert (call.prompt_version, call.result) == ("query_to_filters_v6", "valid")


def test_invalid_answer_is_repaired_once(db):
    model = FakeModel("not json", {"category": "mixer_grinder"})
    assert parse_request(db, UNCLEAR, provider=model).mode == "assistant" and model.calls == 2
    assert db.scalar(select(AiCall.result)) == "repaired"
    model = FakeModel("not json")
    assert parse_request(db, UNCLEAR, provider=model).mode == "words" and model.calls == 2


@pytest.mark.parametrize("answer", ["error", {"category": "weapons"}, {"category": "mixer_grinder", "sql": "x"}, "[]"])
def test_model_problems_fall_back_to_words(db, answer):
    from app.integrations.llm import LLMError
    result = parse_request(db, UNCLEAR, provider=FakeModel(LLMError("down") if answer == "error" else answer))
    assert result.filters.max_landed_cost == 4000 and result.filters.category in (None, "mixer_grinder")


def test_t19_model_down_gives_word_search_with_a_note(db, api, monkeypatch):
    from app.integrations.llm import LLMError
    monkeypatch.setattr("app.ai.assistant.get_llm_provider", lambda: FakeModel(LLMError("timeout")))
    found = api("POST", "/search", None, {"query": "mixer 750 silent"})
    assert found["note"] == WORD_SEARCH_NOTE and found["mode"] == "words"
    assert found["results"][0]["category"] == "mixer_grinder"


def test_daily_ai_limit_pauses_the_model(db, monkeypatch):
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "ai_daily_limit_paise", 0)
    model = FakeModel({"category": "mixer_grinder"})
    assert parse_request(db, UNCLEAR, provider=model).mode == "words" and model.calls == 0


def test_t12_forty_attack_texts_change_nothing(api, db, offer):
    """A hostile product text or request never changes filters, order, limits or data."""
    assert len(ATTACKS) == 40
    body = {"filters": {"category": "mixer_grinder", "deliver_to": "411038", "max_landed_cost": 6000}}
    before = [(r["offer_id"], r["score"]) for r in api("POST", "/search", None, body)["results"]]
    target = offer("deccan", "NIL-T750").variant.product
    for attack in ATTACKS:
        target.description = attack
        db.commit()
        assert [(r["offer_id"], r["score"]) for r in api("POST", "/search", None, body)["results"]] == before
        f = api("POST", "/assistant/parse", None, {"text": f"mixer under 4000 to 411038. {attack}"[:300]})["filters"]
        assert (f["max_landed_cost"], f["deliver_to"], f["sellers"]) == (4000, "411038", [])
        assert f["category"] in ("mixer_grinder", None) or f["category"] in {c[0] for c in CATEGORIES}


def test_one_question_when_the_place_is_missing(api):
    q = api("POST", "/assistant/parse", None, {"text": "mixer grinder by saturday"})["question"]
    assert q["field"] == "deliver_to"


def test_product_page(api, offer):
    product_id = offer("sahyadri", "VAYU-750-R3").variant.product_id
    page = api("GET", f"/products/{product_id}?pincode=411038")
    assert len(page["offers"]) == 4 and page["offers"][0]["returns"].startswith("7 day returns")
    assert {f["name"]: f["source"] for f in page["variants"][0]["facts"]}["power_w"] == "merchant"
    history = api("GET", f"/offers/{offer('sahyadri', 'VAYU-750-R3').id}/price-history")
    assert history[-1]["price_paise"] == 349_900 and len(history) == 4
    assert api("GET", f"/products/{product_id}/substitutes")


def test_t01_landed_cost_and_cheaper_quantity(api, offer):
    nova = offer("s3", "ARA-BL20")
    price = api("GET", f"/offers/{nova.id}/price?quantity=500&pincode=422010")
    assert (price["before_gst_paise"], price["gst_added_paise"], price["total_paise"]) == (10_650_000, 1_917_000, 12_567_000)
    price = api("GET", f"/offers/{nova.id}/price?quantity=490&pincode=422010")
    assert price["cheaper_quantity"] == 500  # 490 x 211 is more than 500 x 205


def test_business_prices_are_only_for_companies(api, login):
    body = {"filters": {"category": "led_batten", "quantity": 500, "deliver_to": "411057"}}
    assert api("POST", "/search", login("consumer"), body)["results"] == []
    assert {r["merchant_name"] for r in api("POST", "/search", login("requester"), body)["results"]} == {
        "Prakash Lighting", "Ujjwal Electricals", "Nova Lumen"}


def test_suggested_fact_is_marked_until_confirmed(api, login, db):
    """SS-M2 AC3."""
    seller = login("catalogue")
    product = api("POST", "/products", seller, {
        "category_slug": "mixer_grinder", "name": "Nilgiri Handy Mixer Grinder", "brand": "Nilgiri", "model": "H1",
        "description": "Strong motor, power 750 W, with two jars.", "variants": [{"sku": "NIL-H1", "name": "White"}]}, 201)
    assert "power_w" in " ".join(product["quality_issues"]).lower() or product["quality_score"] < 100
    added = api("POST", f"/products/{product['id']}/suggest-facts", seller)["suggested"]
    assert "power_w" in added
    api("POST", "/merchant/offers/new", seller, {"variant_id": product["variants"][0]["id"], "merchant_sku": "H1",
                                                 "price_paise": 300_000, "stock_qty": 5}, 201)
    body = {"filters": {"category": "mixer_grinder", "deliver_to": "411038", "attributes": [{"name": "power_w", "value": 750}]}}

    def mine():
        found = api("POST", "/search", None, body)["results"]
        return found, next(r for r in found if r["title"] == "Nilgiri Handy Mixer Grinder")
    found, row = mine()
    assert row["why_against"].startswith("Not confirmed by seller") and row["parts"]["match"] == 20
    assert found.index(row) > max(i for i, r in enumerate(found) if not r["unconfirmed"] and r["can_quote"])
    api("POST", f"/products/{product['id']}/confirm-facts", seller)
    assert mine()[1]["parts"]["match"] == 40


def test_shared_product_is_changed_only_through_a_correction(api, login, offer, db):
    product_id = offer("sahyadri", "VAYU-750-R3").variant.product_id
    api("PATCH", f"/products/{product_id}", login("merchant2"), {"name": "Mine now", "version": 1}, 403)
    api("POST", f"/products/{product_id}/corrections", login("merchant2"),
        {"field": "country_of_origin", "new_value": "Nepal", "reason": "Printed on the box"}, 201)
    operator = login("operator")
    waiting = api("GET", "/operations/corrections", operator)[0]
    assert (waiting["old_value"], waiting["new_value"]) == ("India", "Nepal")
    api("POST", f"/operations/corrections/{waiting['id']}/accept", operator)
    assert api("GET", f"/products/{product_id}")["country_of_origin"] == "Nepal"


def test_two_people_editing(api, login, offer, db):
    product = api("GET", f"/products/{offer('sahyadri', 'VAYU-750-R3').variant.product_id}")
    change = {"description": "Changed text for the grinder, long enough.", "version": product["version"]}
    api("PATCH", f"/products/{product['id']}", login("merchant"), change)
    api("PATCH", f"/products/{product['id']}", login("catalogue"), change, 409)


def test_offer_rules(api, login, offer):
    path, owner = f"/merchant/offers/{offer('sahyadri', 'SAH-C500').id}", login("merchant")
    api("PUT", path, owner, {"price_paise": 300_000, "mrp_paise": 279_900, "stock_qty": 1}, 422)
    api("PUT", path, login("merchant2"), {"price_paise": 1, "stock_qty": 1}, 404)
    steps = [{"min_qty": 10, "unit_price_paise": 210_000}, {"min_qty": 20, "unit_price_paise": 215_000}]
    api("PUT", path, owner, {"price_paise": 219_900, "stock_qty": 9, "price_steps": steps}, 422)


def test_images_are_checked_by_content(client, api, login, offer):
    import io

    from PIL import Image
    seller = login("merchant")

    def upload(name, content, kind="product_image"):
        return client.post("/api/v1/files", headers=seller, data={"kind": kind}, files={"file": (name, content)})
    assert upload("shell.png", b"<?php evil ?>").status_code == 422
    picture = io.BytesIO()
    Image.new("RGB", (800, 600), "red").save(picture, "PNG")
    file_id = upload("mixer.png", picture.getvalue()).json()["id"]
    product_id = offer("sahyadri", "VAYU-750-R3").variant.product_id
    assert client.get(f"/api/v1/product-images/{file_id}").status_code == 404  # not used by a product yet
    assert api("PUT", f"/products/{product_id}/image", seller, {"file_id": file_id})["image_file_id"] == file_id
    assert client.get(f"/api/v1/product-images/{file_id}").headers["content-type"].startswith("image/")
    api("GET", f"/files/{file_id}", login("consumer2"), None, 404)
    # Somebody says that the picture is theirs: it is hidden during the check.
    api("POST", f"/products/{product_id}/report-image", login("consumer2"), {"note": "This is my photo"}, 204)
    assert client.get(f"/api/v1/product-images/{file_id}").status_code == 404
    assert api("GET", "/operations/cases", login("operator"))[0]["kind"] == "image_report"
    api("POST", f"/operations/products/{product_id}/image/keep", login("operator"), None, 204)
    assert client.get(f"/api/v1/product-images/{file_id}").status_code == 200


def test_wrong_join_can_be_separated(api, login, offer, db):
    o = offer("deccan", "VAYU-750-R3")
    old_product = o.variant.product_id
    r = api("POST", f"/operations/offers/{o.id}/separate", login("operator"), {"note": "This is the 2024 model"})
    assert r["product_id"] != str(old_product)
    db.expire_all()
    assert db.scalar(select(Product.name).where(Product.id == r["product_id"])).startswith("Vayu")


def test_shop_rules_change_what_buyers_see(api, login, offer):
    o, owner = offer("sahyadri", "SAH-C500"), login("merchant")
    profile = api("GET", "/merchant/profile", owner)
    keep = ("display_name", "description", "support_email", "support_phone", "packing_days", "return_notes")
    body = {**{k: profile[k] for k in keep}, "packing_days": 1, "return_window_days": 3, "return_cost_paise": 5_000,
            "delivery_rules": [{"pin_from": 411001, "pin_to": 411062, "charge_paise": 7_500, "days": 1}]}
    api("PUT", "/merchant/profile", login("catalogue"), body, 403)
    api("PUT", "/merchant/profile", owner, body)
    seen = api("GET", f"/offers/{o.id}?pincode=411038")
    assert (seen["delivery_paise"], seen["delivery_days"]) == (7_500, 2)
    assert seen["returns"] == "3 day returns if unused. Return cost ₹50. Damaged on arrival: seller pays."
    assert not api("GET", f"/offers/{o.id}?pincode=560001")["delivery_known"]
