"""Database queries for the catalogue. No business rules here."""
from uuid import UUID

from sqlalchemy import Select, func, literal_column, or_, select
from sqlalchemy.orm import Session

from app.models import Category, DeliveryRule, Merchant, Offer, Product, ProductAttribute, Variant
from app.schemas.search import SearchFilters
from app.services.stock_service import oldest_visible


def categories(db: Session) -> list[Category]:
    return list(db.scalars(select(Category).order_by(Category.name)))


def brands(db: Session) -> list[str]:
    return list(db.scalars(select(Product.brand).where(Product.status == "active").distinct().order_by(Product.brand)))


def category_by_slug(db: Session, slug: str) -> Category | None:
    return db.scalar(select(Category).where(Category.slug == slug))


def category_and_children(db: Session, slugs: list[str]) -> set[str]:
    """'kitchen' also means mixers and kettles."""
    return set(db.scalars(select(Category.slug).where(or_(Category.slug.in_(slugs), Category.parent_slug.in_(slugs)))))


def products_query(category: str | None, text: str | None, org_id: UUID | None = None) -> Select:
    query = select(Product).join(Product.category).where(Product.status == "active")
    if category:
        query = query.where(or_(Category.slug == category, Category.parent_slug == category))
    if text:
        like = f"%{text}%"
        query = query.where(or_(Product.name.ilike(like), Product.brand.ilike(like), Product.model.ilike(like)))
    if org_id:
        query = query.where(Product.created_by_org_id == org_id)
    return query.order_by(Product.name)


def _public(query: Select, business: bool) -> Select:
    """What a buyer may see: active offers of active merchants, with stock counted in the last 72 hours.

    Prices without GST are business prices. Only company users see them.
    """
    query = query.where(Offer.status == "active", Merchant.status == "active", Offer.stock_updated_at > oldest_visible())
    return query if business else query.where(Offer.price_includes_gst)


def visible_offers(db: Session, variant_ids: list[UUID], business: bool = False) -> list[Offer]:
    return list(db.scalars(_public(select(Offer).join(Offer.merchant), business)
                           .where(Offer.variant_id.in_(variant_ids)).order_by(Offer.price_paise)))


_PRODUCT_WORDS = Product.brand + literal_column("' '") + Product.name + literal_column("' '") + Product.model  # ix_product_words
_COMPARE = {"=": lambda c, v: c == v, ">=": lambda c, v: c >= v, "<=": lambda c, v: c <= v}


def _category_ids(db: Session, condition) -> list[UUID]:
    return list(db.scalars(select(Category.id).where(condition)))


def matching_offers(db: Session, filters: SearchFilters, allowed_categories: set[str] | None = None,
                    business: bool = False, limit: int = 1000) -> list[Offer]:
    """First a small query finds the ids, then the complete rows are loaded. That stays fast with 30,000 offers."""
    query = _public(select(Offer.id).join(Offer.merchant).join(Offer.variant).join(Variant.product),
                    business).where(Product.status == "active")
    if filters.category:
        query = query.where(Product.category_id.in_(_category_ids(db, or_(
            Category.slug == filters.category, Category.parent_slug == filters.category))))
    if filters.sellers:
        query = query.where(Offer.merchant_id.in_(filters.sellers))
    if allowed_categories is not None:
        query = query.where(Product.category_id.in_(_category_ids(db, Category.slug.in_(allowed_categories))))
    for word in filters.keywords:
        like = f"%{word}%"
        # Two small lookups with their own index are much faster than one OR over two joined tables.
        in_product = select(Variant.id).join(Variant.product).where(_PRODUCT_WORDS.ilike(like))
        query = query.where(Offer.variant_id.in_(in_product.union(select(Variant.id).where(Variant.name.ilike(like)))))
    for attribute in filters.attributes:
        match = select(ProductAttribute.id).where(ProductAttribute.variant_id == Variant.id,
                                                  ProductAttribute.name == attribute.name)
        if isinstance(attribute.value, (int, float)):
            match = match.where(_COMPARE[attribute.op](ProductAttribute.value_num, attribute.value))
        else:
            match = match.where(func.lower(ProductAttribute.value_text) == attribute.value.lower())
        query = query.where(match.exists())
    ids = list(db.scalars(query.order_by(Offer.price_paise, Offer.id).limit(limit)))
    return list(db.scalars(select(Offer).where(Offer.id.in_(ids)).order_by(Offer.price_paise, Offer.id))) if ids else []


def delivery_rules(db: Session, merchant_ids: set[UUID]) -> dict[UUID, list[DeliveryRule]]:
    rules: dict[UUID, list[DeliveryRule]] = {m: [] for m in merchant_ids}
    for rule in db.scalars(select(DeliveryRule).where(DeliveryRule.merchant_id.in_(merchant_ids))):
        rules[rule.merchant_id].append(rule)
    return rules
