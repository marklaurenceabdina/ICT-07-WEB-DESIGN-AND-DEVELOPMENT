from decimal import Decimal

from django.test import TestCase

from app.models import (
    ApprovalStatus,
    Category,
    CustomUser,
    Inventory,
    Product,
    Role,
    VendorProfile,
)


class CatalogEscapingTests(TestCase):
    def setUp(self):
        user = CustomUser.objects.create_user(
            username="xss-vendor",
            password="VendorPass123!",
            role=Role.VENDOR,
        )
        self.category = Category.objects.create(name="Electronics", slug="electronics")
        vendor = VendorProfile.objects.create(
            user=user,
            company_name="XSS Vendor",
            slug="xss-vendor",
            contact_email="xss@example.com",
            approval_status=ApprovalStatus.APPROVED,
        )
        product = Product.objects.create(
            vendor=vendor,
            category=self.category,
            name="<img src=x onerror=alert(1)>",
            slug="xss-product",
            price=Decimal("25.00"),
        )
        Inventory.objects.create(product=product, quantity_on_hand=4)

    def test_product_name_is_escaped_in_catalog_html(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "&lt;img", html=False)
        self.assertNotContains(response, "<img src=x onerror=alert(1)>")
