from decimal import Decimal

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from app.models import (
    Inventory,
    Order,
    OrderItem,
    OrderStatus,
    Payment,
    PaymentStatus,
    StockMovement,
    StockMovementType,
)
from app.notifications.services import notify_order_cancelled

STATUS_LABELS = {
    OrderStatus.PENDING: "Pending",
    OrderStatus.PAID: "Confirmed",
    OrderStatus.PROCESSING: "Confirmed",
    OrderStatus.SHIPPED: "Shipped",
    OrderStatus.DELIVERED: "Delivered",
    OrderStatus.CANCELLED: "Cancelled",
}


class OrderFilterSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=[*OrderStatus.values, "all"],
        required=False,
        default="all",
    )
    page = serializers.IntegerField(required=False, min_value=1, default=1)
    page_size = serializers.IntegerField(required=False, min_value=1, max_value=24, default=6)


def display_id(order_number):
    return "ORD-" + str(order_number).replace("ORD-", "")[-6:].upper()


def placed_at_display(value):
    local = timezone.localtime(value)
    hour = local.strftime("%I").lstrip("0") or "12"
    return (
        f"{local.strftime('%b')} {local.day}, {local.year} "
        f"· {hour}:{local.strftime('%M')} {local.strftime('%p')}"
    )


def order_queryset():
    return Order.objects.select_related("payment").prefetch_related(
        "vendor_orders__vendor",
        "vendor_orders__items",
    )


def serialize_order(order):
    vendor_orders = []
    item_count = 0
    total = Decimal("0.00")

    for vendor_order in order.vendor_orders.all():
        items = list(vendor_order.items.all())
        for item in items:
            item_count += item.quantity
            total += item.unit_price_snapshot * item.quantity
        vendor_orders.append(
            {
                "id": vendor_order.id,
                "vendor": vendor_order.vendor.company_name,
                "status": vendor_order.status,
                "status_label": STATUS_LABELS.get(
                    vendor_order.status,
                    vendor_order.status,
                ),
            }
        )

    payment = getattr(order, "payment", None)
    payment_status = payment.status if payment is not None else PaymentStatus.PENDING

    return {
        "id": order.id,
        "display_id": display_id(order.order_number),
        "order_number": order.order_number,
        "placed_at_iso": order.placed_at.isoformat(),
        "placed_at_display": placed_at_display(order.placed_at),
        "status": order.status,
        "status_label": STATUS_LABELS.get(order.status, order.status),
        "payment_status": payment_status,
        "item_count": item_count,
        "total": str(total),
        "vendor_orders": vendor_orders,
    }


class CustomerOrderListAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        filter_serializer = OrderFilterSerializer(data=request.query_params)
        filter_serializer.is_valid(raise_exception=True)
        filters = filter_serializer.validated_data

        queryset = order_queryset().filter(customer=request.user)
        if filters["status"] != "all":
            queryset = queryset.filter(status=filters["status"])

        total = queryset.count()
        page = filters["page"]
        page_size = filters["page_size"]
        start = (page - 1) * page_size
        orders = [
            serialize_order(order)
            for order in queryset.order_by("-placed_at", "-id")[start : start + page_size]
        ]

        return Response(
            {
                "orders": orders,
                "total": total,
                "page": page,
                "page_size": page_size,
                "has_more": start + page_size < total,
            }
        )


class CustomerOrderCancelAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        with transaction.atomic():
            order = get_object_or_404(
                Order.objects.select_for_update(),
                pk=pk,
                customer=request.user,
            )

            if order.status not in (OrderStatus.PENDING, OrderStatus.PAID):
                return Response(
                    {
                        "detail": "This order can no longer be cancelled.",
                        "cancellable": False,
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            items = list(
                OrderItem.objects.filter(vendor_order__parent=order)
                .select_related("product")
                .order_by("id")
            )
            product_ids = sorted({item.product_id for item in items})
            inventories = {
                inventory.product_id: inventory
                for inventory in Inventory.objects.select_for_update()
                .filter(product_id__in=product_ids)
                .order_by("product_id")
            }

            for item in items:
                inventory = inventories.get(item.product_id)
                if inventory is not None:
                    inventory.quantity_on_hand += item.quantity
                    inventory.save(update_fields=["quantity_on_hand", "updated_at"])
                StockMovement.objects.create(
                    product=item.product,
                    order=order,
                    vendor_order=item.vendor_order,
                    movement_type=StockMovementType.RESTOCK,
                    quantity_delta=item.quantity,
                    reason=f"Cancelled order {order.order_number}",
                    actor=request.user,
                )

            now = timezone.now()
            order.vendor_orders.update(status=OrderStatus.CANCELLED, updated_at=now)
            order.status = OrderStatus.CANCELLED
            order.save(update_fields=["status", "updated_at"])

            payment = Payment.objects.filter(order=order).first()
            if payment is not None:
                payment.status = PaymentStatus.REFUNDED
                payment.save(update_fields=["status"])

            notify_order_cancelled(order.id)

            serialized_order = serialize_order(order_queryset().get(pk=order.pk))

        return Response({"ok": True, "order": serialized_order}, status=status.HTTP_200_OK)
