from django.contrib import messages
from django.shortcuts import redirect, render
from django.views import View

from app.forms import CheckoutForm
from app.services import (
    CheckoutError,
    create_checkout_order,
    get_cart_for_request,
    get_selected_cart_item_ids,
    serialize_cart,
    set_selected_cart_item_ids,
)


def stock_issues_for_cart(cart_data):
    return [
        {
            "name": item["name"],
            "available": item["stock"],
            "requested": item["quantity"],
        }
        for item in cart_data["items"]
        if item["quantity"] > item["stock"]
    ]


def parse_posted_selection(raw_selected, valid_ids):
    if not raw_selected:
        return None
    selected_ids = []
    for value in raw_selected:
        try:
            parsed = int(value)
        except (TypeError, ValueError):
            return "invalid"
        if parsed <= 0 or parsed in selected_ids:
            continue
        if parsed not in valid_ids:
            return "invalid"
        selected_ids.append(parsed)
    return set(selected_ids)


class CheckoutView(View):
    template_name = "cart/checkout.html"

    def get(self, request):
        cart = get_cart_for_request(request)
        cart_data = serialize_cart(cart, get_selected_cart_item_ids(request, cart))
        form = CheckoutForm(
            initial={
                "full_name": request.user.get_full_name() or request.user.username,
                "email": request.user.email,
            }
        )
        selected_ids = set(cart_data["selected_item_ids"])
        return render(
            request,
            self.template_name,
            {
                "form": form,
                "cart": cart_data,
                "checkout_items": [item for item in cart_data["items"] if item["id"] in selected_ids],
                "selected_count": cart_data["selected_count"],
                "selected_total": cart_data["selected_total"],
                "stock_issues": [],
            },
        )

    def post(self, request):
        cart = get_cart_for_request(request)
        raw_selected = request.POST.getlist("selected_item_ids")
        valid_ids = set(cart.items.values_list("id", flat=True))
        posted = parse_posted_selection(raw_selected, valid_ids)
        if posted == "invalid":
            form = CheckoutForm(request.POST)
            form.add_error(None, "One or more selected items are invalid")
            form.mark_invalid_fields()
            cart_data = serialize_cart(cart, get_selected_cart_item_ids(request, cart))
            selected_ids = set(cart_data["selected_item_ids"])
            checkout_items = [item for item in cart_data["items"] if item["id"] in selected_ids]
            return render(
                request,
                self.template_name,
                {
                    "form": form,
                    "cart": cart_data,
                    "checkout_items": checkout_items,
                    "selected_count": len(checkout_items),
                    "selected_total": cart_data["selected_total"],
                    "stock_issues": [],
                },
                status=403,
            )

        if posted is None:
            selected_ids = get_selected_cart_item_ids(request, cart)
        else:
            selected_ids = posted
            set_selected_cart_item_ids(request, selected_ids)

        cart_data = serialize_cart(cart, selected_ids)
        checkout_items = [item for item in cart_data["items"] if item["id"] in selected_ids]
        form = CheckoutForm(request.POST)
        stock_issues = []

        if not cart_data["items"]:
            form.add_error(None, "Cart is empty")
        elif not selected_ids:
            form.add_error(None, "Select at least one item")
            messages.error(request, "Select at least one item to continue to checkout.")
        elif not checkout_items:
            form.add_error(None, "One or more selected items are invalid")
            messages.error(request, "One or more selected items are invalid.")
        elif form.is_valid():
            try:
                order = create_checkout_order(
                    customer=request.user,
                    cart=cart,
                    shipping=form.cleaned_data,
                    payment_method=form.cleaned_data["payment_method"],
                    selected_item_ids=selected_ids,
                )
                remaining = cart_data["count"] - sum(item["quantity"] for item in checkout_items)
                request.session["cart_count"] = remaining
                return redirect("order-detail", pk=order.id)
            except CheckoutError as exc:
                form.add_error(None, str(exc))
                if "Insufficient stock" in str(exc):
                    stock_issues = stock_issues_for_cart({"items": checkout_items})
                    names = ", ".join(issue["name"] for issue in stock_issues) or "selected items"
                    messages.error(
                        request,
                        f"Order not placed. Insufficient stock for: {names}. Your cart was not changed.",
                    )
                    return redirect("cart-detail")

        form.mark_invalid_fields()
        cart_data = serialize_cart(cart, get_selected_cart_item_ids(request, cart))
        selected_ids = set(cart_data["selected_item_ids"])
        checkout_items = [item for item in cart_data["items"] if item["id"] in selected_ids]
        return render(
            request,
            self.template_name,
            {
                "form": form,
                "cart": cart_data,
                "checkout_items": checkout_items,
                "selected_count": len(checkout_items),
                "selected_total": cart_data["selected_total"],
                "stock_issues": stock_issues,
            },
        )
