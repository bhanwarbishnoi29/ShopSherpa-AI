"""Is this row a product we already know? Points as in the PRD (module SS-M2).

Same barcode 100. Otherwise: brand 30, cleaned model 40, key attributes 15, variant 10, similar title 5.
90 or more: join. 70 to 89: an operator decides. Below 70: a new product.
"""
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from app.models import Category, Product, ProductAttribute, Variant

JOIN, ASK = 90, 70
COLOURS = ("red", "black", "white", "blue", "green", "grey", "gray", "silver", "steel", "navy", "olive", "yellow",
           "orange", "pink", "brown", "purple", "gold", "cream", "maroon")


def clean(text: str) -> str:
    """'MG-750' and 'MG750' become the same."""
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def find_colour(*texts: str) -> str:
    words = re.findall(r"[a-z]+", " ".join(texts).lower())
    return next((w for w in words if w in COLOURS), "")


def clean_title(text: str) -> str:
    """Lower case, one space, and one way to write units: '750W' and '750 WATT' become '750 w'."""
    text = re.sub(r"(\d)\s*(?:watts?|w)\b", r"\1 w", text.lower())
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def title_similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, clean_title(a), clean_title(b)).ratio()


@dataclass
class Description:
    title: str
    brand: str
    model: str
    colour: str
    attributes: dict = field(default_factory=dict)


@dataclass
class Match:
    points: int
    parts: dict[str, int]
    product: Product | None = None
    variant: Variant | None = None


def values(attributes: list[ProductAttribute]) -> dict:
    return {a.name: a.value for a in attributes}


def compare(row: Description, product: Product, variant: Variant) -> Match:
    have = values(variant.attributes)
    key = [n for n, spec in product.category.attribute_schema.items() if spec.get("required")]
    parts = {
        "brand": 30 if clean(row.brand) == clean(product.brand) else 0,
        "model": 40 if clean(row.model) and clean(row.model) == clean(product.model) else 0,
        "attributes": 15 if key and all(n in have and row.attributes.get(n) == have[n] for n in key) else 0,
        "variant": 10 if row.colour and row.colour == variant.colour else 0,
        "title": 5 if title_similarity(row.title, product.name) > 0.85 else 0,
    }
    return Match(sum(parts.values()), parts, product, variant)


class ProductIndex:
    """All products of the catalogue, prepared once per feed run so that 30,000 rows stay fast."""

    def __init__(self, products: list[Product]):
        self.by_gtin: dict[str, Variant] = {}
        self.by_model: dict[tuple, list[Product]] = {}
        self.own_titles: dict[tuple, Product] = {}  # (category, title) of products made in this run
        for product in products:
            self.add(product)

    def add(self, product: Product) -> None:
        if clean(product.model):
            self.by_model.setdefault((product.category_id, clean(product.model)), []).append(product)
        for variant in product.variants:
            if variant.gtin:
                self.by_gtin[variant.gtin] = variant

    def best(self, category: Category, row: Description) -> Match:
        """Without the same model, 60 points are the maximum, so only the same model must be compared."""
        found = [compare(row, p, v) for p in self.by_model.get((category.id, clean(row.model)), [])
                 for v in p.variants]
        return max(found, key=lambda m: m.points, default=Match(0, {}))
