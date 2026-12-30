"""The only place where prices are calculated. The website, quotes and agents all call it.

Consumer prices already include GST. Business prices exclude GST, and it is added on top.
"""
from dataclasses import dataclass
from datetime import date

from app.models import DeliveryRule, Offer
from app.utils.calendar import add_working_days
from app.utils.money import percent_of
from app.utils.time import business_today


@dataclass(frozen=True)
class Price:
    goods_paise: int
    delivery_paise: int
    gst_added_paise: int     # added on top of the price
    gst_included_paise: int  # already inside the price, for information only
    discount_paise: int = 0

    @property
    def before_gst_paise(self) -> int:
        """Landed cost before any GST that is added on top."""
        return self.goods_paise - self.discount_paise + self.delivery_paise

    @property
    def total_paise(self) -> int:
        return self.before_gst_paise + self.gst_added_paise

    def __add__(self, other: "Price") -> "Price":
        return Price(self.goods_paise + other.goods_paise, self.delivery_paise + other.delivery_paise,
                     self.gst_added_paise + other.gst_added_paise, self.gst_included_paise + other.gst_included_paise,
                     self.discount_paise + other.discount_paise)


def calculate(unit_price_paise: int, quantity: int, delivery_paise: int, gst_rate_bp: int,
              price_includes_gst: bool, discount_paise: int = 0) -> Price:
    goods = unit_price_paise * quantity
    base = goods - discount_paise + delivery_paise
    if price_includes_gst:
        without_gst = round(base * 10000 / (10000 + gst_rate_bp))
        return Price(goods, delivery_paise, 0, base - without_gst, discount_paise)
    return Price(goods, delivery_paise, percent_of(base, gst_rate_bp), 0, discount_paise)


def unit_price_for(offer: Offer, quantity: int) -> int:
    """Use the best bulk step that the quantity reaches."""
    price = offer.price_paise
    for step in offer.price_steps:  # ordered by min_qty
        if quantity >= step.min_qty:
            price = step.unit_price_paise
    return price


def cheaper_quantity(offer: Offer, quantity: int) -> tuple[int, int] | None:
    """If a few more pieces cost less in total, return that quantity and its goods total."""
    now = unit_price_for(offer, quantity) * quantity
    options = [(s.min_qty, s.min_qty * s.unit_price_paise) for s in offer.price_steps if s.min_qty > quantity]
    return next(((qty, total) for qty, total in options if total < now), None)


def find_delivery_rule(rules: list[DeliveryRule], pincode: str, offer: Offer | None = None) -> DeliveryRule | None:
    """The smallest area that contains the PIN code. An offer may have its own, smaller area."""
    pin = int(pincode)
    if offer is not None and offer.area_from and not offer.area_from <= pin <= offer.area_to:
        return None
    return min((r for r in rules if r.pin_from <= pin <= r.pin_to), key=lambda r: r.pin_to - r.pin_from, default=None)


def delivery_charge(rule: DeliveryRule, goods_paise: int) -> int:
    if rule.free_above_paise is not None and goods_paise >= rule.free_above_paise:
        return 0
    return rule.charge_paise


def arrival(offer: Offer, rule: DeliveryRule) -> date:
    """Order date + packing days + travel days, skipping Sundays and holidays."""
    return add_working_days(business_today(), offer.merchant.packing_days + rule.days)


def price_offer(offer: Offer, quantity: int, rule: DeliveryRule | None) -> Price:
    unit = unit_price_for(offer, quantity)
    delivery = delivery_charge(rule, unit * quantity) if rule else 0
    return calculate(unit, quantity, delivery, offer.gst_rate_bp, offer.price_includes_gst)


def upi_fee(total_paise: int) -> int:
    """The merchant's cost for a UPI payment above Rs 2,000: 0.4% (PRD, reference 6). Never added to the buyer."""
    return percent_of(total_paise, 40) if total_paise > 200_000 else 0
