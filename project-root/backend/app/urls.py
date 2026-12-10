from django.contrib.auth.views import LogoutView
from django.http import JsonResponse
from django.urls import path
from django.views.generic import RedirectView

from app.controllers import (
    CartItemAPIView,
    CartItemDetailAPIView,
    CartSelectionAPIView,
    CatalogProductsAPIView,
    CustomerOrderCancelAPIView,
    CustomerOrderListAPIView,
    NotificationListAPIView,
    NotificationReadAllAPIView,
    NotificationReadAPIView,
    NotificationStreamAPIView,
    ProductDetailAPIView,
    VendorApprovalAPIView,
    VendorInventoryDetailAPIView,
    VendorMetricsAPIView,
    VendorOrderStatusAPIView,
    VendorProductDetailAPIView,
    VendorSalesCSVAPIView,
    VendorSalesPDFAPIView,
)
from app.views import (
    checkout_start,
    CheckoutView,
    MarketplaceLoginView,
    SignupView,
    cart_detail,
    catalog,
    order_detail,
    order_list,
    platform_dashboard,
    vendor_home,
    vendor_order_list,
    vendor_product_list,
    vendor_product_new,
)


def health(request):
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("health/", health, name="health"),
    path("", catalog, name="catalog"),
    path("api/catalog/products/", CatalogProductsAPIView.as_view(), name="api-catalog-products"),
    path("api/products/<int:pk>/", ProductDetailAPIView.as_view(), name="api-product-detail"),
    path("api/notifications/stream/", NotificationStreamAPIView.as_view(), name="api-notifications-stream"),
    path("api/notifications/", NotificationListAPIView.as_view(), name="api-notifications"),
    path(
        "api/notifications/<int:pk>/read/",
        NotificationReadAPIView.as_view(),
        name="api-notification-read",
    ),
    path(
        "api/notifications/read-all/",
        NotificationReadAllAPIView.as_view(),
        name="api-notifications-read-all",
    ),
    path("accounts/signup/", SignupView.as_view(), name="signup"),
    path("accounts/login/", MarketplaceLoginView.as_view(), name="login"),
    path("accounts/logout/", LogoutView.as_view(next_page="/"), name="logout"),
    path("cart/", cart_detail, name="cart-detail"),
    path("api/cart/selection/", CartSelectionAPIView.as_view(), name="api-cart-selection"),
    path("api/cart/items/", CartItemAPIView.as_view(), name="api-cart-items"),
    path(
        "api/cart/items/<int:pk>/",
        CartItemDetailAPIView.as_view(),
        name="api-cart-item-detail",
    ),
    path("checkout/start/", checkout_start, name="checkout-start"),
    path("checkout/", CheckoutView.as_view(), name="checkout"),
    path("orders/", order_list, name="order-list"),
    path("orders/<int:pk>/", order_detail, name="order-detail"),
    path("api/customer/orders/", CustomerOrderListAPIView.as_view(), name="api-customer-orders"),
    path(
        "api/customer/orders/<int:pk>/cancel/",
        CustomerOrderCancelAPIView.as_view(),
        name="api-customer-order-cancel",
    ),
    path(
        "customer/",
        RedirectView.as_view(pattern_name="cart-detail", permanent=False),
        name="customer-home",
    ),
    path("vendor/", vendor_home, name="vendor-home"),
    path("vendor/orders/", vendor_order_list, name="vendor-orders"),
    path("vendor/products/", vendor_product_list, name="vendor-products"),
    path("vendor/products/new/", vendor_product_new, name="vendor-product-new"),
    path("api/vendor/metrics/", VendorMetricsAPIView.as_view(), name="api-vendor-metrics"),
    path("api/vendor/reports/sales.csv/", VendorSalesCSVAPIView.as_view(), name="api-vendor-sales-csv"),
    path("api/vendor/reports/sales.pdf/", VendorSalesPDFAPIView.as_view(), name="api-vendor-sales-pdf"),
    path(
        "api/vendor/inventory/<int:pk>/",
        VendorInventoryDetailAPIView.as_view(),
        name="api-vendor-inventory-detail",
    ),
    path(
        "api/vendor/products/<int:pk>/",
        VendorProductDetailAPIView.as_view(),
        name="api-vendor-product-detail",
    ),
    path(
        "api/vendor/orders/<int:pk>/status/",
        VendorOrderStatusAPIView.as_view(),
        name="api-vendor-order-status",
    ),
    path("platform/", platform_dashboard, name="platform-dashboard"),
    path(
        "api/admin/vendors/<int:pk>/approval/",
        VendorApprovalAPIView.as_view(),
        name="api-vendor-approval",
    ),
]
