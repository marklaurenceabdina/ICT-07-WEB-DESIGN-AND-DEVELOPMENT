from django.shortcuts import render

from app.models import AuditLog, VendorProfile


def platform_dashboard(request):
    vendors = VendorProfile.objects.select_related("user").order_by("company_name")
    audit_logs = AuditLog.objects.select_related("user").order_by("-created_at")[:20]
    return render(
        request,
        "platform/dashboard.html",
        {"vendors": vendors, "audit_logs": audit_logs},
    )
