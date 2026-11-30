from rest_framework.permissions import BasePermission

from app.models import Role


class IsCustomer(BasePermission):
    message = "Customer access required."

    def has_permission(self, request, view):
        user = request.user
        return user.is_authenticated and user.role == Role.CUSTOMER


class IsVendor(BasePermission):
    message = "Vendor access required."

    def has_permission(self, request, view):
        user = request.user
        return user.is_authenticated and user.role == Role.VENDOR


class IsAdmin(BasePermission):
    message = "Admin access required."

    def has_permission(self, request, view):
        user = request.user
        return user.is_authenticated and user.role == Role.ADMIN


class IsVendorOwnedObject(BasePermission):
    message = "You do not own this resource."

    def has_object_permission(self, request, view, obj):
        vendor = getattr(request.user, "vendor_profile", None)
        if vendor is None:
            return False
        owner = getattr(obj, "vendor", None)
        return owner is not None and owner.id == vendor.id
