from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from app.models import CartItem, Product
from app.services import (
    available_stock,
    cart_item_is_selectable,
    get_cart_for_request,
    get_selected_cart_item_ids,
    parse_cart_item_ids,
    serialize_cart,
    set_selected_cart_item_ids,
)


def parse_positive_int(value):
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


def cart_payload(request, cart, *, default_to_selectable=True):
    selected_ids = get_selected_cart_item_ids(request, cart, default_to_selectable=default_to_selectable)
    return serialize_cart(cart, selected_ids)


class CartItemAPIView(APIView):
    def post(self, request):
        product_id = parse_positive_int(request.data.get("product_id"))
        quantity = parse_positive_int(request.data.get("quantity", 1))

        if product_id is None or quantity is None:
            return Response(
                {"detail": "A valid product and quantity are required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        product = get_object_or_404(
            Product.objects.select_related("inventory"),
            pk=product_id,
            is_active=True,
        )
        cart = get_cart_for_request(request)
        existing = cart.items.filter(product=product).first()
        new_quantity = quantity if existing is None else existing.quantity + quantity

        if new_quantity > available_stock(product):
            return Response(
                {"detail": "Requested quantity exceeds available stock"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if existing is not None:
            existing.quantity = new_quantity
            existing.save()
            item = existing
        else:
            item = CartItem.objects.create(
                cart=cart,
                product=product,
                quantity=quantity,
                added_price=product.price,
            )

        selected_ids = get_selected_cart_item_ids(request, cart)
        selected_ids.add(item.id)
        set_selected_cart_item_ids(request, selected_ids)
        return Response(cart_payload(request, cart))


class CartSelectionAPIView(APIView):
    def post(self, request):
        cart = get_cart_for_request(request)
        raw_ids = request.data.get("selected_item_ids", [])
        selected_ids = set(parse_cart_item_ids(raw_ids))
        if raw_ids not in (None, []) and not isinstance(raw_ids, (list, tuple)):
            return Response(
                {"detail": "selected_item_ids must be a list"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        valid_ids = set(cart.items.values_list("id", flat=True))
        if any(item_id not in valid_ids for item_id in selected_ids):
            return Response(
                {"detail": "One or more selected items are invalid"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        selectable_ids = {
            item.id
            for item in cart.items.select_related("product__inventory")
            if cart_item_is_selectable(item)
        }
        if any(item_id not in selectable_ids for item_id in selected_ids):
            return Response(
                {"detail": "Only available in-stock items can be selected"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        set_selected_cart_item_ids(request, selected_ids)
        return Response(cart_payload(request, cart, default_to_selectable=False))


class CartItemDetailAPIView(APIView):
    def patch(self, request, pk):
        quantity = parse_positive_int(request.data.get("quantity"))
        if quantity is None:
            return Response(
                {"detail": "A valid quantity is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        cart = get_cart_for_request(request)
        item = get_object_or_404(
            CartItem.objects.select_related("product__inventory"),
            pk=pk,
            cart=cart,
        )

        if quantity > available_stock(item.product):
            return Response(
                {"detail": "Requested quantity exceeds available stock"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        item.quantity = quantity
        item.save()
        selected_ids = get_selected_cart_item_ids(request, cart)
        if not cart_item_is_selectable(item):
            selected_ids.discard(item.id)
        else:
            selected_ids.add(item.id)
        set_selected_cart_item_ids(request, selected_ids)
        return Response(cart_payload(request, cart))

    def delete(self, request, pk):
        cart = get_cart_for_request(request)
        item = get_object_or_404(CartItem, pk=pk, cart=cart)
        selected_ids = get_selected_cart_item_ids(request, cart)
        selected_ids.discard(item.id)
        item.delete()
        set_selected_cart_item_ids(request, selected_ids)
        return Response(cart_payload(request, cart))
