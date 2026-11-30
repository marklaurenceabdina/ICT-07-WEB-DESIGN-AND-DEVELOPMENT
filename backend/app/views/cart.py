from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie

from app.services import get_cart_for_request, serialize_cart


@ensure_csrf_cookie
def cart_detail(request):
    cart = get_cart_for_request(request)
    return render(request, "cart/detail.html", {"cart": serialize_cart(cart)})
