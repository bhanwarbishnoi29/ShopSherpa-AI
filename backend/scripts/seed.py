"""Create the demonstration data. Safe to run again.

    python -m scripts.seed           create the data, or just mark demo stock as counted again
    python -m scripts.seed --reset   DELETE EVERYTHING in the database, then create the data
"""
import argparse
import sys
from datetime import timedelta

from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.crypto import blind_index, encrypt
from app.core.permissions import Actor
from app.core.security import hash_password, hash_token
from app.db.base import Base
from app.db.session import SessionLocal, set_scope
from app.models import (Address, AgentApp, AppUser, Category, DeliveryRule, Merchant, Offer, Organization, OrgBudget,
                        PriceHistory, PriceStep, Product, ReturnRule, Rfq, RfqDelivery, RfqLine, RfqSupplier, Variant)
from app.schemas.b2b import SupplierQuoteCreate
from app.services import quality_service, supplier_quote_service
from app.services.catalogue_service import make_attribute
from app.utils.money import rupees_to_paise as paise
from app.utils.numbers import next_number
from app.utils.time import business_date, utcnow
from scripts import demo_data as d


def reset(db: Session) -> None:
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    db.execute(text("RESET ROLE"))  # the application's own role may not empty tables
    db.execute(text(f"TRUNCATE {tables} CASCADE"))
    db.execute(text("SET LOCAL ROLE shopsherpa_app"))


def refresh_stock(db: Session) -> None:
    """Demo stock would become too old after three days. Mula Electricals keeps its old stock: that is part of the story."""
    for name, *rest in d.MERCHANTS.values():
        merchant = select(Merchant.id).where(Merchant.display_name == name, Merchant.organization.has(is_demo=True))
        db.execute(update(Offer).where(Offer.merchant_id.in_(merchant), Offer.feed_id.is_(None))
                   .values(stock_updated_at=utcnow() - timedelta(hours=rest[7])))


def create_categories(db: Session) -> dict[str, Category]:
    db.add_all(Category(slug=slug, name=name, synonyms=[], attribute_schema={}) for slug, name in d.PARENTS)
    rows = {slug: Category(slug=slug, parent_slug=parent, name=name, synonyms=words, attribute_schema=schema)
            for slug, parent, name, words, schema in d.CATEGORIES}
    db.add_all(rows.values())
    db.flush()
    return rows


def create_merchants(db: Session) -> dict[str, Merchant]:
    merchants = {}
    for key, (name, legal, gstin, city, pincode, about, b2b, history, _, return_days, return_cost, packing,
              rules) in d.MERCHANTS.items():
        org = Organization(name=name, kind="merchant", is_demo=True)
        db.add(org)
        db.flush()
        merchant = Merchant(
            org_id=org.id, organization=org, display_name=name, legal_name=legal, city=city, pincode=pincode, description=about,
            status="active", supplies_b2b=b2b, support_email=f"{key}@shopsherpa.demo", packing_days=packing,
            support_phone_encrypted=encrypt("+91 20 5550 0100"), address_encrypted=encrypt("1 Market Road"),
            gstin_encrypted=encrypt(gstin), gstin_index=blind_index(gstin) if gstin else None,
            history_orders=history[0], history_cancelled=history[1], history_late=history[2])
        db.add(merchant)
        db.flush()
        db.add(ReturnRule(merchant_id=merchant.id, window_days=return_days, return_cost_paise=paise(return_cost),
                          notes="Unused, in the original box"))
        db.add_all(DeliveryRule(merchant_id=merchant.id, pin_from=start, pin_to=end, charge_paise=paise(charge),
                                free_above_paise=paise(free) if free else None, days=days)
                   for start, end, charge, free, days in rules)
        merchants[key] = merchant
    return merchants


def create_users(db: Session, merchants: dict[str, Merchant]) -> dict[str, AppUser]:
    company = Organization(name=d.COMPANY, kind="business", is_demo=True)
    platform = Organization(name="ShopSherpa Platform", kind="platform", is_demo=True)
    db.add_all([company, platform])
    db.flush()
    db.add(OrgBudget(org_id=company.id, category=d.BUDGET[0], amount_paise=paise(d.BUDGET[1])))
    orgs = {"company": company, "platform": platform, **{k: m.organization for k, m in merchants.items()}}
    password_hash, users = hash_password(d.DEMO_PASSWORD), {}
    for name, full_name, role, org_key, limit in d.USERS:
        org = orgs.get(org_key)
        if org is None:
            org = Organization(name=full_name, kind="personal", is_demo=True)
            db.add(org)
            db.flush()
        users[name] = AppUser(org_id=org.id, organization=org, email=f"{name}@shopsherpa.demo", full_name=full_name,
                              role=role, password_hash=password_hash, spending_limit_paise=paise(limit),
                              pincode="411038" if role == "consumer" else None)
    db.add_all(users.values())
    db.flush()
    db.add_all(Address(org_id=users[n].org_id, user_id=users[n].id, label=label, pincode=pin, text_encrypted=encrypt(place))
               for n, (label, place, pin) in d.ADDRESSES.items())
    return users


def create_catalogue(db: Session, categories, merchants) -> None:
    variants: dict[str, Variant] = {}
    for slug, brand, model, name, description, rows in d.PRODUCTS:
        category = categories[slug]
        product = Product(category_id=category.id, category=category, created_by_org_id=merchants["sahyadri"].org_id,
                          name=name, brand=brand, model=model, description=description, is_demo=True)
        product.variants = [Variant(sku=sku, name=variant, colour=colour, gtin=gtin, attributes=[
            make_attribute(n, v, category) for n, v in attributes.items()]) for sku, variant, colour, gtin, attributes in rows]
        product.quality_score, _ = quality_service.score(product)
        db.add(product)
        variants.update({v.sku: v for v in product.variants})
    db.flush()

    def counted(key: str):
        return utcnow() - timedelta(hours=d.MERCHANTS[key][8])

    for key, sku, price, mrp, stock in d.OFFERS:
        offer = Offer(merchant_id=merchants[key].id, variant_id=variants[sku].id, merchant_sku=sku, price_paise=paise(price),
                      mrp_paise=paise(mrp), stock_qty=stock, reserved_qty=0, stock_updated_at=counted(key),
                      title=variants[sku].product.title)
        db.add(offer)
        db.flush()
        # An invented price history, so the chart on the product page has something to show.
        db.add_all(PriceHistory(offer_id=offer.id, price_paise=paise(round(price * factor)),
                                created_at=utcnow() - timedelta(days=days))
                   for days, factor in ((60, 1.12), (35, 1.06), (14, 1.09), (0, 1)))
    for key, price, moq, steps in d.B2B_OFFERS:
        offer = Offer(merchant_id=merchants[key].id, variant_id=variants["ARA-BL20"].id, merchant_sku="ARA-BL20-BULK",
                      title="BrightLine 20 W LED Batten", price_paise=paise(price), price_includes_gst=False, moq=moq,
                      stock_qty=5000, reserved_qty=0, stock_updated_at=counted(key))
        offer.price_steps = [PriceStep(min_qty=q, unit_price_paise=paise(p)) for q, p in steps]
        db.add(offer)
        db.flush()
        db.add(PriceHistory(offer_id=offer.id, price_paise=offer.price_paise))


def create_rfqs(db: Session, merchants, users) -> None:
    """The PRD's request with three answers from five suppliers, and one that is still sealed."""
    requester = users["requester"]

    def make(title: str, places: list[tuple], deadline_days: float) -> Rfq:
        deadline = utcnow() + timedelta(days=deadline_days)
        rfq = Rfq(rfq_no=next_number(db, "RFQ"), org_id=requester.org_id, created_by_user_id=requester.id, title=title,
                  status="open", deliver_to=places[0][1], required_days=12, required_by=business_date(deadline) + timedelta(days=12),
                  deadline_at=deadline, budget_category=d.BUDGET[0], is_demo=True,
                  line=RfqLine(description="LED batten 20 W", quantity=sum(p[2] for p in places), specifications="\n".join(d.RFQ_FACTS)),
                  deliveries=[RfqDelivery(label=x, pincode=p, quantity=q) for x, p, q in places],
                  suppliers=[RfqSupplier(merchant_id=merchants[k].id) for k in ("s1", "s2", "s3", "s4", "s5")])
        db.add(rfq)
        db.flush()
        return rfq

    def answer(rfq: Rfq, key: str) -> None:
        unit, freight, days, warranty = d.RFQ_QUOTES[key]
        user, merchant = users[f"supplier{key[1]}"], merchants[key]
        set_scope(db, merchant.org_id, merchant.id, system=True)  # sealed prices can only be written by their supplier
        supplier_quote_service.submit(db, rfq.id, merchant, SupplierQuoteCreate(
            pack_price_paise=paise(unit), offered_quantity=rfq.line.quantity, freight_paise=paise(freight), delivery_days=days,
            warranty_months=warranty, valid_until=business_date(rfq.deadline_at) + timedelta(days=30)), Actor.user(user))
        db.flush()

    done = make("500 LED battens for three warehouses", d.RFQ_PLACES, 1)
    for key in d.RFQ_QUOTES:
        answer(done, key)
    set_scope(db, system=True)
    done.status, done.deadline_at = "closed", utcnow() - timedelta(hours=1)
    done.required_by = business_date(done.deadline_at) + timedelta(days=12)
    db.flush()

    answer(make("120 LED battens for the Pune office", [("Office Pune", "411057", 120)], 5), "s1")
    set_scope(db, system=True)


def create_agents(db: Session) -> None:
    db.add(AgentApp(name="Mitra", developer="ShopSherpa demo team", contact_email="mitra@shopsherpa.demo",
                    description="Shopping assistant that finds offers and prepares purchases. A test program, not a real service.",
                    privacy_url="https://example.com/mitra/privacy", redirect_uri=d.MITRA_CALLBACK, status="approved",
                    client_id=d.MITRA_CLIENT_ID, client_secret_hash=hash_token(d.MITRA_CLIENT_SECRET)))
    db.add(AgentApp(name="QuickBuy Bot", developer="Example Labs", contact_email="hello@quickbuy.example",
                    description="Sample application that is waiting for the operator's review.", status="pending",
                    privacy_url="https://example.com/quickbuy/privacy", redirect_uri="https://example.com/quickbuy/callback",
                    client_id="quickbuy-demo", client_secret_hash=hash_token("not-usable-until-approved")))


def create_all(db: Session) -> None:
    set_scope(db, system=True)
    categories, merchants = create_categories(db), create_merchants(db)
    users = create_users(db, merchants)
    create_catalogue(db, categories, merchants)
    create_rfqs(db, merchants, users)
    create_agents(db)
    db.flush()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reset", action="store_true", help="delete ALL data first")
    args = parser.parse_args()
    if get_settings().is_production:
        sys.exit("Refusing to create demo accounts in production")
    with SessionLocal() as db:
        set_scope(db, system=True)
        if args.reset:
            reset(db)
        if db.scalar(select(Category.id).limit(1)):
            refresh_stock(db)
            message = "Demo data already exists. Demo stock is marked as counted again."
            if not db.scalar(select(AppUser.id).where(AppUser.email == "catalogue@shopsherpa.demo")):
                message += "\nThis is the older demo data. For the new example data run ./scripts/reset-db.sh"
        else:
            create_all(db)
            message = "Demo data created."
        db.commit()
    print(message)
    print(f"Sign in with <name>@shopsherpa.demo and the password {d.DEMO_PASSWORD}")
    print("Names:", ", ".join(u[0] for u in d.USERS))


if __name__ == "__main__":
    main()
