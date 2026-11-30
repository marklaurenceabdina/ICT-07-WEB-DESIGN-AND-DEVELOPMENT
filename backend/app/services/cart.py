from decimal import Decimal

from app.models import Cart, CartItem


def get_cart_for_request(request):
    if request.user.is_authenticated:
        cart, _ = Cart.objects.get_or_create(customer=request.user)
        return cart

    if not request.session.session_key:
        request.session.create()

    cart, _ = Cart.objects.get_or_create(session_key=request.session.session_key)
    return cart


def available_stock(product):
    inventory = getattr(product, "inventory", None)
    return inventory.quantity_on_hand if inventory is not None else 0


def merge_session_cart(session_key, user):
    if not session_key:
        return

    anonymous_cart = Cart.objects.filter(
        session_key=session_key,
        customer__isnull=True,
    ).first()
    if anonymous_cart is None:
        return

    user_cart, _ = Cart.objects.get_or_create(customer=user)

    for item in anonymous_cart.items.select_related("product__inventory"):
        stock = available_stock(item.product)
        existing = user_cart.items.filter(product=item.product).first()

        if existing is not None:
            existing.quantity = min(existing.quantity + item.quantity, stock)
            if existing.quantity < 1:
                existing.delete()
            else:
                if not existing.added_price:
                    existing.added_price = item.product.price
                existing.save()
            continue

        quantity = min(item.quantity, stock)
        if quantity > 0:
            CartItem.objects.create(
                cart=user_cart,
                product=item.product,
                quantity=quantity,
                added_price=item.product.price,
            )

    anonymous_cart.delete()


def serialize_cart(cart):
    items = []
    vendor_groups = {}
    total = Decimal("0.00")
    count = 0

    for item in cart.items.select_related("product__vendor", "product__inventory").order_by("id"):
        stock = available_stock(item.product)
        current_price = item.product.price
        added_price = item.added_price or current_price
        line_total = current_price * item.quantity
        vendor = item.product.vendor.company_name
        entry = {
            "id": item.id,
            "product_id": item.product_id,
            "slug": item.product.slug,
            "name": item.product.name,
            "image_url": item.product.image_url or "",
            "vendor": vendor,
            "price": str(current_price),
            "current_price": str(current_price),
            "added_price": str(added_price),
            "quantity": item.quantity,
            "line_total": str(line_total),
            "stock": stock,
            "price_changed": current_price != added_price,
            "unavailable": stock == 0,
            "stock_shortage": item.quantity > stock,
        }
        items.append(entry)
        if vendor not in vendor_groups:
            vendor_groups[vendor] = {
                "vendor": vendor,
                "items": [],
                "subtotal": Decimal("0.00"),
                "count": 0,
            }
        group = vendor_groups[vendor]
        group["items"].append(entry)
        group["subtotal"] += line_total
        group["count"] += item.quantity
        total += line_total
        count += item.quantity

    groups = []
    for group in vendor_groups.values():
        groups.append(
            {
                "vendor": group["vendor"],
                "items": group["items"],
                "count": group["count"],
                "subtotal": str(group["subtotal"]),
            }
        )

    return {
        "items": items,
        "count": count,
        "total": str(total),
        "subtotal": str(total),
        "grand_total": str(total),
        "vendor_groups": groups,
        "vendor_subtotals": [
            {"vendor": group["vendor"], "total": group["subtotal"], "count": group["count"]}
            for group in groups
        ],
    }
