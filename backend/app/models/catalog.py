from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

from .vendors import VendorProfile


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"
        indexes = [
            models.Index(fields=["name"], name="idx_category_name"),
        ]

    def __str__(self):
        return self.name


class Product(models.Model):
    vendor = models.ForeignKey(
        VendorProfile,
        on_delete=models.PROTECT,
        related_name="products",
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="products",
    )
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220)
    description = models.TextField(blank=True)
    price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    image_url = models.URLField(max_length=500, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["vendor", "slug"],
                name="uniq_product_vendor_slug",
            ),
            models.CheckConstraint(
                condition=Q(price__gte=Decimal("0.01")),
                name="chk_product_price_positive",
            ),
            models.CheckConstraint(
                condition=Q(price__gte=Decimal("0.00")),
                name="product_price_nonnegative",
            ),
        ]
        indexes = [
            models.Index(fields=["vendor", "is_active"], name="idx_product_vendor_active"),
            models.Index(fields=["category", "price"], name="idx_product_category_price"),
            models.Index(fields=["price"], name="idx_product_price"),
            models.Index(fields=["is_active", "created_at"], name="idx_product_active_created"),
            models.Index(fields=["name"], name="idx_product_name"),
        ]

    def __str__(self):
        return self.name


class Inventory(models.Model):
    product = models.OneToOneField(
        Product,
        on_delete=models.CASCADE,
        related_name="inventory",
    )
    quantity_on_hand = models.PositiveIntegerField(default=0)
    reorder_level = models.PositiveIntegerField(default=5)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["product_id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity_on_hand__gte=0),
                name="inventory_quantity_nonnegative",
            ),
        ]
        indexes = [
            models.Index(fields=["quantity_on_hand"], name="idx_inventory_quantity"),
        ]

    def __str__(self):
        return f"{self.product.name}: {self.quantity_on_hand}"


class ProductReview(models.Model):
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="reviews",
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reviews",
    )
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["product", "customer"],
                name="uniq_review_product_customer",
            ),
            models.CheckConstraint(
                condition=Q(rating__gte=1) & Q(rating__lte=5),
                name="chk_review_rating_range",
            ),
        ]
        indexes = [
            models.Index(fields=["product", "rating"], name="idx_review_product_rating"),
        ]

    def __str__(self):
        return f"{self.product.name}: {self.rating}/5"
