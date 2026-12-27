"""Paid demo receipts, rendered on demand from an owner-scoped order snapshot."""

from datetime import datetime, timedelta, timezone
from io import BytesIO
from textwrap import wrap

from reportlab.pdfgen.canvas import Canvas


def render_invoice(order):
    buf = BytesIO()
    pdf = Canvas(buf, pagesize=(595, 842), invariant=1)
    pdf.setTitle("Twiggy • Demo invoice " + order.order_id)

    def line(x, y, label, size=11, bold=False, color="#27241f", right=False):
        pdf.setFillColor(color)
        pdf.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        (pdf.drawRightString if right else pdf.drawString)(x, y, str(label))

    def heading():
        line(45, 775, "twiggy", 27, True, "#ed491f")
        line(550, 778, "SIMULATED INVOICE   /   PAID", 13, True, "#14754d", True)
        line(45, 740, "TW-" + order.order_id, 11, True)
        date = datetime.fromtimestamp(
            order.created_at, timezone(timedelta(hours=5, minutes=30))
        )
        line(550, 740, date.strftime("Ordered %d %b %Y, %H:%M IST"), 10, right=True)
        line(45, 705, order.cart.items[0].restaurant_name, 16, True)
        y = 680
        for row in wrap("Deliver to: " + " ".join(order.address.split()), 75):
            line(45, y, row, 10)
            y -= 14
        y -= 24
        pdf.setFillColor("#fff1e8")
        pdf.roundRect(42, y - 9, 511, 28, 6, fill=1, stroke=0)
        for x, key in [
            (50, "Item"),
            (350, "Qty"),
            (440, "Rate (INR)"),
            (545, "Total (INR)"),
        ]:
            line(x, y, key, 10, True, right=x != 50)
        line(
            45,
            40,
            "Simulation only. No money collected. Not a tax invoice.",
            10,
            color="#766e67",
        )
        return y - 32

    y = heading()
    for item in order.cart.items:
        if y < 150:
            pdf.showPage()
            y = heading()
        line(50, y, item.name, 10)
        for x, value in [
            (350, item.quantity),
            (440, item.price),
            (545, item.price * item.quantity),
        ]:
            line(x, y, value, right=True)
        y -= 24
    pdf.setStrokeColor("#eaded4")
    pdf.line(45, y, 550, y)
    line(
        45,
        y - 32,
        "Cash on delivery"
        if order.payment_method == "COD"
        else "Razorpay UPI test"
        if order.payment_method == "RAZORPAY_TEST"
        else "UPI demo",
        12,
        True,
    )
    line(
        550, y - 32, f"Total paid    INR {order.cart.total:,.2f}", 16, True, right=True
    )
    pdf.save()
    return buf.getvalue()
