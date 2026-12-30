"""Three-way match: purchase order, goods received, and invoice must agree before paying.

The company pays for the pieces it accepted, not for what was sent.
"""
from app.models import PurchaseOrder
from app.schemas.b2b import MatchOut, MatchRow
from app.utils.money import format_inr, percent_of


def three_way_match(po: PurchaseOrder) -> MatchOut:
    accepted = sum(r.quantity_accepted for r in po.receipts)
    # goods_paise / quantity, not the rounded unit price: a price per box may not divide evenly.
    payable_goods = round(po.goods_paise * accepted / po.quantity)
    payable_gst = percent_of(payable_goods + po.freight_paise, po.gst_rate_bp)
    payable = payable_goods + po.freight_paise + payable_gst
    if not po.receipts or not po.invoices:
        missing = [name for name, rows in (("goods receipt", po.receipts), ("invoice", po.invoices)) if not rows]
        return MatchOut(status="waiting", message=f"Waiting for: {' and '.join(missing)}", rows=[],
                        payable_goods_paise=payable_goods if po.receipts else None,
                        payable_total_paise=payable if po.receipts else None)

    invoiced = sum(i.quantity for i in po.invoices)
    goods = sum(i.quantity * i.unit_price_paise for i in po.invoices)
    freight, gst = sum(i.freight_paise for i in po.invoices), sum(i.gst_paise for i in po.invoices)
    prices = sorted({i.unit_price_paise for i in po.invoices})
    price_ok, gap = prices == [po.unit_price_paise], invoiced - accepted

    def money_row(check: str, ordered: int, expected: int, actual: int) -> MatchRow:
        d = actual - expected
        return MatchRow(check=check, purchase_order=format_inr(ordered), goods_received=format_inr(expected),
                        invoice=format_inr(actual), ok=d == 0, difference=None if d == 0 else
                        f"Invoice is {format_inr(abs(d))} too {'high' if d > 0 else 'low'}")

    quantity = MatchRow(check="Pieces", purchase_order=str(po.quantity), goods_received=str(accepted), invoice=str(invoiced),
                        ok=gap == 0, difference=None if gap == 0 else
                        f"Difference of {abs(gap)} pieces, {format_inr(abs(gap) * po.unit_price_paise)}")
    rows = [quantity,
            MatchRow(check="Unit price", purchase_order=format_inr(po.unit_price_paise), goods_received="-",
                     invoice=", ".join(format_inr(p) for p in prices), ok=price_ok,
                     difference=None if price_ok else "The invoice price is not the ordered price"),
            money_row("Goods", po.goods_paise, payable_goods, goods), money_row("Freight", po.freight_paise, po.freight_paise, freight),
            money_row("GST", po.gst_paise, payable_gst, gst), money_row("Total", po.total_paise, payable, goods + freight + gst)]
    ok = all(r.ok for r in rows)
    open_pieces = po.quantity - accepted
    note = f" {open_pieces} ordered pieces are still open." if open_pieces else ""
    return MatchOut(
        status="matched" if ok else "differences", rows=rows, payable_goods_paise=payable_goods, payable_total_paise=payable,
        message=(f"The documents agree. The invoice can be paid.{note}" if ok else
                 f"Do not pay the invoice yet. {quantity.difference + '. ' if quantity.difference else ''}"
                 f"Pay for {accepted} accepted pieces: {format_inr(payable)} with freight and GST.{note}"))
