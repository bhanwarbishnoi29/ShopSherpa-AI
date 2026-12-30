"""Turn one mapped file row into checked values, or into a list of reasons why it was rejected."""
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.ai.rule_parser import find_attributes
from app.core.config import get_settings
from app.core.errors import AppError
from app.models import Category, ProductAttribute
from app.schemas.feeds import FieldInfo
from app.services.catalogue_service import make_attribute, title_problem
from app.services.match_service import Description, find_colour
from app.utils.money import rupees_to_paise
from app.utils.tax_ids import gtin_ok

FIELDS = [
    FieldInfo(name="sku", label="SKU", required=True),
    FieldInfo(name="title", label="Title", required=True),
    FieldInfo(name="category", label="Category", required=True),
    FieldInfo(name="price", label="Price with tax", required=True),
    FieldInfo(name="stock", label="Stock", required=True),
    FieldInfo(name="updated_at", label="Time of the stock count", required=True),
    FieldInfo(name="variant", label="Variant", required=False),
    FieldInfo(name="brand", label="Brand", required=False),
    FieldInfo(name="model", label="Model", required=False),
    FieldInfo(name="gtin", label="Barcode (GTIN)", required=False),
    FieldInfo(name="mrp", label="MRP", required=False),
    FieldInfo(name="description", label="Description", required=False),
    FieldInfo(name="pin_codes", label="Delivery area", required=False),
    FieldInfo(name="moq", label="Minimum order quantity", required=False),
    FieldInfo(name="gst_rate", label="GST %", required=False),
]
REQUIRED = [f.name for f in FIELDS if f.required]
_GUESSES = {
    "sku": ["merchantsku", "itemcode", "productcode", "code"],
    "title": ["productname", "itemname", "name", "product", "item"],
    "category": ["productcategory", "type", "kind"],
    "price": ["sellingprice", "priceinr", "rateincltax", "rate", "priceincltax"],
    "stock": ["qty", "quantity", "stockqty", "closingqty", "inventory", "available"],
    "updated_at": ["updated", "lastupdated", "stockdate", "asof", "countedat"],
    "variant": ["variantname", "option", "colour", "color"],
    "brand": ["make", "manufacturer"], "model": ["modelno", "modelnumber"], "gtin": ["barcode", "ean", "upc"],
    "mrp": ["mrpincltax", "maximumretailprice"], "description": ["details", "about"],
    "pin_codes": ["pincodes", "deliveryarea"], "moq": ["minqty", "minimumorder", "minorderqty"],
    "gst_rate": ["gst", "gstpercent", "tax"],
}
_LIMITS = {"sku": 64, "brand": 60, "model": 60, "variant": 120, "description": 5000}


def plain(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def all_fields(categories: list[Category]) -> list[FieldInfo]:
    """The standard fields plus every category attribute, as attr:<name>."""
    attributes = {f"attr:{n}": spec["label"] for c in categories for n, spec in c.attribute_schema.items()}
    return FIELDS + [FieldInfo(name=n, label=label, required=False) for n, label in sorted(attributes.items())]


def guess_mapping(columns: list[str], categories: list[Category]) -> dict[str, str]:
    by_plain = {plain(c): c for c in columns}
    mapping = {}
    for name, guesses in _GUESSES.items():
        column = next((by_plain[g] for g in [plain(name), *guesses] if g in by_plain), None)
        if column and column not in mapping.values():
            mapping[name] = column
    for category in categories:
        for name, spec in category.attribute_schema.items():
            column = by_plain.get(plain(name)) or by_plain.get(plain(spec["label"]))
            if column and column not in mapping.values():
                mapping[f"attr:{name}"] = column
    return mapping


@dataclass
class ParsedRow:
    number: int
    raw: dict[str, str] = field(default_factory=dict)
    values: dict = field(default_factory=dict)
    category: Category | None = None
    attributes: list[ProductAttribute] = field(default_factory=list)
    errors: list[tuple[str, str]] = field(default_factory=list)

    @property
    def sku(self) -> str:
        return self.values.get("sku", "")

    def description(self) -> Description:
        v = self.values
        return Description(v["title"], v["brand"], v["model"], v["colour"], {a.name: a.value for a in self.attributes})


def _whole_number(text: str) -> int | None:
    text = text.replace(",", "").removesuffix(".0")
    return int(text) if re.fullmatch(r"\d{1,9}", text) else None


def _decimal(text: str) -> float | None:
    text = re.sub(r"^(₹|rs\.?|inr)\s*", "", text.replace(",", ""), flags=re.I)
    return float(text) if re.fullmatch(r"-?\d{1,9}(\.\d{1,2})?", text) else None


def _time(text: str) -> datetime | None:
    """ISO 8601. Without a time zone it is read as Indian time."""
    try:
        value = datetime.fromisoformat(text)
    except ValueError:
        return None
    return value if value.tzinfo else value.replace(tzinfo=ZoneInfo(get_settings().business_timezone))


def _area(text: str) -> tuple[int, int] | None:
    match = re.fullmatch(r"([1-9]\d{5})(?:\s*(?:-|to|–)\s*([1-9]\d{5}))?", text)
    if not match:
        return None
    start, end = int(match[1]), int(match[2] or match[1])
    return (start, end) if start <= end else None


def parse_row(number: int, raw: dict[str, str], mapping: dict[str, str], categories: dict[str, Category],
              brands: dict[str, str], now: datetime) -> ParsedRow:
    row = ParsedRow(number, raw)
    text = {name: raw.get(column, "").strip() for name, column in mapping.items()}

    def reject(name: str, reason: str) -> None:
        row.errors.append((name, reason))

    row.values["sku"] = text.get("sku", "")[:64]
    for name in REQUIRED:
        if not text.get(name):
            reject(name, f"{next(f.label for f in FIELDS if f.name == name).lower()} is missing")
    if row.errors:
        return row
    for name, limit in _LIMITS.items():
        if len(text.get(name, "")) > limit:
            reject(name, f"{name} is longer than {limit} characters")
    if problem := title_problem(text["title"]):
        reject("title", problem)
    if re.search(r"<\s*script", text.get("description", ""), re.I):
        reject("description", "the description must not contain scripts")
    price, mrp = _decimal(text["price"]), _decimal(text["mrp"]) if text.get("mrp") else None
    if price is None:
        reject("price", f"'{text['price'][:40]}' is not a price")
    elif price <= 0:
        reject("price", "price must be above 0")
    elif mrp is not None and price > mrp:
        reject("price", "price above MRP")
    if text.get("mrp") and (mrp is None or mrp <= 0):
        reject("mrp", "MRP must be above 0")
    stock = _whole_number(text["stock"])
    if stock is None:
        reject("stock", f"'{text['stock'][:40]}' is not a whole number of 0 or more")
    updated_at = _time(text["updated_at"])
    if updated_at is None:
        reject("updated_at", "use a time such as 2026-12-15T09:00:00+05:30")
    elif updated_at > now + timedelta(minutes=5):
        reject("updated_at", "the time is in the future")
    moq = _whole_number(text.get("moq") or "1")
    if not moq:
        reject("moq", "the minimum order must be a whole number of 1 or more")
    gst = _decimal((text.get("gst_rate") or "18").rstrip("% "))
    if gst is None or not 0 <= gst <= 40:
        reject("gst_rate", "GST must be between 0 and 40")
    gtin = text.get("gtin") or None
    if gtin and not gtin_ok(gtin):
        reject("gtin", "a barcode has 8, 12, 13 or 14 digits and a right check digit")
    area = _area(text["pin_codes"]) if text.get("pin_codes") else None
    if text.get("pin_codes") and area is None:
        reject("pin_codes", "use one PIN code or an area such as 411001-411062")

    row.category = categories.get(plain(text["category"])) or categories.get(plain(text["category"]).removesuffix("s"))
    if row.category is None or not row.category.parent_slug:
        reject("category", f"unknown category '{text['category'][:60]}'")
    else:
        _read_attributes(row, text, reject)
    if not row.errors:
        row.values.update(
            title=text["title"], variant=text.get("variant") or "Standard", brand=_brand(text, brands),
            model=text.get("model", ""), gtin=gtin, colour=find_colour(text.get("variant", ""), text["title"]),
            description=text.get("description", ""), price_paise=rupees_to_paise(price),
            mrp_paise=rupees_to_paise(mrp) if mrp else None, stock=stock, updated_at=updated_at, moq=moq,
            gst_rate_bp=round(gst * 100), area=area)
    return row


def _brand(text: dict[str, str], brands: dict[str, str]) -> str:
    """The brand column, a known brand in the title, or the first word of the title."""
    if text.get("brand"):
        return brands.get(text["brand"].lower(), text["brand"])
    words = text["title"].split()
    return next((brands[w.lower()] for w in words if w.lower() in brands), words[0][:60])


def _read_attributes(row: ParsedRow, text: dict[str, str], reject) -> None:
    schema = row.category.attribute_schema
    for name, value in text.items():
        if name.startswith("attr:") and value and name[5:] in schema:
            try:
                attribute = make_attribute(name[5:], value.replace(",", ""), row.category)
                attribute.source, attribute.status = "feed", "confirmed"
                row.attributes.append(attribute)
            except AppError as exc:
                reject(name, exc.message)
    # Facts read from the title are only suggestions until the merchant confirms them.
    known = {a.name for a in row.attributes}
    found, _ = find_attributes(f"{text['title']} {text.get('variant', '')}".lower(), row.category)
    for item in found:
        if item.name not in known:
            attribute = make_attribute(item.name, item.value, row.category)
            attribute.source, attribute.status = "suggestion", "suggested"
            row.attributes.append(attribute)


def category_index(categories: list[Category]) -> dict[str, Category]:
    """Accept the slug, the name, or any synonym as the category value in a file."""
    index = {}
    for category in categories:
        for word in [category.slug, category.name, *category.synonyms]:
            if plain(word):
                index[plain(word)] = category
    return index
