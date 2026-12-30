from datetime import date

import pytest

from app.ai.rule_parser import parse
from app.models import Category
from scripts.demo_data import CATEGORIES

TODAY = date(2026, 12, 14)  # a Monday
CATS = [Category(slug=s, name=n, synonyms=w, attribute_schema=a) for s, _, n, w, a in CATEGORIES]


def run(text):
    return parse(text, CATS, TODAY, ["Vayu", "Dhwani"])


def test_the_example_from_the_brief():
    f = run("Find a 750W mixer grinder under ₹4,000 delivered to PIN code 411038 by Saturday.")
    assert f.category == "mixer_grinder"
    assert [(a.name, a.op, a.value) for a in f.attributes] == [("power_w", "=", 750)]
    assert (f.max_landed_cost, f.deliver_to, f.deliver_by, f.quantity) == (4000, "411038", date(2026, 12, 19), 1)
    assert f.unclear == []


@pytest.mark.parametrize("text", [
    "750 watt ka mixer chahiye 4000 ke andar 411038 shanivaar tak",
    "मुझे ७५० वाट मिक्सर चाहिए ₹4000 से कम 411038 शनिवार",
    "mixer 750w 4k se kam, pincode 411038, by sat",
])
def test_hindi_and_mixed_text_give_the_same_filters(text):
    f = run(text)
    assert (f.category, f.max_landed_cost, f.deliver_to, f.deliver_by) == (
        "mixer_grinder", 4000, "411038", date(2026, 12, 19))
    assert f.attributes[0].value == 750


@pytest.mark.parametrize("text,budget", [
    ("kettle under 1,50,000", 150_000), ("kettle below rs. 999.50", 999.5), ("kettle ₹2k", 2000),
    ("kettle under 150000 to 411001", 150_000), ("kettle 411038", None), ("kettle within 3 days", None)])
def test_budget(text, budget):
    assert run(text).max_landed_cost == budget


@pytest.mark.parametrize("text,expected", [
    ("kettle by tomorrow 411038", date(2026, 12, 15)), ("kettle in 3 days", date(2026, 12, 17)),
    ("kettle by 2026-12-20", date(2026, 12, 20)), ("kettle by 5 jan", date(2027, 1, 5)),
    ("kettle by monday", date(2026, 12, 14)), ("kettle by 31 feb", None)])
def test_dates(text, expected):
    assert run(text).deliver_by == expected


def test_quantity_brand_and_options():
    assert run("500 LED battens 20W").quantity == 500
    assert run("I need 12 pieces of kettle").quantity == 12
    assert run("750W mixer").quantity == 1
    f = run("Dhwani wireless headphones with at least 30 hours")
    assert f.keywords == ["Dhwani"]
    assert {a.name: (a.op, a.value) for a in f.attributes} == {"connection": ("=", "Wireless"), "battery_h": (">=", 30)}


def test_unknown_request_says_so():
    f = run("purple unicorn")
    assert f.category is None and f.keywords == ["purple", "unicorn"]
