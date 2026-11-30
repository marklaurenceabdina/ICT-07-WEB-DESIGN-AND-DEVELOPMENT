from django.shortcuts import get_object_or_404, render

from app.models import Order


def order_list(request):
    orders = (
        Order.objects.filter(customer=request.user)
        .prefetch_related("vendor_orders__items__product")
        .order_by("-placed_at")
    )
    return render(request, "orders/list.html", {"orders": orders})


def order_detail(request, pk):
    order = get_object_or_404(
        Order.objects.filter(customer=request.user).prefetch_related(
            "vendor_orders__items__product",
            "payment",
        ),
        pk=pk,
    )
    return render(request, "orders/detail.html", {"order": order})
