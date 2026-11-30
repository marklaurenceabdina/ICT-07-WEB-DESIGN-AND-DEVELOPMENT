from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Q

from .catalog import Product


class Cart(models.Model):
    customer = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="cart",
    )
    session_key = models.CharField(max_length=40, null=True, blank=True, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(customer__isnull=False) | Q(session_key__isnull=False),
                name="chk_cart_identity",
            ),
        ]

    def __str__(self):
        return str(self.customer or self.session_key)


class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="cart_items")
    quantity = models.PositiveIntegerField(default=1)
    added_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    added_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["cart", "product"],
                name="uniq_cartitem_product",
            ),
            models.CheckConstraint(
                condition=Q(quantity__gte=1),
                name="chk_cartitem_qty_positive",
            ),
        ]

    def __str__(self):
        return f"{self.product.name} x {self.quantity}"
