"""Write accepted feed rows into the catalogue. Only differences are written."""
import re
import uuid

from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import FeedRun, MatchDecision, Merchant, Offer, OfferChange, OpsCase, PriceHistory, Product, Variant
from app.services import match_service, quality_service
from app.services.feed_rows import ParsedRow, plain
from app.services.match_service import ASK, JOIN, ProductIndex, clean

GROUP = 500
MAX_PRICE_CHANGE = 0.5
MISSING_RUNS_BEFORE_ZERO = 2


class Publisher:
    """Holds everything one run needs in memory. Rows are saved in groups of 500."""

    def __init__(self, db: Session, merchant: Merchant, run: FeedRun):
        self.db, self.merchant, self.run = db, merchant, run
        self.offers = {o.merchant_sku: o for o in db.scalars(
            select(Offer).where(Offer.merchant_id == merchant.id).order_by(Offer.id).with_for_update(of=Offer, key_share=True)
            .execution_options(populate_existing=True))}
        self.sold = {o.variant_id for o in self.offers.values()}
        self.index = ProductIndex(list(db.scalars(select(Product)).unique()))
        self.history: list = []  # price history, changes and decisions of the current group
        self.waiting = {m.row.get("sku") for m in db.scalars(select(MatchDecision).where(
            MatchDecision.merchant_id == merchant.id, MatchDecision.status == "waiting"))}

    def save(self, rows: list[ParsedRow]) -> None:
        for start in range(0, len(rows), GROUP):
            for row in rows[start:start + GROUP]:
                self._save_row(row)
            self.finish()

    def finish(self) -> None:
        """Products and offers first, then the rows that point to them."""
        self.db.flush()
        self.db.add_all(self.history)
        self.history.clear()
        self.db.flush()

    def _save_row(self, row: ParsedRow) -> None:
        offer = self.offers.get(row.sku)
        if offer is None:
            self._new_offer(row)
        elif row.values["updated_at"] <= offer.stock_updated_at:
            self.run.stale_stock_rows += 1  # we already know something newer
        elif row.values["stock"] < offer.reserved_qty:
            row.errors.append(("stock", f"{offer.reserved_qty} pieces are held by open quotes"))
        elif abs(row.values["price_paise"] - offer.price_paise) > MAX_PRICE_CHANGE * offer.price_paise:
            offer.held_price_paise = row.values["price_paise"]
            offer.missing_runs = 0
            self.run.held_rows += 1
        else:
            self._update_offer(offer, row)

    def _update_offer(self, offer: Offer, row: ParsedRow) -> None:
        v = row.values
        new = {"price_paise": v["price_paise"], "stock_qty": v["stock"], "mrp_paise": v["mrp_paise"], "moq": v["moq"],
               "gst_rate_bp": v["gst_rate_bp"]}
        changed = {k: x for k, x in new.items() if getattr(offer, k) != x}
        for name, value in changed.items():
            old = getattr(offer, name)
            self.history.append(OfferChange(offer_id=offer.id, run_id=self.run.id, field=name,
                                            old_value=None if old is None else str(old), new_value=str(value)))
            setattr(offer, name, value)
        if "price_paise" in changed:
            self.history.append(PriceHistory(offer_id=offer.id, price_paise=offer.price_paise))
        offer.stock_updated_at, offer.missing_runs, offer.held_price_paise = v["updated_at"], 0, None
        offer.feed_id, offer.title = self.run.feed_id, v["title"]
        offer.area_from, offer.area_to = v["area"] or (None, None)
        self.run.changed_offers += bool(changed)

    def _new_offer(self, row: ParsedRow) -> None:
        if row.sku in self.waiting:
            self.run.waiting_rows += 1
            return
        variant, decision = self._find_variant(row)
        if variant is None:
            return
        if variant.id in self.sold:
            row.errors.append(("sku", "you already sell this product under a different SKU"))
            return
        self.create_offer(row, variant)
        if decision:
            decision.offer_id = self.offers[row.sku].id

    def create_offer(self, row: ParsedRow, variant: Variant) -> Offer:
        v = row.values
        offer = Offer(id=uuid.uuid4(), merchant_id=self.merchant.id, variant_id=variant.id, merchant_sku=row.sku,
                      feed_id=self.run.feed_id, title=v["title"], price_paise=v["price_paise"],
                      mrp_paise=v["mrp_paise"], stock_qty=v["stock"], reserved_qty=0, moq=v["moq"],
                      gst_rate_bp=v["gst_rate_bp"], stock_updated_at=v["updated_at"])
        offer.area_from, offer.area_to = v["area"] or (None, None)
        self.db.add(offer)
        self.history.append(PriceHistory(offer_id=offer.id, price_paise=offer.price_paise))
        self.offers[row.sku] = offer
        self.sold.add(variant.id)
        self.run.changed_offers += 1
        return offer

    def _find_variant(self, row: ParsedRow) -> tuple[Variant | None, MatchDecision | None]:
        v, description = row.values, row.description()
        if v["gtin"] and (known := self.index.by_gtin.get(v["gtin"])):
            product = known.product
            if clean(product.brand) != clean(v["brand"]) and product.category_id != row.category.id:
                row.errors.append(("gtin", "this barcode belongs to a different product"))
                return None, None
            return known, self._decide(row, match_service.Match(100, {"barcode": 100}, product, known), "auto_joined")
        match = self.index.best(row.category, description)
        if match.points >= JOIN:
            return match.variant, self._decide(row, match, "auto_joined")
        if match.points >= ASK:
            self._decide(row, match, "waiting")
            self.run.waiting_rows += 1
            return None, None
        # Several variants of one product share the title in the merchant's own file.
        product = self.index.own_titles.get((row.category.id, plain(v["title"])))
        return self.add_variant(row, product or self._new_product(row)), None

    def _decide(self, row: ParsedRow, match: match_service.Match, status: str) -> MatchDecision:
        if status == "auto_joined":
            self._report_conflicts(row, match)
        decision = MatchDecision(
            merchant_id=self.merchant.id, product_id=match.product.id, points=match.points, parts=match.parts,
            status=status, row=jsonable_encoder({**row.values, "category": row.category.slug, "attributes": [
                {"name": a.name, "value": a.value, "source": a.source, "status": a.status} for a in row.attributes]}))
        self.history.append(decision)
        return decision

    def _report_conflicts(self, row: ParsedRow, match: match_service.Match) -> None:
        """The catalogue keeps its own value. A person at ShopSherpa checks which one is right."""
        known = match_service.values(match.variant.attributes)
        different = [f"{a.name}: {known[a.name]} in the catalogue, {a.value} from {self.merchant.display_name}"
                     for a in row.attributes if a.source != "suggestion" and known.get(a.name, a.value) != a.value]
        if different:
            self.db.add(OpsCase(kind="fact_conflict", merchant_id=self.merchant.id, details="; ".join(different)[:1000],
                                title=f"Different facts for {match.product.title}"[:200]))

    def _new_product(self, row: ParsedRow) -> Product:
        v = row.values
        product = Product(id=uuid.uuid4(), category_id=row.category.id, category=row.category, name=v["title"],
                          created_by_org_id=self.merchant.org_id, brand=v["brand"], model=v["model"],
                          description=v["description"], variants=[])
        self.db.add(product)
        self.index.own_titles[(row.category.id, plain(v["title"]))] = product
        return product

    def add_variant(self, row: ParsedRow, product: Product) -> Variant:
        v = row.values
        same = next((x for x in product.variants if x.name.lower() == v["variant"].lower()), None)
        if same:
            return same
        slug = re.sub(r"[^A-Z0-9]+", "-", f"{v['brand']}-{v['title']}".upper()).strip("-")[:60]
        variant = Variant(id=uuid.uuid4(), sku=f"{slug}-{uuid.uuid4().hex[:8].upper()}", name=v["variant"],
                          gtin=v["gtin"], colour=v["colour"], attributes=row.attributes)
        product.variants.append(variant)
        product.quality_score, _ = quality_service.score(product)
        self.index.add(product)
        return variant

    def close_missing(self, skus_in_file: set[str]) -> None:
        """Offers of this feed that are not in a full file get stock 0 after two runs, not after one."""
        for offer in self.offers.values():
            if offer.feed_id != self.run.feed_id or offer.merchant_sku in skus_in_file:
                continue
            offer.missing_runs += 1
            self.run.missing_offers += 1
            if offer.missing_runs >= MISSING_RUNS_BEFORE_ZERO and offer.stock_qty != offer.reserved_qty:
                self.db.add(OfferChange(offer_id=offer.id, run_id=self.run.id, field="stock_qty",
                                        old_value=str(offer.stock_qty), new_value=str(offer.reserved_qty)))
                offer.stock_qty = offer.reserved_qty  # pieces in open quotes stay for those buyers
                self.run.changed_offers += 1
