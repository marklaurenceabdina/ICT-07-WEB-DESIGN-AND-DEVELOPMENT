from django.shortcuts import redirect, render
from django.views import View

from app.forms import CheckoutForm
from app.services import CheckoutError, create_checkout_order, get_cart_for_request, serialize_cart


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


class CheckoutView(View):
    template_name = "cart/checkout.html"

    def get(self, request):
        cart = get_cart_for_request(request)
        form = CheckoutForm(
            initial={
                "full_name": request.user.get_full_name() or request.user.username,
                "email": request.user.email,
            }
        )
        return render(
            request,
            self.template_name,
            {"form": form, "cart": serialize_cart(cart), "stock_issues": []},
        )

    def post(self, request):
        cart = get_cart_for_request(request)
        cart_data = serialize_cart(cart)
        form = CheckoutForm(request.POST)
        stock_issues = []

        if form.is_valid():
            try:
                order = create_checkout_order(
                    customer=request.user,
                    cart=cart,
                    shipping=form.cleaned_data,
                    payment_method=form.cleaned_data["payment_method"],
                )
                return redirect("order-detail", pk=order.id)
            except CheckoutError as exc:
                form.add_error(None, str(exc))
                if "Insufficient stock" in str(exc):
                    stock_issues = stock_issues_for_cart(cart_data)

        form.mark_invalid_fields()
        return render(
            request,
            self.template_name,
            {"form": form, "cart": cart_data, "stock_issues": stock_issues},
        )
