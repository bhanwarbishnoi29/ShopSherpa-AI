"""Merchant onboarding, delivery and return rules, bank account, and the task list."""
import secrets
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.crypto import blind_index, decrypt, encrypt
from app.core.errors import conflict, invalid, not_found
from app.core.permissions import Actor
from app.core.security import new_token
from app.db.session import system_scope
from app.models import (AppUser, CustomerOrder, DeliveryRule, Merchant, MerchantBankAccount, MerchantDocument, Offer,
                        OpsCase, Product, ReturnRequest, ReturnRule, StoredFile)
from app.schemas import catalogue as s
from app.services import audit_service, code_service, notification_service
from app.services import stock_service as stock
from app.services.reliability_service import Reliability, reliability_for
from app.utils.money import format_inr
from app.utils.tax_ids import gstin_problem
from app.utils.time import business_today, utcnow

BANK_WAIT = timedelta(hours=24)


def submit_details(db: Session, merchant: Merchant, user: AppUser, data: s.MerchantDetails) -> None:
    """registered -> details_complete -> under_review. Automatic checks mark what the operator should look at."""
    if merchant.status not in ("registered", "details_complete", "under_review"):
        raise conflict("ALREADY_REVIEWED", "Your business details are already approved. Ask support to change them")
    flags = []
    if data.gstin:
        gstin = data.gstin.upper()
        if problem := gstin_problem(gstin):
            raise invalid("INVALID_GSTIN", problem, "gstin")
        merchant.gstin_encrypted, merchant.gstin_index = encrypt(gstin), blind_index(gstin)
        if db.scalar(select(Merchant.id).where(Merchant.gstin_index == merchant.gstin_index, Merchant.id != merchant.id)):
            flags.append("This GST number is already used by another merchant")
    else:
        flags.append("No GST number")
    if data.legal_name.strip().lower() != data.trade_name.strip().lower():
        flags.append("Trade name and legal name are different")
    if not db.scalar(select(MerchantDocument.id).where(MerchantDocument.merchant_id == merchant.id).limit(1)):
        flags.append("No document uploaded")
    merchant.legal_name, merchant.display_name = data.legal_name, data.trade_name
    merchant.address_encrypted, merchant.support_phone_encrypted = encrypt(data.address), encrypt(data.support_phone)
    merchant.city, merchant.pincode, merchant.review_flags = data.city, data.pincode, flags
    merchant.status, merchant.review_note = "under_review", None
    if any("already used" in f for f in flags):
        db.add(OpsCase(kind="gst_repeated", merchant_id=merchant.id, title=f"GST number used twice: {data.trade_name}",
                       details="It may be a second branch or misuse"))
    audit_service.record(db, Actor.user(user), "merchant.details_submitted", "merchant", merchant.id, {"flags": flags})


def add_document(db: Session, merchant: Merchant, file: StoredFile, title: str) -> None:
    db.add(MerchantDocument(merchant_id=merchant.id, file_id=file.id, title=title))
    db.flush()


def set_paused(db: Session, merchant: Merchant, user: AppUser, paused: bool) -> None:
    """Offers disappear at once. Open orders must still be delivered."""
    if merchant.status not in ("active", "paused"):
        raise conflict("NOT_ACTIVE", "Only an active shop can be paused")
    merchant.status = "paused" if paused else "active"
    audit_service.record(db, Actor.user(user), f"merchant.{merchant.status}", "merchant", merchant.id)


def update_profile(db: Session, merchant: Merchant, user: AppUser, data: s.MerchantUpdate) -> None:
    merchant.display_name, merchant.description = data.display_name, data.description
    merchant.support_email, merchant.packing_days = data.support_email, data.packing_days
    merchant.support_phone_encrypted = encrypt(data.support_phone)
    returns = db.scalar(select(ReturnRule).where(ReturnRule.merchant_id == merchant.id))
    if returns is None:
        returns = ReturnRule(merchant_id=merchant.id)
        db.add(returns)
    returns.window_days, returns.notes = data.return_window_days, data.return_notes
    returns.return_cost_paise = data.return_cost_paise
    db.execute(delete(DeliveryRule).where(DeliveryRule.merchant_id == merchant.id))
    db.add_all(DeliveryRule(merchant_id=merchant.id, **r.model_dump()) for r in data.delivery_rules)
    audit_service.record(db, Actor.user(user), "merchant.changed", "merchant", merchant.id)


def new_api_secret(db: Session, merchant: Merchant, user: AppUser) -> str:
    raw = new_token("mrc")
    merchant.api_secret_encrypted = encrypt(raw)
    audit_service.record(db, Actor.user(user), "merchant.api_secret_created", "merchant", merchant.id)
    return raw


# ---- Bank account ----
def change_bank_account(db: Session, merchant: Merchant, user: AppUser, data: s.BankAccountIn) -> None:
    """The first account can be used at once. A change waits 24 hours, which protects a stolen account."""
    code_service.check_code(db, user, "bank", data.code)
    first = settlement_account(db, merchant.id, utcnow()) is None
    db.add(MerchantBankAccount(merchant_id=merchant.id, partner_token=f"sim_bank_{secrets.token_hex(12)}",
                               last_digits=data.account_number[-4:], usable_from=utcnow() + (timedelta() if first else BANK_WAIT)))
    db.flush()
    audit_service.record(db, Actor.user(user), "merchant.bank_changed", "merchant", merchant.id,
                         {"last_digits": data.account_number[-4:]})
    notification_service.notify(db, merchant.org_id, "security", "Your bank account was changed",
                                f"New account ending {data.account_number[-4:]}. "
                                + ("" if first else "Settlements use the old account for 24 more hours. ")
                                + "If this was not you, contact support now.")


def settlement_account(db: Session, merchant_id: UUID, when: datetime) -> MerchantBankAccount | None:
    """The account a settlement at this time goes to: the newest one whose waiting time is over."""
    return db.scalar(select(MerchantBankAccount).where(
        MerchantBankAccount.merchant_id == merchant_id, MerchantBankAccount.usable_from <= when)
        .order_by(MerchantBankAccount.usable_from.desc()).limit(1))


def bank_accounts(db: Session, merchant: Merchant) -> list[s.BankAccountOut]:
    current = settlement_account(db, merchant.id, utcnow())
    rows = db.scalars(select(MerchantBankAccount).where(MerchantBankAccount.merchant_id == merchant.id)
                      .order_by(MerchantBankAccount.created_at.desc()).limit(5))
    return [s.BankAccountOut(last_digits=r.last_digits, usable_from=r.usable_from, in_use=current is not None
                             and r.id == current.id) for r in rows]


# ---- Answers ----
def reliability_out(r: Reliability) -> s.ReliabilityOut:
    return s.ReliabilityOut(score=None if r.is_new else r.score, is_new=r.is_new, orders=r.orders,
                            cancelled_pct=round(r.cancelled_pct, 1), late_pct=round(r.late_pct, 1),
                            cancelled_effect=round(-3 * r.cancelled_pct, 1), late_effect=round(-2 * r.late_pct, 1))


def profile_out(db: Session, merchant: Merchant) -> s.MerchantOut:
    returns = db.scalar(select(ReturnRule).where(ReturnRule.merchant_id == merchant.id))
    rules = db.scalars(select(DeliveryRule).where(DeliveryRule.merchant_id == merchant.id)
                       .order_by(DeliveryRule.pin_to - DeliveryRule.pin_from))
    documents = db.scalars(select(MerchantDocument).where(MerchantDocument.merchant_id == merchant.id))
    fields = {c: getattr(merchant, c) for c in ("id", "status", "review_note", "supplies_b2b", "display_name", "legal_name",
                                                "description", "support_email", "city", "pincode", "packing_days")}
    return s.MerchantOut(
        **fields, support_phone=decrypt(merchant.support_phone_encrypted), address=decrypt(merchant.address_encrypted),
        gstin=decrypt(merchant.gstin_encrypted), return_window_days=returns.window_days if returns else 0,
        return_cost_paise=returns.return_cost_paise if returns else 0, return_notes=returns.notes if returns else "",
        reliability=reliability_out(reliability_for(db, [merchant])[merchant.id]),
        documents=[s.DocumentOut(title=d.title, file_id=d.file_id) for d in documents],
        delivery_rules=[s.DeliveryRuleIn(pin_from=r.pin_from, pin_to=r.pin_to, charge_paise=r.charge_paise,
                                         free_above_paise=r.free_above_paise, days=r.days) for r in rules])


def return_rule_text(db: Session, merchant_id: UUID) -> tuple[ReturnRule | None, str]:
    """The sentence a buyer sees before paying."""
    rule = db.scalar(select(ReturnRule).where(ReturnRule.merchant_id == merchant_id))
    return rule, _return_sentence(rule)


def return_rule_texts(db: Session, merchant_ids: set[UUID]) -> dict[UUID, str]:
    """The same sentence for many merchants with one query."""
    rules = {r.merchant_id: r for r in db.scalars(select(ReturnRule).where(ReturnRule.merchant_id.in_(merchant_ids)))}
    return {m: _return_sentence(rules.get(m)) for m in merchant_ids}


def _return_sentence(rule: ReturnRule | None) -> str:
    if rule is None or rule.window_days == 0:
        return "No returns if you change your mind. Damaged on arrival: seller pays."
    cost = f" Return cost {format_inr(rule.return_cost_paise)}." if rule.return_cost_paise else ""
    return f"{rule.window_days} day returns if unused.{cost} Damaged on arrival: seller pays."


def dashboard(db: Session, merchant: Merchant) -> s.MerchantDashboard:
    def count(model, *where) -> int:
        return db.scalar(select(func.count()).select_from(model).where(*where)) or 0

    orders, offers, now = CustomerOrder.merchant_id == merchant.id, Offer.merchant_id == merchant.id, utcnow()
    active = count(Offer, offers, Offer.status == "active")
    hidden = count(Offer, offers, Offer.status == "active", Offer.stock_updated_at <= stock.oldest_visible())
    products = select(Product).join(Product.variants).join(Offer).where(offers).distinct()
    quality = [p.quality_score for p in db.scalars(products).unique()]
    returns = db.scalar(select(func.count()).select_from(ReturnRequest).join(ReturnRequest.order)
                        .where(orders, ReturnRequest.status == "requested")) or 0
    oldest = db.scalar(select(func.min(Offer.stock_updated_at)).where(offers, Offer.status == "active"))

    tasks = []

    def task(n: int, one: str, many: str, link: str, urgent: bool = False) -> None:
        if n:
            tasks.append(s.TaskOut(title=f"{n} {one if n == 1 else many}", link=link, urgent=urgent))

    if merchant.status in ("registered", "details_complete"):
        tasks.append(s.TaskOut(title="Complete your business details", link="/merchant/profile", urgent=True))
    task(count(CustomerOrder, orders, CustomerOrder.status == "ordered"), "order to accept", "orders to accept",
         "/merchant/orders?status=ordered", True)
    task(count(CustomerOrder, orders, CustomerOrder.status == "accepted"), "order to pack", "orders to pack",
         "/merchant/orders?status=accepted")
    task(count(CustomerOrder, orders, CustomerOrder.status.in_(("ordered", "accepted", "packed")),
               CustomerOrder.promised_date < business_today()), "order is late", "orders are late", "/merchant/orders", True)
    task(returns, "return to answer", "returns to answer", "/merchant/returns", True)
    task(count(Offer, offers, Offer.held_price_paise.is_not(None)), "price change to confirm", "price changes to confirm",
         "/merchant/feeds")
    task(hidden, "product hidden, stock older than 72 hours", "products hidden, stock older than 72 hours",
         "/merchant/offers", True)
    task(sum(q < 70 for q in quality), "product with missing facts", "products with missing facts", "/merchant/products")
    if oldest and not hidden and stock.age_hours(oldest) > 24:
        tasks.append(s.TaskOut(title=f"Oldest stock count is {stock.age_hours(oldest):.0f} hours old", link="/merchant/offers"))

    recent = (orders, CustomerOrder.status != "cancelled", CustomerOrder.created_at > now - timedelta(days=30))
    return s.MerchantDashboard(
        merchant_status=merchant.status, tasks=tasks, active_offers=active, hidden_offers=hidden,
        reliability=reliability_out(reliability_for(db, [merchant])[merchant.id]),
        average_quality=round(sum(quality) / len(quality)) if quality else 0, orders_30_days=count(CustomerOrder, *recent),
        sales_30_days_paise=int(db.scalar(select(func.coalesce(func.sum(CustomerOrder.total_paise), 0)).where(*recent))))


def by_id_for_api(db: Session, merchant_id: str) -> Merchant:
    try:
        merchant = db.get(Merchant, UUID(merchant_id))
    except ValueError:
        merchant = None
    if merchant is None:
        raise not_found("Merchant")
    return merchant


def documents_for_operator(db: Session, merchant_id: UUID) -> list[s.DocumentOut]:
    with system_scope(db):
        rows = db.scalars(select(MerchantDocument).where(MerchantDocument.merchant_id == merchant_id)).all()
    return [s.DocumentOut(title=d.title, file_id=d.file_id) for d in rows]
