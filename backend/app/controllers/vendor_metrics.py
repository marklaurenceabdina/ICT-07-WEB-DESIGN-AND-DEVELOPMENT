from django.db import transaction
from django.db.models import DecimalField, F, Sum
from django.db.models.functions import TruncDate, TruncMonth
from django.shortcuts import get_object_or_404
from rest_framework.response import Response
from rest_framework.views import APIView

from app.models import (
    ApprovalStatus,
    Inventory,
    OrderItem,
    OrderStatus,
    VendorProfile,
)
from app.notifications.services import notify_low_stock
from app.permissions import vendor_inventory
from app.permissions import vendor_orders as vendor_orders_for

REVENUE_FIELD = DecimalField(max_digits=14, decimal_places=2)


class VendorMetricsAPIView(APIView):
    def get(self, request):
        vendor = get_object_or_404(VendorProfile, user=request.user)

        items = (
            OrderItem.objects.filter(vendor_order__vendor=vendor)
            .exclude(vendor_order__status=OrderStatus.CANCELLED)
            .annotate(day=TruncDate("vendor_order__parent__placed_at"))
            .values("day")
            .annotate(revenue=Sum(F("unit_price_snapshot") * F("quantity"), output_field=REVENUE_FIELD))
            .order_by("day")
        )
        monthly = (
            OrderItem.objects.filter(vendor_order__vendor=vendor)
            .exclude(vendor_order__status=OrderStatus.CANCELLED)
            .annotate(month=TruncMonth("vendor_order__parent__placed_at"))
            .values("month")
            .annotate(revenue=Sum(F("unit_price_snapshot") * F("quantity"), output_field=REVENUE_FIELD))
            .order_by("month")
        )

        low_stock = (
            Inventory.objects.filter(
                product__vendor=vendor,
                quantity_on_hand__lte=F("reorder_level"),
            )
            .select_related("product")
            .order_by("quantity_on_hand")
        )
        recent_orders = (
            vendor_orders_for(vendor)
            .select_related("parent")
            .order_by("-created_at")[:5]
        )

        return Response(
            {
                "daily": [
                    {"label": row["day"].isoformat(), "value": float(row["revenue"])}
                    for row in items
                ],
                "monthly": [
                    {"label": row["month"].strftime("%Y-%m"), "value": float(row["revenue"])}
                    for row in monthly
                ],
                "low_stock": [
                    {
                        "product": row.product.name,
                        "quantity": row.quantity_on_hand,
                        "reorder_level": row.reorder_level,
                    }
                    for row in low_stock
                ],
                "recent_orders": [
                    {
                        "id": row.id,
                        "order_number": row.parent.order_number,
                        "status": row.status,
                        "created_at": row.created_at.isoformat(),
                    }
                    for row in recent_orders
                ],
                "approved": vendor.approval_status == ApprovalStatus.APPROVED,
            }
        )


class VendorInventoryDetailAPIView(APIView):
    def patch(self, request, pk):
        vendor = get_object_or_404(VendorProfile, user=request.user)
        with transaction.atomic():
            record = get_object_or_404(vendor_inventory(vendor).select_for_update(), pk=pk)
            was_low = record.quantity_on_hand <= record.reorder_level

            for field in ("quantity_on_hand", "reorder_level"):
                if field in request.data:
                    try:
                        value = int(request.data[field])
                    except (TypeError, ValueError):
                        return Response(
                            {"detail": f"{field} must be a non-negative integer"},
                            status=400,
                        )
                    if value < 0:
                        return Response(
                            {"detail": f"{field} must be a non-negative integer"},
                            status=400,
                        )
                    setattr(record, field, value)

            record.save()
            is_low = record.quantity_on_hand <= record.reorder_level
            notify_low_stock(
                record.product_id,
                was_low,
                is_low,
                record.quantity_on_hand,
                record.reorder_level,
            )
            return Response(
                {
                    "id": record.id,
                    "product": record.product.name,
                    "quantity_on_hand": record.quantity_on_hand,
                    "reorder_level": record.reorder_level,
                    "low_stock": is_low,
                }
            )
