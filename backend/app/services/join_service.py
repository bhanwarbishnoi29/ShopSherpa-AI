"""Operator decisions about shared products: joins, wrong joins, and corrections."""
import uuid
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import conflict, invalid, not_found
from app.core.permissions import Actor
from app.models import (AppUser, Category, FeedRun, MatchDecision, Merchant, Offer, OpsCase, Product,
                        ProductCorrection, Variant)
from app.schemas.catalogue import CorrectionIn
from app.services import audit_service, notification_service, quality_service
from app.services.catalogue_service import make_attribute, title_problem
from app.services.feed_publisher import Publisher
from app.services.feed_rows import ParsedRow

CORRECTABLE = ("name", "brand", "model", "description", "country_of_origin")


def decide(db: Session, decision_id: UUID, join: bool, note: str, operator: AppUser) -> MatchDecision:
    """70 to 89 points: join with the known product, or make a separate product. Then the offer goes on sale."""
    decision = db.scalar(select(MatchDecision).where(MatchDecision.id == decision_id).with_for_update(of=MatchDecision))
    if decision is None:
        raise not_found("Decision")
    if decision.status != "waiting":
        raise conflict("ALREADY_DECIDED", "This case is already decided")
    row = _row_from(db, decision)
    publisher = Publisher(db, decision.merchant, FeedRun(id=None, feed_id=None, changed_offers=0, waiting_rows=0))
    if row.sku in publisher.offers:
        raise conflict("OFFER_EXISTS", "The merchant already has an offer with this SKU")
    product = decision.product if join else publisher._new_product(row)
    variant = next((v for v in product.variants if join and v.colour == row.values["colour"]), None) \
        or publisher.add_variant(row, product)
    if variant.id in publisher.sold:
        raise conflict("OFFER_EXISTS", "The merchant already sells this product")
    offer = publisher.create_offer(row, variant)
    publisher.finish()
    decision.offer_id = offer.id
    decision.status, decision.decided_by_user_id, decision.note = "joined" if join else "separate", operator.id, note
    audit_service.record(db, Actor.user(operator), f"product.{decision.status}", "product", product.id,
                         {"points": decision.points, "note": note}, org_id=decision.merchant.org_id)
    db.flush()
    return decision


def _row_from(db: Session, decision: MatchDecision) -> ParsedRow:
    data = dict(decision.row)
    category = db.scalar(select(Category).where(Category.slug == data.pop("category")))
    row = ParsedRow(0, category=category)
    for item in data.pop("attributes"):
        attribute = make_attribute(item["name"], item["value"], category)
        attribute.source, attribute.status = item["source"], item["status"]
        row.attributes.append(attribute)
    data["updated_at"] = datetime.fromisoformat(data["updated_at"])
    data["area"] = tuple(data["area"]) if data["area"] else None
    row.values = data
    return row


def separate(db: Session, offer_id: UUID, note: str, operator: AppUser) -> Product:
    """A wrong join: give this offer its own product. Old orders keep the description they were made with."""
    offer = db.scalar(select(Offer).where(Offer.id == offer_id).with_for_update(of=Offer, key_share=True))
    if offer is None:
        raise not_found("Offer")
    old = offer.variant
    product = Product(id=uuid.uuid4(), category_id=old.product.category_id, category=old.product.category,
                      created_by_org_id=offer.merchant.org_id, brand=old.product.brand, model="", variants=[],
                      name=offer.title or old.product.name, description="")
    copy = Variant(id=uuid.uuid4(), sku=f"{old.sku[:60]}-{uuid.uuid4().hex[:6].upper()}", name=old.name, colour=old.colour,
                   attributes=[make_attribute(a.name, a.value, old.product.category) for a in old.attributes])
    product.variants.append(copy)
    product.quality_score, _ = quality_service.score(product)
    db.add(product)
    db.flush()
    offer.variant_id, offer.variant = copy.id, copy
    audit_service.record(db, Actor.user(operator), "product.separated", "product", product.id, {"note": note},
                         org_id=offer.merchant.org_id)
    return product


def propose(db: Session, product_id: UUID, merchant: Merchant, user: AppUser, data: CorrectionIn) -> ProductCorrection:
    product = db.get(Product, product_id)
    if product is None:
        raise not_found("Product")
    if data.field in CORRECTABLE:
        old = getattr(product, data.field)
        if data.field == "name" and (problem := title_problem(data.new_value)):
            raise invalid("INVALID_TITLE", f"Title: {problem}", "new_value")
    else:
        make_attribute(data.field, data.new_value, product.category)  # refuses unknown fields and wrong types
        old = next((str(a.value) for v in product.variants for a in v.attributes if a.name == data.field), "")
    row = ProductCorrection(product_id=product.id, merchant_id=merchant.id, field=data.field, old_value=str(old),
                            new_value=data.new_value, reason=data.reason, product=product, merchant=merchant)
    db.add(row)
    db.flush()
    audit_service.record(db, Actor.user(user), "correction.proposed", "product", product.id, {"field": data.field})
    return row


def report_image(db: Session, product_id: UUID, reason: str) -> None:
    """Anybody may say "this picture is mine". It is hidden until an operator has looked at it."""
    product = db.get(Product, product_id)
    if product is None or product.shown_image_id is None:
        raise not_found("Image")
    product.image_reported = True
    db.add(OpsCase(kind="image_report", product_id=product.id, title=f"Image reported: {product.title}"[:200], details=reason))
    db.flush()


def decide_image(db: Session, product_id: UUID, keep: bool, operator: AppUser) -> None:
    product = db.get(Product, product_id)
    if product is None or not product.image_reported:
        raise not_found("Report")
    old, product.image_reported = product.image_file_id, False
    if not keep:
        product.image_file_id = None
    for case in db.scalars(select(OpsCase).where(OpsCase.product_id == product.id, OpsCase.status == "open")):
        case.status, case.closing_note = "closed", "Image kept" if keep else "Image removed"
    audit_service.record(db, Actor.user(operator), f"image.{'kept' if keep else 'removed'}", "product", product.id,
                         {"file_id": old})


def decide_correction(db: Session, correction_id: UUID, accept: bool, operator: AppUser) -> ProductCorrection:
    row = db.scalar(select(ProductCorrection).where(ProductCorrection.id == correction_id)
                    .with_for_update(of=ProductCorrection))
    if row is None:
        raise not_found("Correction")
    if row.status != "waiting":
        raise conflict("ALREADY_DECIDED", "This correction is already decided")
    product = row.product
    if accept and row.field in CORRECTABLE:
        setattr(product, row.field, row.new_value)
    elif accept:
        for variant in product.variants:
            variant.attributes[:] = [a for a in variant.attributes if a.name != row.field]
            db.flush()
            attribute = make_attribute(row.field, row.new_value, product.category)
            attribute.source = "operator"
            variant.attributes.append(attribute)
    product.quality_score, _ = quality_service.score(product)
    row.status = "accepted" if accept else "rejected"
    audit_service.record(db, Actor.user(operator), f"correction.{row.status}", "product", product.id,
                         before={row.field: row.old_value}, after={row.field: row.new_value} if accept else None)
    notification_service.notify(db, row.merchant.org_id, "correction", f"Your correction for {product.name} was {row.status}")
    return row
