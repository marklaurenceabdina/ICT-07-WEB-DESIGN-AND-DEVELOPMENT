from decimal import Decimal
from uuid import uuid4

from django.db import transaction
from django.utils import timezone

from app.models import (
    ApprovalStatus,
    Inventory,
    Order,
    OrderItem,
    OrderStatus,
    Payment,
    PaymentMethod,
    PaymentStatus,
    Product,
    StockMovement,
    StockMovementType,
    VendorOrder,
)
from app.notifications.services import notify_low_stock, notify_order_placed


class CheckoutError(Exception):
    pass


SHIPPING_LIMITS = {
    "full_name": 150,
    "shipping_address": 2000,
    "city": 100,
    "region": 100,
    "postal_code": 30,
    "country": 100,
}


def _validate_shipping(customer, shipping):
    cleaned = {}

    for field in ("full_name", "shipping_address", "city", "postal_code", "country"):
        value = str(shipping.get(field, "") or "").strip()
        if not value:
            raise CheckoutError(f"{field.replace('_', ' ').title()} is required")
        if len(value) > SHIPPING_LIMITS[field]:
            raise CheckoutError(f"{field.replace('_', ' ').title()} is too long")
        cleaned[field] = value

    cleaned["region"] = str(shipping.get("region", "") or "").strip()
    if len(cleaned["region"]) > SHIPPING_LIMITS["region"]:
        raise CheckoutError("Region is too long")

    cleaned["email"] = str(shipping.get("email") or customer.email or "").strip()
    if not cleaned["email"]:
        raise CheckoutError("Email is required")

    return cleaned


def _unique_number(prefix):
    return f"{prefix}-{uuid4().hex[:20].upper()}"


def create_checkout_order(
    *,
    customer,
    cart,
    shipping,
    payment_method=PaymentMethod.CARD,
    before_lock=None,
    selected_item_ids=None,
):
    if not customer.is_customer:
        raise CheckoutError("Only customer accounts can check out")

    if cart.customer_id != customer.id:
        raise CheckoutError("Cart does not belong to this customer")

    if payment_method not in PaymentMethod.values:
        raise CheckoutError("Unsupported payment method")

    shipping_data = _validate_shipping(customer, shipping)

    with transaction.atomic():
        if before_lock is not None:
            before_lock()

        cart_items_qs = cart.items.select_related("product__vendor")
        if selected_item_ids is not None:
            normalized_ids = []
            for value in selected_item_ids:
                try:
                    parsed = int(value)
                except (TypeError, ValueError):
                    raise CheckoutError("Invalid cart selection")
                if parsed <= 0 or parsed in normalized_ids:
                    continue
                normalized_ids.append(parsed)
            if not normalized_ids:
                raise CheckoutError("Select at least one item")
            selected = list(cart_items_qs.filter(id__in=normalized_ids))
            if len(selected) != len(normalized_ids):
                raise CheckoutError("One or more selected items are invalid")
            cart_items = sorted(selected, key=lambda item: item.product_id)
        else:
            cart_items = list(cart_items_qs.order_by("product_id"))
        if not cart_items:
            raise CheckoutError("Cart is empty")

        product_ids = sorted({item.product_id for item in cart_items})
        requested = {}
        for item in cart_items:
            requested[item.product_id] = requested.get(item.product_id, 0) + item.quantity

        inventories = list(
            Inventory.objects.select_for_update()
            .filter(product_id__in=product_ids)
            .order_by("product_id")
        )
        inventory_map = {inventory.product_id: inventory for inventory in inventories}
        if len(inventory_map) != len(product_ids):
            raise CheckoutError("Inventory record missing for one or more products")

        products = list(
            Product.objects.select_for_update()
            .filter(id__in=product_ids)
            .select_related("vendor")
            .order_by("id")
        )
        product_map = {product.id: product for product in products}
        if len(product_map) != len(product_ids):
            raise CheckoutError("One or more products are unavailable")

        for product_id in product_ids:
            product = product_map[product_id]
            inventory = inventory_map[product_id]

            if not product.is_active:
                raise CheckoutError(f"{product.name} is no longer available")

            if product.vendor.approval_status != ApprovalStatus.APPROVED:
                raise CheckoutError(f"{product.vendor.company_name} is not approved")

            if requested[product_id] > inventory.quantity_on_hand:
                raise CheckoutError(f"Insufficient stock for {product.name}")

        total = sum(
            (product_map[product_id].price * requested[product_id] for product_id in product_ids),
            Decimal("0.00"),
        )

        order_number = _unique_number("ORD")
        while Order.objects.filter(order_number=order_number).exists():
            order_number = _unique_number("ORD")

        order = Order.objects.create(
            order_number=order_number,
            customer=customer,
            email_snapshot=shipping_data["email"],
            full_name=shipping_data["full_name"],
            shipping_address=shipping_data["shipping_address"],
            city=shipping_data["city"],
            region=shipping_data["region"],
            postal_code=shipping_data["postal_code"],
            country=shipping_data["country"],
            status=OrderStatus.PAID,
        )

        vendor_orders = {}
        for product_id in product_ids:
            product = product_map[product_id]
            if product.vendor_id not in vendor_orders:
                vendor_orders[product.vendor_id] = VendorOrder.objects.create(
                    parent=order,
                    vendor=product.vendor,
                    status=OrderStatus.PAID,
                )

        for product_id in product_ids:
            product = product_map[product_id]
            quantity = requested[product_id]
            vendor_order = vendor_orders[product.vendor_id]

            OrderItem.objects.create(
                vendor_order=vendor_order,
                product=product,
                product_name_snapshot=product.name,
                unit_price_snapshot=product.price,
                quantity=quantity,
            )

            inventory = inventory_map[product_id]
            was_low = inventory.quantity_on_hand <= inventory.reorder_level
            new_quantity = inventory.quantity_on_hand - quantity
            is_low = new_quantity <= inventory.reorder_level
            Inventory.objects.filter(pk=inventory.pk).update(quantity_on_hand=new_quantity)
            inventory.quantity_on_hand = new_quantity
            notify_low_stock(product.id, was_low, is_low, new_quantity, inventory.reorder_level)

            StockMovement.objects.create(
                product=product,
                order=order,
                vendor_order=vendor_order,
                movement_type=StockMovementType.ORDER_DEDUCTION,
                quantity_delta=-quantity,
                reason=f"Order {order.order_number}",
                actor=customer,
            )

        notify_order_placed(order.id)

        provider_reference = _unique_number("PAY")
        while Payment.objects.filter(provider_reference=provider_reference).exists():
            provider_reference = _unique_number("PAY")

        Payment.objects.create(
            order=order,
            method=payment_method,
            provider_reference=provider_reference,
            amount=total,
            status=PaymentStatus.PAID,
            paid_at=timezone.now(),
        )

        cart_item_ids = [item.id for item in cart_items]
        cart.items.filter(id__in=cart_item_ids).delete()
        return order
