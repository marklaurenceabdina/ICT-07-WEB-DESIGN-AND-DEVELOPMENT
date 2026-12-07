from decimal import Decimal

from app.models import Cart, CartItem

CART_SELECTION_KEY = "cart_selected_item_ids"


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


def parse_cart_item_ids(raw_value):
    if raw_value is None:
        return []
    if isinstance(raw_value, (str, bytes)):
        return []
    if not isinstance(raw_value, (list, tuple)):
        return []

    item_ids = []
    for value in raw_value:
        if isinstance(value, bool):
            continue
        try:
            parsed = int(value)
        except (TypeError, ValueError):
            continue
        if parsed > 0 and parsed not in item_ids:
            item_ids.append(parsed)
    return item_ids


def cart_item_is_selectable(item, stock=None):
    available = available_stock(item.product) if stock is None else stock
    return available > 0 and item.quantity <= available


def get_selected_cart_item_ids(request, cart, *, default_to_selectable=True):
    valid_ids = set(cart.items.values_list("id", flat=True))
    has_key = CART_SELECTION_KEY in request.session

    if not has_key:
        if not default_to_selectable:
            return set()
        selected_ids = {
            item.id
            for item in cart.items.select_related("product__inventory")
            if cart_item_is_selectable(item)
        }
        request.session[CART_SELECTION_KEY] = sorted(selected_ids & valid_ids)
        return selected_ids & valid_ids

    selected_ids = set(parse_cart_item_ids(request.session.get(CART_SELECTION_KEY, [])))
    cleaned = selected_ids & valid_ids
    if cleaned != selected_ids or request.session.get(CART_SELECTION_KEY) != sorted(cleaned):
        request.session[CART_SELECTION_KEY] = sorted(cleaned)
    return cleaned


def set_selected_cart_item_ids(request, item_ids):
    request.session[CART_SELECTION_KEY] = sorted(set(parse_cart_item_ids(item_ids)))
    return set(request.session[CART_SELECTION_KEY])


def clear_selected_cart_item_ids(request):
    request.session.pop(CART_SELECTION_KEY, None)


def _selected_summary(items):
    selected_items = [item for item in items if item["selected"] and item["selectable"]]
    total = sum((Decimal(item["line_total"]) for item in selected_items), Decimal("0.00"))
    return {
        "selected_count": len(selected_items),
        "selected_quantity": sum(item["quantity"] for item in selected_items),
        "selected_subtotal": str(total),
        "selected_total": str(total),
        "selected_item_ids": [item["id"] for item in selected_items],
    }


def serialize_cart(cart, selected_item_ids=None):
    items = []
    vendor_groups = {}
    total = Decimal("0.00")
    count = 0
    selected_set = {int(item_id) for item_id in (selected_item_ids or [])}

    for item in cart.items.select_related("product__vendor", "product__inventory").order_by("id"):
        stock = available_stock(item.product)
        current_price = item.product.price
        added_price = item.added_price or current_price
        line_total = current_price * item.quantity
        vendor = item.product.vendor.company_name
        selectable = cart_item_is_selectable(item, stock)
        selected = item.id in selected_set and selectable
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
            "selectable": selectable,
            "selected": selected,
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
        selectable_items = [item for item in group["items"] if item["selectable"]]
        selected_items = [item for item in selectable_items if item["selected"]]
        groups.append(
            {
                "vendor": group["vendor"],
                "items": group["items"],
                "count": group["count"],
                "subtotal": str(group["subtotal"]),
                "selectable_count": len(selectable_items),
                "selected_count": len(selected_items),
                "all_selectable_selected": bool(selectable_items) and len(selected_items) == len(selectable_items),
            }
        )

    selected = _selected_summary(items)
    selectable_count = sum(1 for item in items if item["selectable"])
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
        "selectable_count": selectable_count,
        **selected,
        "all_selectable_selected": selectable_count > 0 and selected["selected_count"] == selectable_count,
    }
