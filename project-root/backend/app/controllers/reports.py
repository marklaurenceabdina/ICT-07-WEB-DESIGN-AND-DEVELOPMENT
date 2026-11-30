import csv
import io
from decimal import Decimal

from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from rest_framework.views import APIView

from app.models import OrderStatus, VendorProfile
from app.permissions import vendor_orders as vendor_orders_for


def sales_rows(vendor):
    orders = (
        vendor_orders_for(vendor)
        .select_related("parent")
        .prefetch_related("items")
        .order_by("-created_at")
    )

    rows = []
    total = Decimal("0.00")
    for vendor_order in orders:
        for item in vendor_order.items.all():
            line_total = item.unit_price_snapshot * item.quantity
            total += line_total
            rows.append(
                [
                    vendor_order.parent.order_number,
                    vendor_order.parent.placed_at.strftime("%Y-%m-%d"),
                    item.product_name_snapshot,
                    item.quantity,
                    str(item.unit_price_snapshot),
                    str(line_total),
                    vendor_order.status,
                ]
            )
    return rows, total


class VendorSalesCSVAPIView(APIView):
    def get(self, request):
        vendor = get_object_or_404(VendorProfile, user=request.user)
        rows, _ = sales_rows(vendor)

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "Order",
                "Placed",
                "Product",
                "Quantity",
                "Unit price",
                "Line total",
                "Status",
            ]
        )
        writer.writerows(rows)

        response = HttpResponse(output.getvalue(), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="vendor-sales.csv"'
        return response


class VendorSalesPDFAPIView(APIView):
    def get(self, request):
        vendor = get_object_or_404(VendorProfile, user=request.user)
        rows, total = sales_rows(vendor)
        active_rows = [
            row
            for row in rows
            if row[6] != OrderStatus.CANCELLED
        ]

        output = io.BytesIO()
        document = SimpleDocTemplate(
            output,
            pagesize=A4,
            title=f"{vendor.company_name} sales report",
        )
        styles = getSampleStyleSheet()
        story = [
            Paragraph(f"{vendor.company_name} Sales Report", styles["Title"]),
            Paragraph(f"Total revenue: ${total}", styles["Normal"]),
            Spacer(1, 12),
        ]

        table_data = [
            ["Order", "Placed", "Product", "Qty", "Unit price", "Line total", "Status"],
            *active_rows,
        ]
        table = Table(table_data, repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0d6efd")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                    ("ALIGN", (3, 1), (5, -1), "RIGHT"),
                    ("FONTSIZE", (0, 0), (-1, -1), 7),
                ]
            )
        )
        story.append(table)
        document.build(story)

        response = HttpResponse(output.getvalue(), content_type="application/pdf")
        response["Content-Disposition"] = 'attachment; filename="vendor-sales.pdf"'
        return response
