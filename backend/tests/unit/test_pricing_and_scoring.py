from datetime import date
from types import SimpleNamespace as NS

import pytest

from app.models import DeliveryRule, Offer, PriceStep
from app.services import pricing_service as pricing
from app.services import ranking_service as ranking
from app.services.matching_service import three_way_match
from app.services.reliability_service import Reliability, score
from app.services.scoring_service import Candidate, score_all
from app.utils.calendar import add_working_days
from app.utils.money import format_inr, percent_of, rupees_to_paise
from app.utils.tax_ids import gstin_problem, gtin_ok


def test_required_500_unit_example():
    price = pricing.calculate(20_500, 500, 400_000, 1800, price_includes_gst=False)
    assert price.goods_paise == 10_250_000          # ₹1,02,500
    assert price.before_gst_paise == 10_650_000     # ₹1,06,500
    assert price.gst_added_paise == 1_917_000       # ₹19,170
    assert price.total_paise == 12_567_000          # ₹1,25,670


def test_required_supplier_scores():
    scores = score_all([Candidate(11_200_000, 7, 96), Candidate(10_850_000, 14, 88), Candidate(10_650_000, 9, 92)])
    assert [s.total for s in scores] == [96.5, 83.6, 92.4]


def test_consumer_price_already_includes_gst():
    price = pricing.calculate(118_000, 1, 0, 1800, price_includes_gst=True)
    assert (price.total_paise, price.gst_added_paise, price.gst_included_paise) == (118_000, 0, 18_000)


@pytest.mark.parametrize("quantity,expected", [(1, 24_000), (99, 24_000), (100, 22_000), (499, 22_000), (500, 20_500)])
def test_bulk_price_steps(quantity, expected):
    offer = Offer(price_paise=24_000, price_steps=[PriceStep(min_qty=100, unit_price_paise=22_000),
                                                   PriceStep(min_qty=500, unit_price_paise=20_500)])
    assert pricing.unit_price_for(offer, quantity) == expected


def test_smallest_area_wins_and_free_delivery():
    wide, state, city = (DeliveryRule(pin_from=110001, pin_to=899999, charge_paise=300, days=6),
                         DeliveryRule(pin_from=400001, pin_to=445402, charge_paise=200, days=4),
                         DeliveryRule(pin_from=411001, pin_to=411062, charge_paise=100, days=2, free_above_paise=1000))
    rules = [wide, state, city]
    assert pricing.find_delivery_rule(rules, "411038") is city
    assert pricing.delivery_charge(city, 999) == 100 and pricing.delivery_charge(city, 1000) == 0
    assert pricing.find_delivery_rule(rules, "560001") is wide
    assert pricing.find_delivery_rule([state, city], "560001") is None


def test_t02_ranking_formula():
    """Example D of SS-M5: A 98.6, C 87.0."""
    a = ranking.Candidate(1, 349_900, "fresh", 86, True)
    c = ranking.Candidate(1, 349_800, "old", 90, True)
    assert [p.total for p in ranking.score_all([a, c])] == [98.6, 87.0]


def test_working_days_of_the_prd_example():
    """From Tuesday 15 December 2026: 2 days = Thursday, 3 = Friday, 5 = Monday (no Sunday delivery)."""
    start = date(2026, 12, 15)
    assert [add_working_days(start, n) for n in (2, 3, 5)] == [date(2026, 12, 17), date(2026, 12, 18), date(2026, 12, 21)]


def test_money_helpers():
    assert rupees_to_paise("1999.99") == 199_999
    assert rupees_to_paise(0.1 + 0.2) == 30
    assert percent_of(1, 5000) == 1  # half a paisa rounds up
    assert format_inr(11_200_000) == "₹1,12,000"
    assert format_inr(12_345_678_950) == "₹12,34,56,789.50"
    assert format_inr(99_900) == "₹999"


def test_ac1_reliability():
    assert score(2, 4) == 86
    assert Reliability(100, 2, 4).score == 86 and Reliability(100, 0, 8).on_time_pct == 92
    assert Reliability(19, 0, 0).is_new and Reliability(19, 0, 0).for_ranking == 80
    assert score(40, 0) == 0


def test_tax_numbers():
    # No state has the code 00, so these can never be real GST numbers. The project checks only the form and the last character.
    assert gstin_problem("00AAAAA0000A1ZI") is None and gstin_problem("00AAAAA0000A1ZJ")
    assert gstin_problem("00BBBBB0000B1Z9") is None and gstin_problem("00BBBBB0000B1ZJ")
    assert gtin_ok("8900000012343") and not gtin_ok("8900000012345")


def _po(received, invoices):
    return NS(quantity=500, unit_price_paise=20_500, goods_paise=10_250_000, freight_paise=400_000, gst_rate_bp=1800,
              gst_paise=1_917_000, total_paise=12_567_000, receipts=[NS(quantity_accepted=r) for r in received],
              invoices=[NS(quantity=q, unit_price_paise=p, freight_paise=f, gst_paise=g) for q, p, f, g in invoices])


def test_three_way_match():
    good = (500, 20_500, 400_000, 1_917_000)
    assert three_way_match(_po([], [good])).status == "waiting"
    assert three_way_match(_po([300, 200], [good])).status == "matched"
    short = three_way_match(_po([496], [good]))
    assert short.rows[0].difference == "Difference of 4 pieces, ₹820" and short.payable_goods_paise == 10_168_000
    dear = three_way_match(_po([500], [(500, 21_000, 400_000, 1_962_000)]))
    assert [r.check for r in dear.rows if not r.ok] == ["Unit price", "Goods", "GST", "Total"]
