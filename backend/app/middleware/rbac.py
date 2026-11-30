from urllib.parse import urlencode

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import redirect, render

from app.models import Role

API_RULES = (
    ("/api/cart/", Role.CUSTOMER),
    ("/api/vendor/", Role.VENDOR),
    ("/api/customer/", Role.CUSTOMER),
    ("/api/admin/", Role.ADMIN),
)

PAGE_RULES = (
    ("/vendor/", Role.VENDOR),
    ("/customer/", Role.CUSTOMER),
    ("/cart/", Role.CUSTOMER),
    ("/checkout/", Role.CUSTOMER),
    ("/orders/", Role.CUSTOMER),
    ("/admin/", Role.ADMIN),
    ("/platform/", Role.ADMIN),
)


def required_role_for_path(path):
    for prefix, role in API_RULES + PAGE_RULES:
        if path.startswith(prefix):
            return role
    return None


def wants_json(request):
    return (
        request.headers.get("x-requested-with") == "XMLHttpRequest"
        or "application/json" in request.headers.get("accept", "").lower()
    )


class RoleAccessMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        required_role = required_role_for_path(request.path)
        if required_role is None:
            return self.get_response(request)

        user = request.user
        if not user.is_authenticated:
            if request.path.startswith("/api/") or wants_json(request):
                return JsonResponse(
                    {"detail": "Authentication credentials were not provided."},
                    status=401,
                )
            login_url = f"{settings.LOGIN_URL}?{urlencode({'next': request.get_full_path()})}"
            return redirect(login_url)

        allowed = user.role == required_role
        if required_role == Role.ADMIN and user.is_superuser:
            allowed = True
        if (
            required_role == Role.ADMIN
            and request.path.startswith("/admin/")
            and user.is_staff
        ):
            allowed = True

        if not allowed:
            if request.path.startswith("/api/") or wants_json(request):
                return JsonResponse(
                    {"detail": "You do not have permission to perform this action."},
                    status=403,
                )
            return render(
                request,
                "errors/403.html",
                {"required_role": required_role},
                status=403,
            )

        return self.get_response(request)
