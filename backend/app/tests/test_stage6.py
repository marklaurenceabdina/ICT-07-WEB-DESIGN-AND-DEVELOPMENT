import json
from decimal import Decimal

from django.test import TestCase

from app.models import (
    ApprovalStatus,
    AuditLog,
    Cart,
    CartItem,
    Category,
    CustomUser,
    Inventory,
    Product,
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


class StageSixTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name="Electronics", slug="electronics")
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
        Inventory.objects.create(product=self.product, quantity_on_hand=5)

    def create_order(self):
        cart = Cart.objects.create(customer=self.customer)
        CartItem.objects.create(cart=cart, product=self.product, quantity=1)
        return create_checkout_order(customer=self.customer, cart=cart, shipping=SHIPPING)

    def test_vendor_sales_csv_export(self):
        self.create_order()
        self.client.force_login(self.vendor_user)

        response = self.client.get("/api/vendor/reports/sales.csv/")

        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response["Content-Type"])
        self.assertIn(b"Laptop", response.content)
        self.assertIn("attachment", response["Content-Disposition"])

    def test_vendor_sales_pdf_export(self):
        self.create_order()
        self.client.force_login(self.vendor_user)

        response = self.client.get("/api/vendor/reports/sales.pdf/")

        self.assertEqual(response.status_code, 200)
        self.assertIn("application/pdf", response["Content-Type"])
        self.assertTrue(response.content.startswith(b"%PDF"))

    def test_rate_limit_returns_429_after_threshold(self):
        for _ in range(60):
            response = self.client.get("/api/catalog/products/")
            self.assertEqual(response.status_code, 200)

        response = self.client.get("/api/catalog/products/")
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.json(), {"detail": "Request rate limit exceeded"})

    def test_admin_approval_writes_audit_log(self):
        self.client.force_login(self.admin)

        response = self.client.post(
            f"/api/admin/vendors/{self.vendor.id}/approval/",
            data=json.dumps({"action": "suspend"}),
            content_type="application/json",
            HTTP_X_FORWARDED_FOR="203.0.113.5",
            HTTP_USER_AGENT="TestAgent",
        )

        self.assertEqual(response.status_code, 200)
        log = AuditLog.objects.get(action__contains="/approval/")
        self.assertEqual(log.user, self.admin)
        self.assertEqual(str(log.ip_address), "203.0.113.5")
        self.assertEqual(log.user_agent, "TestAgent")
        self.assertEqual(log.metadata["status_code"], 200)
