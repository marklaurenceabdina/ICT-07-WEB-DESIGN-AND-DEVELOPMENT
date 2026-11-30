from rest_framework import serializers

SORT_CHOICES = (
    ("relevance", "Relevance"),
    ("price_asc", "Price low to high"),
    ("price_desc", "Price high to low"),
    ("rating", "Top rated"),
    ("newest", "Newest"),
)

SORT_ORDER = {
    "relevance": ("name",),
    "price_asc": ("price", "name"),
    "price_desc": ("-price", "name"),
    "rating": ("-avg_rating", "name"),
    "newest": ("-created_at", "name"),
}


class CatalogFilterSerializer(serializers.Serializer):
    q = serializers.CharField(max_length=200, required=False, allow_blank=True)
    category = serializers.CharField(max_length=120, required=False, allow_blank=True)
    min_price = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        required=False,
        allow_null=True,
    )
    max_price = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        required=False,
        allow_null=True,
    )
    rating = serializers.FloatField(required=False, allow_null=True, min_value=0, max_value=5)
    sort = serializers.ChoiceField(choices=SORT_CHOICES, required=False, default="relevance")
    page = serializers.IntegerField(required=False, min_value=1, default=1)
    page_size = serializers.IntegerField(required=False, min_value=1, max_value=48, default=12)

    def validate(self, attrs):
        min_price = attrs.get("min_price")
        max_price = attrs.get("max_price")
        if min_price is not None and max_price is not None and min_price > max_price:
            raise serializers.ValidationError(
                {"max_price": "Maximum price must be greater than or equal to minimum price."}
            )
        return attrs


def serialize_catalog_product(product):
    rating = getattr(product, "avg_rating", None)
    return {
        "id": product.id,
        "name": product.name,
        "description": product.description,
        "price": str(product.price),
        "vendor": product.vendor.company_name,
        "category": product.category.name,
        "category_slug": product.category.slug,
        "image_url": product.image_url,
        "stock": getattr(product.inventory, "quantity_on_hand", 0),
        "rating": round(float(rating), 2) if rating is not None else None,
        "review_count": getattr(product, "review_count", 0),
        "created_at": product.created_at.isoformat(),
    }
