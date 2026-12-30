from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select

from app.core.config import get_settings
from app.core.errors import conflict, not_found
from app.core.permissions import DB, ActiveMerchant, Actor, MerchantOwner, MyMerchant, Seller
from app.db.session import system_scope
from app.models import Coupon, Offer, StoredFile
from app.repositories import orders as orders_repo
from app.schemas import catalogue as s
from app.schemas.checkout import CancelRequest, OrderOut, ReturnDecision, ReturnOut, ReturnReport, ShipRequest
from app.schemas.common import Page, PageParams
from app.services import audit_service, catalogue_service, export_service, merchant_service, order_service, return_service
from app.utils.paging import paginate

router = APIRouter(prefix="/merchant", tags=["Merchant portal"])
Paging = Annotated[PageParams, Depends()]


@router.get("/dashboard", response_model=s.MerchantDashboard)
def dashboard(merchant: MyMerchant, db: DB):
    return merchant_service.dashboard(db, merchant)


# ---- Business details and shop rules (owner only) ----
@router.get("/profile", response_model=s.MerchantOut)
def profile(merchant: MyMerchant, db: DB):
    return merchant_service.profile_out(db, merchant)


@router.post("/details", response_model=s.MerchantOut)
def submit_details(data: s.MerchantDetails, user: MerchantOwner, merchant: MyMerchant, db: DB):
    """Business details for the review by ShopSherpa. The GST number is checked with its check digit."""
    merchant_service.submit_details(db, merchant, user, data)
    db.commit()
    return merchant_service.profile_out(db, merchant)


@router.post("/documents", response_model=s.MerchantOut, status_code=201)
def add_document(data: s.DocumentOut, user: MerchantOwner, merchant: MyMerchant, db: DB):
    file = db.get(StoredFile, data.file_id)
    if file is None or file.kind != "merchant_document" or file.org_id != user.org_id:
        raise not_found("File")
    merchant_service.add_document(db, merchant, file, data.title)
    db.commit()
    return merchant_service.profile_out(db, merchant)


@router.put("/profile", response_model=s.MerchantOut)
def update_profile(data: s.MerchantUpdate, user: MerchantOwner, merchant: MyMerchant, db: DB):
    merchant_service.update_profile(db, merchant, user, data)
    db.commit()
    return merchant_service.profile_out(db, merchant)


@router.post("/{action}", response_model=s.MerchantOut)
def pause_or_resume(action: Literal["pause", "resume"], user: MerchantOwner, merchant: MyMerchant, db: DB):
    """A paused shop sells nothing new. Open orders must still be delivered."""
    merchant_service.set_paused(db, merchant, user, action == "pause")
    db.commit()
    return merchant_service.profile_out(db, merchant)


@router.post("/api-secret/new")
def create_api_secret(user: MerchantOwner, merchant: ActiveMerchant, db: DB) -> dict[str, str]:
    """For signing messages from the merchant's own system. The old one ends. It is shown once."""
    raw = merchant_service.new_api_secret(db, merchant, user)
    db.commit()
    return {"merchant_id": str(merchant.id), "api_secret": raw}


@router.get("/bank-account", response_model=list[s.BankAccountOut])
def bank_accounts(user: MerchantOwner, merchant: MyMerchant, db: DB):
    return merchant_service.bank_accounts(db, merchant)


@router.post("/bank-account/change", response_model=list[s.BankAccountOut])
def change_bank_account(data: s.BankAccountIn, user: MerchantOwner, merchant: ActiveMerchant, db: DB):
    """Needs a one-time code. A changed account is used only after 24 hours."""
    merchant_service.change_bank_account(db, merchant, user, data)
    db.commit()
    return merchant_service.bank_accounts(db, merchant)


@router.get("/coupons", response_model=list[s.CouponOut])
def coupons(merchant: MyMerchant, db: DB):
    return db.scalars(select(Coupon).where(Coupon.merchant_id == merchant.id).order_by(Coupon.code)).all()


@router.post("/coupons/new", response_model=s.CouponOut, status_code=201)
def create_coupon(data: s.CouponIn, user: MerchantOwner, merchant: ActiveMerchant, db: DB):
    if db.scalar(select(Coupon.id).where(Coupon.merchant_id == merchant.id, Coupon.code == data.code)):
        raise conflict("CODE_EXISTS", "You already have a code with this name")
    coupon = Coupon(merchant_id=merchant.id, **data.model_dump())
    db.add(coupon)
    db.commit()
    return coupon


@router.delete("/coupons/{coupon_id}", status_code=204)
def delete_coupon(coupon_id: UUID, user: MerchantOwner, merchant: MyMerchant, db: DB):
    coupon = db.scalar(select(Coupon).where(Coupon.id == coupon_id, Coupon.merchant_id == merchant.id))
    if coupon is None:
        raise not_found("Code")
    db.delete(coupon)
    db.commit()


# ---- Offers ----
def _offers_query(merchant):
    return select(Offer).where(Offer.merchant_id == merchant.id).order_by(Offer.merchant_sku)


@router.get("/offers", response_model=Page[s.MyOfferOut])
def my_offers(merchant: MyMerchant, db: DB, paging: Paging):
    rows, total = paginate(db, _offers_query(merchant), paging)
    return Page(items=[catalogue_service.my_offer_out(o) for o in rows], total=total, page=paging.page,
                page_size=paging.page_size)


@router.post("/offers/new", response_model=s.MyOfferOut, status_code=201)
def create_offer(data: s.OfferCreate, merchant: ActiveMerchant, user: Seller, db: DB):
    offer = catalogue_service.create_offer(db, merchant, user, data)
    db.commit()
    return catalogue_service.my_offer_out(offer)


@router.post("/offers/confirm-stock")
def confirm_stock(merchant: ActiveMerchant, user: Seller, db: DB) -> dict[str, int]:
    updated = catalogue_service.confirm_stock(db, merchant, user)
    db.commit()
    return {"updated": updated}


@router.put("/offers/{offer_id}", response_model=s.MyOfferOut)
def update_offer(offer_id: UUID, data: s.OfferFields, merchant: ActiveMerchant, user: Seller, db: DB):
    offer = catalogue_service.update_offer(db, merchant, user, offer_id, data)
    db.commit()
    return catalogue_service.my_offer_out(offer)


@router.get("/offers/export")
def export_offers(merchant: MyMerchant, user: Seller, db: DB):
    """The list in our feed format. It can be edited and uploaded again."""
    audit_service.exported(db, Actor.user(user), "offers", merchant.id)
    return Response(export_service.offers_csv(list(db.scalars(_offers_query(merchant)))), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="shopsherpa-feed.csv"'})


@router.get("/offers/channels.json")
def export_channels(merchant: MyMerchant, db: DB):
    """Structured data (schema.org) for the merchant's own website and other channels."""
    active = [o for o in db.scalars(_offers_query(merchant)) if o.status == "active"]
    return export_service.channel_json(active, get_settings().cors_origin_list[0])


# ---- Orders ----
def _order(db, order_id: UUID, merchant):
    return order_service.load(db, order_id, merchant_id=merchant.id, lock=True)


def _saved(db, order) -> OrderOut:
    db.commit()
    return order_service.to_out(db, order, for_merchant=True)


@router.get("/orders", response_model=Page[OrderOut])
def orders(merchant: MyMerchant, db: DB, paging: Paging, status: str | None = None, q: str | None = None,
           by_agent: bool = False, since: date | None = None):
    query = orders_repo.orders_query(merchant_id=merchant.id, status=status, text=q, by_agent=by_agent, since=since)
    rows, total = paginate(db, query, paging)
    return Page(items=[order_service.to_out(db, o, for_merchant=True) for o in rows], total=total, page=paging.page,
                page_size=paging.page_size)


@router.get("/orders.csv")
def orders_csv(merchant: MyMerchant, user: Seller, db: DB):
    audit_service.exported(db, Actor.user(user), "orders", merchant.id)
    rows = [order_service.to_out(db, o, for_merchant=True) for o in db.scalars(
        orders_repo.orders_query(merchant_id=merchant.id).limit(5000))]
    return Response(export_service.orders_csv(rows), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="orders.csv"'})


@router.get("/orders/{order_id}/packing-slip.pdf")
def packing_slip(order_id: UUID, merchant: MyMerchant, db: DB):
    out = order_service.to_out(db, order_service.load(db, order_id, merchant_id=merchant.id), for_merchant=True)
    return Response(export_service.packing_slip(out), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{out.order_no}-packing-slip.pdf"'})


@router.post("/orders/{order_id}/ship", response_model=OrderOut)
def ship(order_id: UUID, data: ShipRequest, merchant: MyMerchant, user: Seller, db: DB):
    """Needs a tracking number. Several parcels are possible."""
    order = _order(db, order_id, merchant)
    order_service.ship(db, order, data.carrier, data.tracking_no, data.last_parcel, Actor.user(user))
    return _saved(db, order)


@router.post("/orders/{order_id}/cancel", response_model=OrderOut)
def cancel_order(order_id: UUID, data: CancelRequest, merchant: MyMerchant, user: Seller, db: DB):
    order = _order(db, order_id, merchant)
    with system_scope(db):  # the payment belongs to the buyer
        order_service.cancel(db, order, data.reason, Actor.user(user), "merchant")
    return _saved(db, order)


@router.post("/orders/{order_id}/{step}", response_model=OrderOut)
def next_step(order_id: UUID, step: Literal["accept", "pack", "delivered"], merchant: MyMerchant, user: Seller, db: DB):
    order = _order(db, order_id, merchant)
    action = {"accept": order_service.accept, "pack": order_service.pack, "delivered": order_service.mark_delivered}[step]
    action(db, order, Actor.user(user))
    return _saved(db, order)


# ---- Returns ----
@router.get("/returns", response_model=list[ReturnOut])
def returns(merchant: MyMerchant, db: DB):
    with system_scope(db):  # to show the state of the refund
        return [order_service.return_out(db, r) for r in return_service.list_for_merchant(db, merchant.id)]


@router.get("/returns/reasons", response_model=list[ReturnReport])
def return_reasons(merchant: MyMerchant, db: DB):
    return return_service.by_reason(db, merchant.id)


@router.post("/returns/{return_id}", response_model=ReturnOut)
def decide_return(return_id: UUID, data: ReturnDecision, merchant: MyMerchant, user: Seller, db: DB):
    with system_scope(db):  # the query below still checks that the order belongs to this merchant
        request = return_service.decide(db, return_id, merchant.id, data.decision, data.note, Actor.user(user))
        out = order_service.return_out(db, request)
    db.commit()
    return out
