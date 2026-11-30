from django.contrib.auth import get_user_model
from django.db import transaction

from app.models import Inventory, Notification, Order, OrderStatus, Product, VendorOrder

_STATUS_LABELS = {
    "CONFIRMED": "Confirmed",
    OrderStatus.PAID: "Confirmed",
    OrderStatus.PROCESSING: "Confirmed",
    OrderStatus.SHIPPED: "Shipped",
    OrderStatus.DELIVERED: "Delivered",
    OrderStatus.CANCELLED: "Cancelled",
}

__all__ = [
    "notify_low_stock",
    "notify_order_cancelled",
    "notify_order_placed",
    "notify_order_status",
    "queue_notification",
    "queue_sample_notifications",
]


def _order_suffix(order_number):
    return str(order_number)[-4:].upper()


def _create_notification(
    recipient_id,
    notification_type,
    title,
    message,
    related_url,
    related_order_id,
    related_product_id,
):
    if recipient_id is None:
        return
    Notification.objects.create(
        recipient_id=recipient_id,
        notification_type=notification_type,
        title=title,
        message=message,
        related_url=related_url,
        related_order_id=related_order_id,
        related_product_id=related_product_id,
    )


def queue_notification(
    recipient,
    notification_type,
    title,
    message,
    related_url="",
    related_order_id=None,
    related_product_id=None,
):
    recipient_id = getattr(recipient, "pk", None)
    transaction.on_commit(
        lambda: _create_notification(
            recipient_id,
            notification_type,
            title,
            message,
            related_url,
            related_order_id,
            related_product_id,
        )
    )


def notify_order_placed(order_id):
    def deliver():
        order = Order.objects.filter(pk=order_id).first()
        if order is None:
            return

        suffix = _order_suffix(order.order_number)
        vendor_orders = VendorOrder.objects.filter(parent_id=order.id).select_related("vendor__user")
        for vendor_order in vendor_orders:
            quantity = sum(vendor_order.items.values_list("quantity", flat=True))
            queue_notification(
                vendor_order.vendor.user,
                Notification.NotificationType.ORDER_PLACED,
                f"New order #{suffix}",
                f"New order #{suffix}: {quantity} items",
                "/vendor/orders/",
                order.id,
            )

        queue_notification(
            order.customer,
            Notification.NotificationType.ORDER_PLACED,
            "Order placed",
            f"Order {order.order_number} was placed successfully.",
            f"/orders/{order.id}/",
            order.id,
        )

    transaction.on_commit(deliver)


def notify_order_status(vendor_order_id, status):
    def deliver():
        vendor_order = (
            VendorOrder.objects.filter(pk=vendor_order_id)
            .select_related("parent__customer")
            .first()
        )
        if vendor_order is None:
            return

        order = vendor_order.parent
        suffix = _order_suffix(order.order_number)
        label = _STATUS_LABELS.get(status, status)
        notification_type = (
            Notification.NotificationType.ORDER_CANCELLED
            if status == OrderStatus.CANCELLED
            else Notification.NotificationType.ORDER_STATUS
        )
        queue_notification(
            order.customer,
            notification_type,
            f"Order #{suffix} status",
            f"Order #{suffix} status changed to {label} ({status}).",
            f"/orders/{order.id}/",
            order.id,
        )

    transaction.on_commit(deliver)


def notify_order_cancelled(order_id):
    def deliver():
        order = Order.objects.filter(pk=order_id).first()
        if order is None:
            return

        suffix = _order_suffix(order.order_number)
        queue_notification(
            order.customer,
            Notification.NotificationType.ORDER_CANCELLED,
            f"Order #{suffix} cancelled",
            f"Order #{suffix} was cancelled and refunded.",
            f"/orders/{order.id}/",
            order.id,
        )

    transaction.on_commit(deliver)


def notify_low_stock(product_id, was_low, is_low, quantity_on_hand=None, reorder_level=None):
    if was_low or not is_low:
        return

    def deliver():
        product = (
            Product.objects.filter(pk=product_id)
            .select_related("vendor__user")
            .first()
        )
        if product is None:
            return

        quantity = quantity_on_hand
        threshold = reorder_level
        if quantity is None or threshold is None:
            stock = Inventory.objects.filter(product_id=product_id).values_list(
                "quantity_on_hand",
                "reorder_level",
            ).first()
            if stock is not None:
                if quantity is None:
                    quantity = stock[0]
                if threshold is None:
                    threshold = stock[1]

        queue_notification(
            product.vendor.user,
            Notification.NotificationType.LOW_STOCK,
            f"Low stock: {product.name}",
            f"{product.name} is low on stock: {quantity} on hand (reorder level {threshold}).",
            "/vendor/products/",
            None,
            product.id,
        )

    transaction.on_commit(deliver)


def queue_sample_notifications():
    def deliver():
        users = get_user_model().objects
        customer = users.filter(username="customer").first()
        vendor_one = users.filter(username="vendor1").first()
        vendor_two = users.filter(username="vendor2").first()
        order = Order.objects.order_by("-id").first()

        if customer is not None:
            suffix = _order_suffix(order.order_number) if order is not None else "DEMO"
            title = f"Order #{suffix} status"
            if not Notification.objects.filter(recipient_id=customer.id, title=title).exists():
                _create_notification(
                    customer.id,
                    Notification.NotificationType.ORDER_STATUS,
                    title,
                    f"Order #{suffix} status changed to Shipped.",
                    f"/orders/{order.id}/" if order is not None else "/orders/",
                    order.id if order is not None else None,
                    None,
                )

        if vendor_one is not None:
            product = (
                Product.objects.filter(vendor__user_id=vendor_one.id)
                .select_related("vendor__user")
                .order_by("id")
                .first()
            )
            if product is not None:
                stock = Inventory.objects.filter(product_id=product.id).values_list(
                    "quantity_on_hand",
                    "reorder_level",
                ).first()
                quantity, threshold = stock if stock is not None else (0, 0)
                title = f"Low stock: {product.name}"
                if not Notification.objects.filter(recipient_id=vendor_one.id, title=title).exists():
                    _create_notification(
                        vendor_one.id,
                        Notification.NotificationType.LOW_STOCK,
                        title,
                        f"{product.name} is low on stock: {quantity} on hand "
                        f"(reorder level {threshold}).",
                        "/vendor/products/",
                        None,
                        product.id,
                    )

        if vendor_two is not None:
            suffix = _order_suffix(order.order_number) if order is not None else "DEMO"
            title = f"New order #{suffix}"
            if not Notification.objects.filter(recipient_id=vendor_two.id, title=title).exists():
                _create_notification(
                    vendor_two.id,
                    Notification.NotificationType.ORDER_PLACED,
                    title,
                    f"New order #{suffix}: 1 items",
                    "/vendor/orders/",
                    order.id if order is not None else None,
                    None,
                )

    transaction.on_commit(deliver)
