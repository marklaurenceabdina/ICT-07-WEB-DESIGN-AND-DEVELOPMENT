from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from app.models import OrderStatus, VendorProfile
from app.notifications.services import notify_order_status
from app.permissions import IsVendor
from app.permissions import vendor_orders as vendor_orders_for

STATUS_CHOICES = [
    "CONFIRMED",
    OrderStatus.PAID,
    OrderStatus.PROCESSING,
    OrderStatus.SHIPPED,
    OrderStatus.DELIVERED,
    OrderStatus.CANCELLED,
]

STATUS_LABELS = {
    OrderStatus.PROCESSING: "Confirmed",
    OrderStatus.SHIPPED: "Shipped",
    OrderStatus.DELIVERED: "Delivered",
    OrderStatus.CANCELLED: "Cancelled",
}


class VendorOrderStatusPatchSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=STATUS_CHOICES)


class VendorOrderStatusAPIView(APIView):
    permission_classes = [IsVendor]

    def patch(self, request, pk):
        vendor = get_object_or_404(VendorProfile, user=request.user)
        with transaction.atomic():
            vendor_order = get_object_or_404(
                vendor_orders_for(vendor).select_for_update(),
                pk=pk,
            )
            serializer = VendorOrderStatusPatchSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            requested_status = serializer.validated_data["status"]
            confirmed_values = ("CONFIRMED", OrderStatus.PAID, OrderStatus.PROCESSING)
            vendor_order.status = (
                OrderStatus.PROCESSING
                if requested_status in confirmed_values
                else requested_status
            )
            vendor_order.save(update_fields=["status", "updated_at"])
            notify_order_status(vendor_order.id, requested_status)
            return Response(
                {
                    "ok": True,
                    "id": vendor_order.id,
                    "status": vendor_order.status,
                    "status_label": STATUS_LABELS.get(
                        vendor_order.status,
                        vendor_order.status,
                    ),
                }
            )
