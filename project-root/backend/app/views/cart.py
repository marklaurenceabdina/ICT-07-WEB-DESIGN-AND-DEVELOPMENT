from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie

from app.services import get_cart_for_request, get_selected_cart_item_ids, serialize_cart


@ensure_csrf_cookie
def cart_detail(request):
    cart = get_cart_for_request(request)
    selected_ids = get_selected_cart_item_ids(request, cart)
    return render(request, "cart/detail.html", {"cart": serialize_cart(cart, selected_ids)})
