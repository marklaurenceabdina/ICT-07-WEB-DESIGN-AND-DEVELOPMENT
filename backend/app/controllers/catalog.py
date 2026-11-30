from django.db.models import Avg, Count, Q
from rest_framework.response import Response
from rest_framework.views import APIView

from app.models import ApprovalStatus, Product
from app.serializers import SORT_ORDER, CatalogFilterSerializer, serialize_catalog_product


def build_catalog_queryset(filters):
    queryset = (
        Product.objects.filter(
            is_active=True,
            vendor__approval_status=ApprovalStatus.APPROVED,
        )
        .select_related("vendor", "category", "inventory")
        .annotate(
            avg_rating=Avg("reviews__rating"),
            review_count=Count("reviews", distinct=True),
        )
    )

    category = filters.get("category")
    search = filters.get("q")
    min_price = filters.get("min_price")
    max_price = filters.get("max_price")
    rating = filters.get("rating")

    if category:
        queryset = queryset.filter(category__slug=category)
    if search:
        queryset = queryset.filter(
            Q(name__icontains=search) | Q(description__icontains=search)
        )
    if min_price is not None:
        queryset = queryset.filter(price__gte=min_price)
    if max_price is not None:
        queryset = queryset.filter(price__lte=max_price)
    if rating is not None:
        queryset = queryset.filter(avg_rating__gte=rating)

    return queryset.order_by(*SORT_ORDER[filters.get("sort", "relevance")])


class CatalogProductsAPIView(APIView):
    def get(self, request):
        filter_serializer = CatalogFilterSerializer(data=request.query_params)
        filter_serializer.is_valid(raise_exception=True)
        filters = filter_serializer.validated_data

        queryset = build_catalog_queryset(filters)
        total = queryset.count()
        page = filters["page"]
        page_size = filters["page_size"]
        start = (page - 1) * page_size
        products = [serialize_catalog_product(product) for product in queryset[start : start + page_size]]

        return Response(
            {
                "products": products,
                "total": total,
                "page": page,
                "page_size": page_size,
                "has_more": start + page_size < total,
            }
        )
