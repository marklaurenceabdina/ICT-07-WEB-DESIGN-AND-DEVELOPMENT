from django.conf import settings
from django.db import models


class AuditLog(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    action = models.CharField(max_length=100, db_index=True)
    target_type = models.CharField(max_length=100)
    target_id = models.PositiveIntegerField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True)
    metadata = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "created_at"], name="idx_audit_user_created"),
            models.Index(fields=["action", "created_at"], name="idx_audit_action_created"),
        ]

    def __str__(self):
        return f"{self.action} at {self.created_at:%Y-%m-%d %H:%M}"


class RateLimitEvent(models.Model):
    identity_key = models.CharField(max_length=255)
    endpoint = models.CharField(max_length=200)
    window_start = models.DateTimeField(db_index=True)
    hit_count = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ["-window_start"]
        constraints = [
            models.UniqueConstraint(
                fields=["identity_key", "endpoint", "window_start"],
                name="uniq_rate_limit_window",
            ),
        ]

    def __str__(self):
        return f"{self.identity_key} {self.endpoint}: {self.hit_count}"
