from django.db.models import Avg, Count, Prefetch, Q
from django.shortcuts import get_object_or_404
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from app.models import ApprovalStatus, Product, ProductReview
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


def reviewer_display_name(user):
    full_name = user.get_full_name().strip()
    if full_name:
        return full_name
    return user.username


def serialize_product_detail(product):
    rating = getattr(product, "avg_rating", None)
    reviews = list(getattr(product, "recent_reviews", []))
    return {
        "id": product.id,
        "name": product.name,
        "description": product.description,
        "category": product.category.name,
        "vendor": product.vendor.company_name,
        "price": str(product.price),
        "stock": getattr(product.inventory, "quantity_on_hand", 0),
        "average_rating": round(float(rating), 2) if rating is not None else None,
        "review_count": getattr(product, "review_count", 0),
        "image_url": product.image_url,
        "reviews": [
            {
                "rating": review.rating,
                "comment": review.comment,
                "reviewer": reviewer_display_name(review.customer),
                "date": review.created_at.isoformat(),
            }
            for review in reviews
        ],
    }


class CatalogProductsAPIView(APIView):
    permission_classes = [AllowAny]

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


class ProductDetailAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, pk):
        recent_reviews = ProductReview.objects.select_related("customer").order_by(
            "-created_at", "-id"
        )[:5]
        queryset = (
            Product.objects.filter(
                pk=pk,
                is_active=True,
                vendor__approval_status=ApprovalStatus.APPROVED,
            )
            .select_related("vendor", "category", "inventory")
            .annotate(
                avg_rating=Avg("reviews__rating"),
                review_count=Count("reviews", distinct=True),
            )
            .prefetch_related(Prefetch("reviews", queryset=recent_reviews, to_attr="recent_reviews"))
        )
        product = get_object_or_404(queryset)
        return Response(serialize_product_detail(product))
