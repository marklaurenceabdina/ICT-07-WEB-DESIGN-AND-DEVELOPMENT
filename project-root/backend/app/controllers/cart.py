from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from app.models import CartItem, Product
from app.services import available_stock, get_cart_for_request, serialize_cart


def parse_positive_int(value):
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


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
        else:
            CartItem.objects.create(
                cart=cart,
                product=product,
                quantity=quantity,
                added_price=product.price,
            )

        return Response(serialize_cart(cart))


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
        return Response(serialize_cart(cart))

    def delete(self, request, pk):
        cart = get_cart_for_request(request)
        item = get_object_or_404(CartItem, pk=pk, cart=cart)
        item.delete()
        return Response(serialize_cart(cart))
