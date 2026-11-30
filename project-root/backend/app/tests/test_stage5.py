import json
from decimal import Decimal

from django.test import TestCase

from app.models import (
    ApprovalStatus,
    Cart,
    CartItem,
    Category,
    CustomUser,
    Inventory,
    Product,
    ProductReview,
    Role,
    VendorProfile,
)
from app.services import create_checkout_order

SHIPPING = {
    "full_name": "Test Customer",
    "email": "buyer@example.com",
    "shipping_address": "1 Main Street",
    "city": "Test City",
    "region": "Test Region",
    "postal_code": "10000",
    "country": "Testland",
}


class StageFiveTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name="Electronics", slug="electronics")
        self.other_category = Category.objects.create(name="Office", slug="office")
        self.customer = CustomUser.objects.create_user(
            username="customer",
            password="PassFail123!",
            role=Role.CUSTOMER,
        )
        self.admin = CustomUser.objects.create_user(
            username="admin",
            password="PassFail123!",
            role=Role.ADMIN,
        )
        self.vendor_user = CustomUser.objects.create_user(
            username="vendor",
            password="PassFail123!",
            role=Role.VENDOR,
        )
        self.vendor = VendorProfile.objects.create(
            user=self.vendor_user,
            company_name="Vendor One",
            slug="vendor-one",
            contact_email="vendor@example.com",
            approval_status=ApprovalStatus.APPROVED,
        )
        self.product = Product.objects.create(
            vendor=self.vendor,
            category=self.category,
            name="Laptop",
            slug="laptop",
            price=Decimal("100.00"),
        )
        self.inventory = Inventory.objects.create(
            product=self.product,
            quantity_on_hand=2,
            reorder_level=5,
        )
        ProductReview.objects.create(
            product=self.product,
            customer=self.customer,
            rating=5,
        )

    def test_catalog_api_filters_by_category_price_and_rating(self):
        cheap = Product.objects.create(
            vendor=self.vendor,
            category=self.other_category,
            name="Notebook",
            slug="notebook",
            price=Decimal("10.00"),
        )
        Inventory.objects.create(product=cheap, quantity_on_hand=20)
        ProductReview.objects.create(product=cheap, customer=self.customer, rating=2)

        response = self.client.get(
            "/api/catalog/products/",
            {
                "category": "electronics",
                "min_price": "50",
                "max_price": "150",
                "rating": "4",
            },
        )

        self.assertEqual(response.status_code, 200)
        names = [item["name"] for item in response.json()["products"]]
        self.assertEqual(names, ["Laptop"])
        self.assertEqual(response.json()["products"][0]["rating"], 5.0)

    def test_vendor_metrics_api_returns_chart_data_and_low_stock(self):
        cart = Cart.objects.create(customer=self.customer)
        CartItem.objects.create(cart=cart, product=self.product, quantity=1)
        create_checkout_order(customer=self.customer, cart=cart, shipping=SHIPPING)
        self.client.force_login(self.vendor_user)

        response = self.client.get("/api/vendor/metrics/")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["daily"][0]["value"], 100.0)
        self.assertEqual(payload["monthly"][0]["value"], 100.0)
        self.assertEqual(payload["low_stock"][0]["product"], "Laptop")

    def test_vendor_can_update_inventory(self):
        self.client.force_login(self.vendor_user)

        response = self.client.patch(
            f"/api/vendor/inventory/{self.inventory.id}/",
            data=json.dumps({"quantity_on_hand": 12, "reorder_level": 4}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        self.inventory.refresh_from_db()
        self.assertEqual(self.inventory.quantity_on_hand, 12)
        self.assertEqual(self.inventory.reorder_level, 4)

    def test_vendor_product_creation_creates_inventory(self):
        self.client.force_login(self.vendor_user)

        response = self.client.post(
            "/vendor/products/new/",
            {
                "category": self.category.id,
                "name": "Monitor",
                "slug": "monitor",
                "description": "24 inch monitor",
                "price": "250.00",
                "is_active": "on",
                "initial_stock": 7,
                "reorder_level": 3,
            },
        )

        self.assertEqual(response.status_code, 302)
        product = Product.objects.get(slug="monitor")
        self.assertEqual(product.vendor, self.vendor)
        self.assertEqual(product.inventory.quantity_on_hand, 7)

    def test_admin_can_approve_vendor(self):
        pending_vendor = VendorProfile.objects.create(
            user=CustomUser.objects.create_user(
                username="pending-vendor",
                password="PassFail123!",
                role=Role.VENDOR,
            ),
            company_name="Pending Vendor",
            slug="pending-vendor",
            contact_email="pending@example.com",
        )
        self.client.force_login(self.admin)

        response = self.client.post(
            f"/api/admin/vendors/{pending_vendor.id}/approval/",
            data=json.dumps({"action": "approve"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        pending_vendor.refresh_from_db()
        self.assertEqual(pending_vendor.approval_status, ApprovalStatus.APPROVED)

    def test_customer_cannot_open_platform_page(self):
        self.client.force_login(self.customer)
        response = self.client.get("/platform/")
        self.assertEqual(response.status_code, 403)
