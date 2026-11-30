from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie

from app.controllers.catalog import build_catalog_queryset
from app.models import Category
from app.serializers import CatalogFilterSerializer, serialize_catalog_product


@ensure_csrf_cookie
def catalog(request):
    defaults = CatalogFilterSerializer(data={})
    defaults.is_valid(raise_exception=True)
    filters = defaults.validated_data

    submitted = CatalogFilterSerializer(data=request.GET)
    if submitted.is_valid():
        filters = submitted.validated_data

    queryset = build_catalog_queryset(filters)
    products = [serialize_catalog_product(product) for product in queryset[:48]]
    categories = Category.objects.all().order_by("name")
    return render(
        request,
        "catalog/home.html",
        {
            "initial_products": products,
            "categories": categories,
            "initial_total": queryset.count(),
        },
    )
