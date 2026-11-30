from django.contrib import admin

from .models import (
    AuditLog,
    Cart,
    CartItem,
    Category,
    CustomUser,
    Inventory,
    Notification,
    Order,
    OrderItem,
    Payment,
    Product,
    ProductReview,
    RateLimitEvent,
    StockMovement,
    VendorOrder,
    VendorProfile,
)

admin.site.register(CustomUser)
admin.site.register(VendorProfile)
admin.site.register(Category)
admin.site.register(Product)
admin.site.register(Inventory)
admin.site.register(ProductReview)
admin.site.register(Cart)
admin.site.register(CartItem)
admin.site.register(Order)
admin.site.register(VendorOrder)
admin.site.register(OrderItem)
admin.site.register(Payment)
admin.site.register(StockMovement)
admin.site.register(AuditLog)
admin.site.register(RateLimitEvent)
admin.site.register(Notification)
