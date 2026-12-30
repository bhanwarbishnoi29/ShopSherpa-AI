"""Shared products and each merchant's own offers."""
import re
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.core.errors import AppError, conflict, forbidden, invalid, not_found
from app.core.permissions import Actor
from app.models import (AppUser, Category, Merchant, Offer, PriceHistory, PriceStep, Product, ProductAttribute, Variant)
from app.repositories import catalogue as repo
from app.schemas import catalogue as s
from app.services import audit_service, pricing_service, quality_service, search_service
from app.services import stock_service as stock
from app.services.match_service import find_colour
from app.services.reliability_service import reliability_for
from app.utils.tax_ids import gtin_ok
from app.utils.time import utcnow

_ADVERTISING = re.compile(r"\b(best|cheapest|guaranteed|no\.? ?1|offer|sale|discount)\b.*!|!!|free!!?", re.I)


def title_problem(title: str) -> str | None:
    if not 10 <= len(title) <= 150:
        return "use 10 to 150 characters"
    return "leave out advertising such as 'BEST!!!'" if _ADVERTISING.search(title) else None


def make_attribute(name: str, value, category: Category) -> ProductAttribute:
    """Check one attribute against the category's list and store it with the right type."""
    spec = category.attribute_schema.get(name)
    if spec is None:
        raise invalid("UNKNOWN_ATTRIBUTE", f"'{name}' is not an attribute of {category.name}", name)
    if spec["type"] == "number":
        try:
            return ProductAttribute(name=name, value_num=float(value), source="merchant", status="confirmed")
        except (TypeError, ValueError):
            raise invalid("INVALID_ATTRIBUTE", f"{spec['label']} must be a number", name) from None
    text = str(value).strip()
    options = spec.get("options")
    if options:
        text = next((o for o in options if o.lower() == text.lower()), None)
        if text is None:
            raise invalid("INVALID_ATTRIBUTE", f"{spec['label']} must be one of: {', '.join(options)}", name)
    return ProductAttribute(name=name, value_text=text, source="merchant", status="confirmed")


def leaf_category(db: Session, slug: str) -> Category:
    category = repo.category_by_slug(db, slug)
    if category is None or not category.parent_slug:
        raise invalid("UNKNOWN_CATEGORY", "Choose the lowest category level", "category_slug")
    return category


def create_product(db: Session, user: AppUser, data: s.ProductCreate) -> Product:
    category = leaf_category(db, data.category_slug)
    if problem := title_problem(data.name):
        raise invalid("INVALID_TITLE", f"Title: {problem}", "name")
    if db.scalar(select(Product.id).where(Product.category_id == category.id, func.lower(Product.brand) == data.brand.lower(),
                                          func.lower(Product.name) == data.name.lower())):
        raise conflict("PRODUCT_EXISTS", "This product is already in the catalogue. Add your offer to it instead")
    for v in data.variants:
        if v.gtin and not gtin_ok(v.gtin):
            raise invalid("INVALID_GTIN", "A barcode has 8, 12, 13 or 14 digits and a right check digit", "gtin")
        same = Variant.sku == v.sku
        if db.scalar(select(Variant.id).where(same | (Variant.gtin == v.gtin) if v.gtin else same)):
            raise conflict("SKU_EXISTS", "A variant with this SKU or barcode already exists")
    product = Product(category_id=category.id, category=category, created_by_org_id=user.org_id, name=data.name,
                      brand=data.brand, model=data.model, description=data.description,
                      country_of_origin=data.country_of_origin)
    product.variants = [Variant(sku=v.sku, name=v.name, gtin=v.gtin, colour=find_colour(v.name),
                                attributes=[make_attribute(n, x, category) for n, x in v.attributes.items()])
                        for v in data.variants]
    product.quality_score, _ = quality_service.score(product)
    db.add(product)
    db.flush()
    audit_service.record(db, Actor.user(user), "product.created", "product", product.id, {"name": product.name})
    return product


def can_edit(product: Product, user: AppUser | None) -> bool:
    return bool(user) and (user.role == "operator" or (product.created_by_org_id == user.org_id and user.role in
                                                       ("merchant", "catalogue_manager", "supplier")))


def update_product(db: Session, product_id: UUID, user: AppUser, data: s.ProductUpdate) -> Product:
    product = db.get(Product, product_id)
    if product is None:
        raise not_found("Product")
    if not can_edit(product, user):
        raise forbidden("Another merchant created this product. Propose a correction instead")
    if data.name and (problem := title_problem(data.name)):
        raise invalid("INVALID_TITLE", f"Title: {problem}", "name")
    changes = data.model_dump(exclude={"version"}, exclude_none=True)
    if product.version != data.version:
        raise _changed(product)
    before = {f: getattr(product, f) for f in changes}
    for name, value in changes.items():
        setattr(product, name, value)
    product.quality_score, _ = quality_service.score(product)
    try:
        db.flush()  # SQLAlchemy also checks the version number in the UPDATE itself
    except StaleDataError:
        raise _changed(product) from None
    audit_service.record(db, Actor.user(user), "product.changed", "product", product.id, before=before, after=changes)
    return product


def _changed(product: Product) -> AppError:
    return conflict("CHANGED_BY_SOMEONE_ELSE", "This product was changed since you opened it. Reload and try again",
                    {"version": product.version})


def confirm_attributes(db: Session, product_id: UUID, user: AppUser) -> Product:
    """The merchant checked the suggested facts and they are right."""
    product = db.get(Product, product_id)
    if product is None:
        raise not_found("Product")
    if not can_edit(product, user):
        raise forbidden("Only the merchant who created this product can confirm its facts")
    names = []
    for variant in product.variants:
        for attribute in variant.attributes:
            if attribute.status == "suggested":
                attribute.status, attribute.source = "confirmed", "merchant"
                names.append(attribute.name)
    product.quality_score, _ = quality_service.score(product)
    audit_service.record(db, Actor.user(user), "product.facts_confirmed", "product", product.id, {"facts": names})
    db.flush()
    return product


def variant_out(v: Variant) -> s.VariantOut:
    return s.VariantOut(id=v.id, sku=v.sku, name=v.name, gtin=v.gtin, attributes={a.name: a.value for a in v.attributes},
                        facts=[s.FactOut(name=a.name, value=a.value, source=a.source, status=a.status)
                               for a in v.attributes])


def product_out(product: Product, offers: list[Offer], user: AppUser | None) -> dict:
    _, issues = quality_service.score(product)
    return dict(
        id=product.id, name=product.name, brand=product.brand, model=product.model, description=product.description,
        country_of_origin=product.country_of_origin, image_file_id=product.shown_image_id,
        category=product.category.slug, category_name=product.category.name, status=product.status,
        quality_score=product.quality_score, quality_issues=issues, is_demo=product.is_demo, version=product.version,
        can_edit=can_edit(product, user), offer_count=len(offers),
        from_price_paise=min((o.price_paise for o in offers), default=None),
        variants=[variant_out(v) for v in product.variants])


def is_business(user: AppUser | None) -> bool:
    return user is not None and user.role in ("requester", "approver")


def list_out(db: Session, products: list[Product], user: AppUser | None) -> list[s.ProductOut]:
    offers = repo.visible_offers(db, [v.id for p in products for v in p.variants], is_business(user))
    return [s.ProductOut(**product_out(p, [o for o in offers if o.variant.product_id == p.id], user)) for p in products]


def detail(db: Session, product_id: UUID, user: AppUser | None, quantity: int, pincode: str | None) -> s.ProductDetail:
    from app.services.merchant_service import return_rule_text
    product = db.get(Product, product_id)
    if product is None or (product.status != "active" and not can_edit(product, user)):
        raise not_found("Product")
    offers = repo.visible_offers(db, [v.id for v in product.variants], is_business(user))
    rules = repo.delivery_rules(db, {o.merchant_id for o in offers})
    reliability = reliability_for(db, [o.merchant for o in offers])
    returns = {o.merchant_id: return_rule_text(db, o.merchant_id)[1] for o in offers}
    results = []
    for offer in offers:
        rule = pricing_service.find_delivery_rule(rules[offer.merchant_id], pincode, offer) if pincode else None
        result = search_service.build_result(offer, quantity, rule, reliability[offer.merchant_id], returns)
        if pincode and rule is None:
            result.can_quote = False
        results.append(result)
    return s.ProductDetail(**product_out(product, offers, user), offers=search_service.rank(results, None))


def substitutes(db: Session, product_id: UUID, limit: int = 4) -> list[Product]:
    """Same category, on sale, and closest in the numbers that describe the product (for example watts)."""
    product = db.get(Product, product_id)
    if product is None:
        raise not_found("Product")
    others = db.scalars(select(Product).where(
        Product.category_id == product.category_id, Product.id != product.id, Product.status == "active",
        select(Offer.id).join(Variant).join(Merchant, Merchant.id == Offer.merchant_id).where(
            Variant.product_id == Product.id, Offer.status == "active", Merchant.status == "active",
            Offer.stock_updated_at > stock.oldest_visible(), Offer.stock_qty > Offer.reserved_qty).exists())).all()

    def numbers(p: Product) -> dict[str, float]:
        return {a.name: float(a.value_num) for a in p.variants[0].attributes if a.value_num} if p.variants else {}

    wanted, schema = numbers(product), product.category.attribute_schema

    def distance(p: Product) -> float:
        """Relative difference per attribute. The category's main (required) attributes count three times."""
        have = numbers(p)
        return sum((3 if schema[n].get("required") else 1) * (abs(have[n] - v) / v if n in have else 1)
                   for n, v in wanted.items())

    return sorted(others, key=lambda p: (distance(p), p.name))[:limit]


# ---- Offers ----
def _apply(offer: Offer, data: s.OfferFields) -> None:
    if data.stock_qty < offer.reserved_qty:
        raise conflict("STOCK_BELOW_RESERVED", f"{offer.reserved_qty} units are held by open quotes. Stock cannot be "
                                               "set lower until those quotes finish")
    for name in ("price_paise", "mrp_paise", "stock_qty", "moq", "gst_rate_bp", "price_includes_gst", "status"):
        setattr(offer, name, getattr(data, name))
    offer.stock_updated_at, offer.held_price_paise, offer.missing_runs = utcnow(), None, 0


def _set_steps(db: Session, offer: Offer, data: s.OfferFields) -> None:
    offer.price_steps.clear()
    db.flush()  # delete the old steps before adding new ones with the same quantity
    offer.price_steps.extend(PriceStep(min_qty=x.min_qty, unit_price_paise=x.unit_price_paise)
                             for x in data.price_steps)
    db.flush()


def create_offer(db: Session, merchant: Merchant, user: AppUser, data: s.OfferCreate) -> Offer:
    variant = db.get(Variant, data.variant_id)
    if variant is None:
        raise not_found("Variant")
    taken = db.scalar(select(func.count()).select_from(Offer).where(
        Offer.merchant_id == merchant.id,
        (Offer.variant_id == data.variant_id) | (Offer.merchant_sku == data.merchant_sku)))
    if taken:
        raise conflict("OFFER_EXISTS", "You already have an offer for this variant or with this SKU")
    offer = Offer(merchant_id=merchant.id, variant_id=data.variant_id, merchant_sku=data.merchant_sku, reserved_qty=0,
                  title=variant.product.name)
    _apply(offer, data)
    db.add(offer)
    db.flush()
    _set_steps(db, offer, data)
    db.add(PriceHistory(offer_id=offer.id, price_paise=offer.price_paise))
    audit_service.record(db, Actor.user(user), "offer.created", "offer", offer.id, {"price_paise": offer.price_paise})
    return offer


def update_offer(db: Session, merchant: Merchant, user: AppUser, offer_id: UUID, data: s.OfferFields) -> Offer:
    offer = my_offer(db, merchant, offer_id, lock=True)
    before = {"price_paise": offer.price_paise, "stock_qty": offer.stock_qty, "status": offer.status}
    _apply(offer, data)
    _set_steps(db, offer, data)
    if offer.price_paise != before["price_paise"]:
        db.add(PriceHistory(offer_id=offer.id, price_paise=offer.price_paise))
    after = {k: getattr(offer, k) for k in before}
    audit_service.record(db, Actor.user(user), "offer.changed", "offer", offer.id,
                         before={k: v for k, v in before.items() if after[k] != v},
                         after={k: v for k, v in after.items() if before[k] != v})
    return offer


def my_offer(db: Session, merchant: Merchant, offer_id: UUID, *, lock: bool = False) -> Offer:
    query = select(Offer).where(Offer.id == offer_id, Offer.merchant_id == merchant.id)
    if lock:
        query = query.with_for_update(of=Offer, key_share=True).execution_options(populate_existing=True)
    offer = db.scalar(query)
    if offer is None:
        raise not_found("Offer")
    return offer


def confirm_stock(db: Session, merchant: Merchant, user: AppUser) -> int:
    """The merchant checked the shelves and the numbers are right."""
    offers = list(db.scalars(select(Offer).where(Offer.merchant_id == merchant.id).order_by(Offer.id)
                             .with_for_update(of=Offer, key_share=True)))
    for offer in offers:
        offer.stock_updated_at = utcnow()
    audit_service.record(db, Actor.user(user), "stock.confirmed", "merchant", merchant.id, {"offers": len(offers)})
    return len(offers)


def my_offer_out(offer: Offer) -> s.MyOfferOut:
    product = offer.variant.product
    fields = {c: getattr(offer, c) for c in (
        "id", "variant_id", "merchant_sku", "price_paise", "mrp_paise", "held_price_paise", "stock_qty", "reserved_qty",
        "moq", "gst_rate_bp", "price_includes_gst", "status", "stock_updated_at")}
    return s.MyOfferOut(**fields, product_id=product.id, title=f"{product.title} ({offer.variant.name})",
                        price_steps=[s.PriceStepIn(min_qty=x.min_qty, unit_price_paise=x.unit_price_paise)
                                     for x in offer.price_steps],
                        stock_freshness=stock.freshness(offer.stock_updated_at))
