"""Downloads: supplier comparison (PDF, XLSX), product feed (CSV) and feed errors (CSV)."""
import csv
import io
import re
from datetime import datetime
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models import AgentCall, FeedRowError, Offer
from app.schemas.b2b import ComparisonOut, PurchaseOrderOut
from app.schemas.checkout import OrderOut
from app.utils.money import format_inr

HEADERS = ["Supplier", "Unit price", "Goods", "Freight", "Landed (before GST)", "Per piece", "GST", "Total (with GST)",
           "Days", "On time %", "Warranty", "Points", "Conditions not met"]


def safe_cell(value):
    """Text starting with = + - @ could run as a formula in a spreadsheet. A quote in front makes it plain text.
    Plain numbers such as -899 are harmless and stay as they are."""
    risky = isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r")
    return "'" + value if risky and not re.fullmatch(r"-?\d+(\.\d+)?", value) else value


def to_csv(header: list[str], rows: list[list]) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(header)
    writer.writerows([safe_cell(c) for c in row] for row in rows)
    return out.getvalue().encode("utf-8-sig")


def comparison_xlsx(data: ComparisonOut) -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.title = "Comparison"
    sheet.append([safe_cell(f"{data.rfq_no}: {data.title}")])
    sheet.append([f"{data.quantity} pieces, needed within {data.required_days} days. Amounts in rupees."])
    sheet.append([])
    sheet.append(HEADERS)
    for cell in sheet[4]:
        cell.font, cell.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F2B66")
    for r in data.rows:
        money = [p / 100 for p in (r.unit_price_paise, r.goods_paise, r.freight_paise, r.landed_paise, r.per_unit_paise,
                                   r.gst_paise, r.total_paise)]
        sheet.append([safe_cell(r.supplier_name), *money, r.delivery_days, r.on_time_pct, f"{r.warranty_months} months",
                      r.points, "; ".join(r.unmet) or "none"])
        for cell in sheet[sheet.max_row][1:8]:
            cell.number_format = "#,##0.00"
    sheet.append([])
    for line in [*data.warnings, *data.explanation]:
        sheet.append([safe_cell(line)])
    for index, header in enumerate(HEADERS):
        sheet.column_dimensions["ABCDEFGHIJKLM"[index]].width = max(len(header) + 3, 13)
    sheet["A1"].font = Font(bold=True, size=14)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def _inr(paise: int) -> str:
    return format_inr(paise).replace("₹", "")  # the built-in PDF font has no rupee sign


def _pdf(title: str, story: list, wide: bool = False) -> bytes:
    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=landscape(A4) if wide else A4, leftMargin=36, rightMargin=36, topMargin=36,
                      title=title).build(story)
    return out.getvalue()


def _grid(rows: list[list], widths: list[int]) -> Table:
    table = Table(rows, repeatRows=1, colWidths=widths)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F2B66")), ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("ALIGN", (1, 1), (-1, -1), "RIGHT"), ("FONTSIZE", (0, 1), (-1, -1), 9)]))
    return table


def comparison_pdf(data: ComparisonOut) -> bytes:
    styles = getSampleStyleSheet()
    body = styles["BodyText"]
    table = [[Paragraph(f"<b><font color='white'>{h}</font></b>", body) for h in HEADERS]]
    for r in data.rows:
        table.append([Paragraph(escape(r.supplier_name), body), _inr(r.unit_price_paise), _inr(r.goods_paise),
                      _inr(r.freight_paise), _inr(r.landed_paise), _inr(r.per_unit_paise), _inr(r.gst_paise),
                      _inr(r.total_paise), r.delivery_days, f"{r.on_time_pct:g}", f"{r.warranty_months} m", r.points,
                      Paragraph(escape("; ".join(r.unmet) or "none"), body)])
    weights = ", ".join(f"{k} {v}" for k, v in data.weights.items())
    story = [Paragraph(escape(f"{data.rfq_no}: {data.title}"), styles["Title"]),
             Paragraph(f"{data.quantity} pieces, needed within {data.required_days} days. Weights: {weights}. "
                       "All amounts in Indian rupees (INR).", body), Spacer(1, 12),
             _grid(table, [92, 44, 58, 48, 62, 44, 52, 62, 36, 44, 50, 42, 100]), Spacer(1, 12)]
    story += [Paragraph(escape(line.replace("₹", "INR ")), body) for line in [*data.warnings, *data.explanation]]
    return _pdf(f"{data.rfq_no} comparison", story, wide=True)


def order_pdf(order: OrderOut) -> bytes:
    """The buyer's order confirmation."""
    styles = getSampleStyleSheet()
    body = styles["BodyText"]
    rows = [[Paragraph(f"<b><font color='white'>{h}</font></b>", body) for h in ("Item", "Pieces", "Price", "Total (INR)")]]
    rows += [[Paragraph(escape(x.title), body), x.quantity, _inr(x.unit_price_paise), _inr(x.line_total_paise)] for x in order.lines]
    for label, paise in (("Discount", -order.discount_paise), ("Delivery", order.delivery_paise), ("GST added", order.gst_added_paise)):
        if paise or label == "Delivery":
            rows.append([label, "", "", _inr(paise)])
    rows.append([Paragraph("<b>Total paid</b>", body), "", "", _inr(order.total_paise)])
    story = [Paragraph(f"Order {order.order_no}", styles["Title"]),
             Paragraph(escape(f"Seller: {order.merchant_name}. Placed {order.created_at:%d %b %Y}. "
                              f"Expected by {order.promised_date:%a %d %b %Y} at PIN code {order.deliver_to}."), body),
             Spacer(1, 12), _grid(rows, [270, 60, 80, 90]), Spacer(1, 12),
             Paragraph(escape(order.return_rule.replace("₹", "INR ")), body),
             Paragraph("Demonstration: the payment and the delivery are simulated.", body)]
    return _pdf(f"Order {order.order_no}", story)


def packing_slip(order: OrderOut) -> bytes:
    """What goes into the box and where it goes. No prices."""
    styles = getSampleStyleSheet()
    body = styles["BodyText"]
    rows = [["Item", "Pieces"], *[[Paragraph(escape(x.title), body), x.quantity] for x in order.lines]]
    story = [Paragraph(f"Packing slip {order.order_no}", styles["Title"]),
             Paragraph(escape(f"To: {order.buyer_name}, {order.address or ''}, PIN {order.deliver_to}"), body),
             Paragraph(escape(f"From: {order.merchant_name}. Promised for {order.promised_date:%a %d %b %Y}."), body),
             Spacer(1, 12), _grid(rows, [400, 80])]
    return _pdf(f"Packing slip {order.order_no}", story)


def purchase_order_pdf(po: PurchaseOrderOut) -> bytes:
    styles = getSampleStyleSheet()
    body = styles["BodyText"]
    rows = [[Paragraph(f"<b><font color='white'>{h}</font></b>", body) for h in ("Item", "Pieces", "Price", "Amount (INR)")],
            [Paragraph(escape(po.description), body), po.quantity, _inr(po.unit_price_paise), _inr(po.goods_paise)],
            ["Freight", "", "", _inr(po.freight_paise)], [f"GST {po.gst_rate_bp / 100:g}%", "", "", _inr(po.gst_paise)],
            [Paragraph("<b>Total</b>", body), "", "", _inr(po.total_paise)]]
    places = [["Deliver to", "PIN code", "Pieces"], *[[Paragraph(escape(d.label), body), d.pincode, d.quantity] for d in po.deliveries]]
    story = [Paragraph(f"Purchase order {po.po_no}", styles["Title"]),
             Paragraph(escape(f"Buyer: {po.buyer_company}. Supplier: {po.supplier_name}."), body),
             Paragraph(f"Date: {po.created_at:%d %b %Y}. Deliver by: {po.deliver_by:%d %b %Y}.", body), Spacer(1, 12),
             _grid(rows, [270, 60, 80, 90]), Spacer(1, 12), _grid(places, [270, 120, 110]), Spacer(1, 12),
             Paragraph("Please write the purchase order number on your invoice.", body)]
    return _pdf(f"Purchase order {po.po_no}", story)


def orders_csv(orders: list[OrderOut]) -> bytes:
    header = ["order_no", "date", "status", "items", "total_rupees", "promised", "prepared_by_agent"]
    return to_csv(header, [[o.order_no, f"{o.created_at:%Y-%m-%d %H:%M}", o.status, "; ".join(
        f"{x.quantity} x {x.title}" for x in o.lines), f"{o.total_paise / 100:.2f}", o.promised_date, o.placed_by_agent]
        for o in orders])


def activity_csv(calls: list[AgentCall]) -> bytes:
    return to_csv(["time", "tool", "purpose", "result", "reason"],
                  [[c.created_at.isoformat(), c.tool, c.purpose, c.outcome, c.refusal_reason or ""] for c in calls])


def offers_csv(offers: list[Offer]) -> bytes:
    """Uses the feed field names, so the file can be edited and uploaded again."""
    names = sorted({a.name for o in offers for a in o.variant.attributes})
    header = ["sku", "title", "category", "variant", "price", "mrp", "stock", "updated_at", "brand", "model", "gtin", "moq",
              "gst_rate", *names]
    rows = []
    for o in offers:
        product, attributes = o.variant.product, {a.name: a.value for a in o.variant.attributes}
        rows.append([o.merchant_sku, o.title or product.name, product.category.slug, o.variant.name,
                     f"{o.price_paise / 100:.2f}", f"{o.mrp_paise / 100:.2f}" if o.mrp_paise else "", o.stock_qty,
                     o.stock_updated_at.isoformat(), product.brand, product.model, o.variant.gtin or "", o.moq,
                     f"{o.gst_rate_bp / 100:g}", *[attributes.get(n, "") for n in names]])
    return to_csv(header, rows)


def channel_json(offers: list[Offer], shop_url: str) -> list[dict]:
    """Structured data for other channels: one schema.org Product with an Offer per item."""
    return [{"@context": "https://schema.org", "@type": "Product", "name": o.variant.product.title, "sku": o.merchant_sku,
             "gtin": o.variant.gtin, "brand": {"@type": "Brand", "name": o.variant.product.brand},
             "description": o.variant.product.description, "countryOfOrigin": o.variant.product.country_of_origin,
             "offers": {"@type": "Offer", "price": f"{o.price_paise / 100:.2f}", "priceCurrency": "INR",
                        "availability": f"https://schema.org/{'InStock' if o.available_qty > 0 else 'OutOfStock'}",
                        "seller": {"@type": "Organization", "name": o.merchant.display_name},
                        "url": f"{shop_url}/products/{o.variant.product_id}"}} for o in offers]


def errors_csv(errors: list[FeedRowError], file_columns: list[str]) -> bytes:
    """The original rows with the row number and an extra column for the reason."""
    columns = list(dict.fromkeys([*file_columns, *(k for e in errors for k in e.raw if k)]))
    reasons: dict[int, list[str]] = {}
    raw = {}
    for e in errors:
        reasons.setdefault(e.row_number, []).append(e.reason)
        raw[e.row_number] = e.raw
    return to_csv(["row", *columns, "reason"], [[n, *[raw[n].get(c, "") for c in columns], "; ".join(text)]
                                                for n, text in reasons.items()])


def example_feed(now: datetime) -> bytes:
    """A practice file with the current time in it, because stock older than 72 hours is hidden."""
    header = ["sku", "title", "category", "variant", "price", "stock", "updated_at", "brand", "model", "power_w", "jars",
              "description"]
    rows = [
        ["VAYU-750-R3", "Vayu 750 W Mixer Grinder", "Mixer grinders", "Red, 3 jars", "3599", "11", now, "Vayu", "MG-750", 750, 3,
         "Existing offer: the price goes from 3499 to 3599"],
        ["VIN-600", "Vindhya EasyGrind 600 W Mixer Grinder", "Mixer grinders", "White, 3 jars", "2799", "10", now, "Vindhya",
         "EG-600", 600, 3, "New product: 600 W motor, three steel jars and a two-year warranty"],
        ["VAYU-1000-B", "VAYU MG1000 mixie", "Mixer grinders", "Black, 3 jars", "5299", "5", now, "Vayu", "MG1000", 1000, 3,
         "85 points: same brand, model and power, another colour. An operator decides"],
        ["SAH-C500", "Sahyadri Compact 500 Mixer Grinder", "Mixer grinders", "Blue, 2 jars", "219", "20", now, "Sahyadri", "C-500",
         500, 2, "The price falls by more than 50%, so it is held until you confirm it"],
        ["KET-15L", "Steel Kettle 1.5 L", "Kettles", "Steel", "-899", "8", now, "Nilgiri", "", "", "", "Mistake: negative price"],
        ["VIN-600", "Vindhya EasyGrind 600 W Mixer Grinder", "Mixer grinders", "White, 3 jars", "2799", "10", now, "Vindhya",
         "EG-600", 600, 3, "Mistake: the same SKU twice"]]
    return to_csv(header, [[x.isoformat(timespec="seconds") if x is now else x for x in row] for row in rows])
