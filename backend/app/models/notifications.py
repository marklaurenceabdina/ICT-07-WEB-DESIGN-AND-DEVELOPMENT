from django.conf import settings
from django.db import models

from .catalog import Product
from .orders import Order


class Notification(models.Model):
    class NotificationType(models.TextChoices):
        ORDER_PLACED = "ORDER_PLACED", "Order placed"
        ORDER_STATUS = "ORDER_STATUS", "Order status changed"
        LOW_STOCK = "LOW_STOCK", "Low stock"
        ORDER_CANCELLED = "ORDER_CANCELLED", "Order cancelled"

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    notification_type = models.CharField(max_length=30, choices=NotificationType.choices)
    title = models.CharField(max_length=150)
    message = models.TextField()
    related_url = models.CharField(max_length=300, blank=True)
    related_order = models.ForeignKey(
        Order,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="notifications",
    )
    related_product = models.ForeignKey(
        Product,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="notifications",
    )
    is_read = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["recipient", "is_read", "created_at"], name="idx_notification_inbox"),
            models.Index(fields=["recipient", "id"], name="idx_notification_recipient_id"),
        ]

    def __str__(self):
        return self.title
