from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.ai.helpers import suggest_attributes
from app.core.errors import forbidden, not_found
from app.core.permissions import DB, ActiveMerchant, CurrentUser, OptionalUser, Seller
from app.models import Offer, PriceHistory, Product, StoredFile
from app.repositories import catalogue as repo
from app.schemas import catalogue as s
from app.schemas.common import Page, PageParams, Pincode, Quantity
from app.schemas.search import OfferResult
from app.services import catalogue_service as service
from app.services import pricing_service as pricing
from app.services import join_service, search_service
from app.services.merchant_service import return_rule_text
from app.services.reliability_service import reliability_for
from app.utils.paging import paginate

router = APIRouter(tags=["Catalogue"])
Paging = Annotated[PageParams, Depends()]


@router.get("/categories", response_model=list[s.CategoryOut])
def categories(db: DB):
    return repo.categories(db)


@router.get("/products", response_model=Page[s.ProductOut])
def products(db: DB, user: OptionalUser, paging: Paging, category: str | None = None,
             q: Annotated[str | None, Query(max_length=100)] = None, mine: bool = False):
    org_id = user.org_id if mine and user else None
    rows, total = paginate(db, repo.products_query(category, q, org_id), paging)
    return Page(items=service.list_out(db, rows, user), total=total, page=paging.page, page_size=paging.page_size)


@router.get("/products/{product_id}", response_model=s.ProductDetail)
def product_detail(product_id: UUID, db: DB, user: OptionalUser, quantity: Quantity = 1,
                   pincode: Pincode | None = None):
    return service.detail(db, product_id, user, quantity, pincode)


@router.get("/products/{product_id}/substitutes", response_model=list[s.ProductOut])
def substitutes(product_id: UUID, db: DB, user: OptionalUser):
    return service.list_out(db, service.substitutes(db, product_id), user)


@router.post("/products", response_model=s.ProductOut, status_code=201)
def create_product(data: s.ProductCreate, user: Seller, merchant: ActiveMerchant, db: DB):
    product = service.create_product(db, user, data)
    db.commit()
    return service.list_out(db, [product], user)[0]


@router.patch("/products/{product_id}", response_model=s.ProductOut)
def update_product(product_id: UUID, data: s.ProductUpdate, user: CurrentUser, db: DB):
    product = service.update_product(db, product_id, user, data)
    db.commit()
    return service.list_out(db, [product], user)[0]


@router.post("/products/{product_id}/suggest-facts")
def suggest_facts(product_id: UUID, user: Seller, db: DB) -> dict[str, list[str]]:
    """Reads missing facts from the text. They are marked "not confirmed by seller" until somebody confirms them."""
    product = _my_product(db, product_id, user)
    added = suggest_attributes(db, product, user.org_id)
    db.commit()
    return {"suggested": added}


@router.post("/products/{product_id}/confirm-facts", response_model=s.ProductOut)
def confirm_facts(product_id: UUID, user: Seller, db: DB):
    product = service.confirm_attributes(db, product_id, user)
    db.commit()
    return service.list_out(db, [product], user)[0]


@router.put("/products/{product_id}/image", response_model=s.ProductOut)
def set_image(product_id: UUID, data: s.ImageIn, user: Seller, db: DB):
    product, file = _my_product(db, product_id, user), db.get(StoredFile, data.file_id)
    if file is None or file.kind != "product_image" or file.org_id != user.org_id:
        raise not_found("Image")
    product.image_file_id = file.id
    db.commit()
    return service.list_out(db, [product], user)[0]


@router.post("/products/{product_id}/corrections", status_code=201)
def propose_correction(product_id: UUID, data: s.CorrectionIn, user: Seller, merchant: ActiveMerchant, db: DB) -> dict[str, str]:
    """For a shared product that another seller created. An operator decides."""
    row = join_service.propose(db, product_id, merchant, user, data)
    db.commit()
    return {"status": row.status}


@router.post("/products/{product_id}/report-image", status_code=204)
def report_image(product_id: UUID, data: s.NoteIn, user: CurrentUser, db: DB):
    """"This picture belongs to me": it is hidden until an operator has checked it."""
    join_service.report_image(db, product_id, data.note)
    db.commit()


def _my_product(db, product_id: UUID, user) -> Product:
    product = db.get(Product, product_id)
    if product is None:
        raise not_found("Product")
    if not service.can_edit(product, user):
        raise forbidden("This product was created by another company. Propose a correction instead")
    return product


def _visible_offer(db, offer_id: UUID) -> Offer:
    offer = db.get(Offer, offer_id)
    if offer is None or offer.status != "active" or offer.merchant.status != "active":
        raise not_found("Offer")
    return offer


def _rule(db, offer: Offer, pincode: str | None):
    rules = repo.delivery_rules(db, {offer.merchant_id})[offer.merchant_id]
    return pricing.find_delivery_rule(rules, pincode, offer) if pincode else None


@router.get("/offers/{offer_id}", response_model=OfferResult)
def get_offer(offer_id: UUID, db: DB, quantity: Quantity = 1, pincode: Pincode | None = None):
    offer = _visible_offer(db, offer_id)
    reliability = reliability_for(db, [offer.merchant])[offer.merchant_id]
    returns = {offer.merchant_id: return_rule_text(db, offer.merchant_id)[1]}
    return search_service.build_result(offer, quantity, _rule(db, offer, pincode), reliability, returns)


@router.get("/offers/{offer_id}/price", response_model=s.PriceCheckOut)
def price_check(offer_id: UUID, db: DB, pincode: Pincode, quantity: Quantity = 1):
    """Full price breakdown for a quantity, with bulk steps, freight and GST."""
    offer = _visible_offer(db, offer_id)
    price, cheaper = pricing.price_offer(offer, quantity, _rule(db, offer, pincode)), pricing.cheaper_quantity(offer, quantity)
    return s.PriceCheckOut(unit_price_paise=pricing.unit_price_for(offer, quantity), quantity=quantity,
                           goods_paise=price.goods_paise, delivery_paise=price.delivery_paise,
                           before_gst_paise=price.before_gst_paise, gst_added_paise=price.gst_added_paise,
                           gst_included_paise=price.gst_included_paise, total_paise=price.total_paise,
                           cheaper_quantity=cheaper[0] if cheaper else None,
                           cheaper_goods_paise=cheaper[1] if cheaper else None)


@router.get("/offers/{offer_id}/price-history", response_model=list[s.PricePoint])
def price_history(offer_id: UUID, db: DB):
    _visible_offer(db, offer_id)
    return db.scalars(select(PriceHistory).where(PriceHistory.offer_id == offer_id)
                      .order_by(PriceHistory.created_at).limit(200)).all()
