from datetime import timedelta

from django.db.models import F
from django.http import JsonResponse
from django.utils import timezone

from app.models import AuditLog, RateLimitEvent

MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
RATE_LIMIT_REQUESTS = 60
RATE_LIMIT_WINDOW = timedelta(minutes=1)
AUDIT_PREFIXES = ("/api/admin/", "/api/vendor/", "/vendor/products/new/")
RATE_LIMIT_AUDIT_EXEMPT_PATHS = {"/api/notifications/stream/"}


def client_ip(request):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


class RateLimitAuditMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        is_exempt = request.path in RATE_LIMIT_AUDIT_EXEMPT_PATHS
        if request.path.startswith("/api/") and not is_exempt:
            limited = self.apply_rate_limit(request)
            if limited is not None:
                return limited

        response = self.get_response(request)
        if not is_exempt:
            self.write_audit(request, response.status_code)
        return response

    def apply_rate_limit(self, request):
        identity = (
            f"user:{request.user.id}"
            if request.user.is_authenticated
            else f"ip:{client_ip(request) or 'anonymous'}"
        )
        now = timezone.now()
        window_start = now.replace(second=0, microsecond=0)
        window_end = window_start + RATE_LIMIT_WINDOW
        if now >= window_end:
            window_end = window_start + timedelta(minutes=1)

        event, created = RateLimitEvent.objects.get_or_create(
            identity_key=identity,
            endpoint=request.path,
            window_start=window_start,
            defaults={"hit_count": 1},
        )
        if not created:
            RateLimitEvent.objects.filter(pk=event.pk).update(hit_count=F("hit_count") + 1)
            event.refresh_from_db(fields=["hit_count"])

        if event.hit_count > RATE_LIMIT_REQUESTS:
            return JsonResponse(
                {"detail": "Request rate limit exceeded"},
                status=429,
            )
        return None

    def write_audit(self, request, status_code):
        if request.method not in MUTATING_METHODS:
            return
        if not request.path.startswith(AUDIT_PREFIXES):
            return

        user = request.user if request.user.is_authenticated else None
        AuditLog.objects.create(
            user=user,
            action=f"{request.method} {request.path}",
            target_type="api",
            target_id=None,
            ip_address=client_ip(request),
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
            metadata={"status_code": status_code, "method": request.method},
        )
