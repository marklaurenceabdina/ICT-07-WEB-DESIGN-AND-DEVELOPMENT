from decimal import Decimal

from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase

from app.models import (
    Cart,
    Category,
    CustomUser,
    Inventory,
    Product,
    ProductReview,
    Role,
    VendorProfile,
)


class HealthEndpointTests(TestCase):
    def test_health_returns_ok(self):
        response = self.client.get("/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})


class ModelConstraintTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name="Electronics", slug="electronics")
        vendor_user = CustomUser.objects.create_user(
            username="vendor",
            password="VendorPass123!",
            role=Role.VENDOR,
        )
        self.vendor = VendorProfile.objects.create(
            user=vendor_user,
            company_name="Test Vendor",
            slug="test-vendor",
            contact_email="vendor@example.com",
        )
        self.product = Product.objects.create(
            vendor=self.vendor,
            category=self.category,
            name="Test Product",
            slug="test-product",
            price=Decimal("10.00"),
        )
        Inventory.objects.create(product=self.product, quantity_on_hand=5, reorder_level=2)

    def test_duplicate_review_is_rejected(self):
        customer = CustomUser.objects.create_user(
            username="customer",
            password="CustomerPass123!",
            role=Role.CUSTOMER,
        )
        ProductReview.objects.create(product=self.product, customer=customer, rating=5)

        with self.assertRaises(IntegrityError), transaction.atomic():
            ProductReview.objects.create(product=self.product, customer=customer, rating=4)

    def test_zero_price_is_rejected(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Product.objects.create(
                vendor=self.vendor,
                category=self.category,
                name="Invalid Product",
                slug="invalid-product",
                price=Decimal("0.00"),
            )

    def test_cart_requires_customer_or_session(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Cart.objects.create()


class SeedCommandTests(TestCase):
    def test_seed_command_is_idempotent(self):
        call_command("seed_demo", verbosity=0)
        first_counts = (
            CustomUser.objects.count(),
            VendorProfile.objects.count(),
            Category.objects.count(),
            Product.objects.count(),
            Inventory.objects.count(),
        )

        call_command("seed_demo", verbosity=0)
        second_counts = (
            CustomUser.objects.count(),
            VendorProfile.objects.count(),
            Category.objects.count(),
            Product.objects.count(),
            Inventory.objects.count(),
        )

        self.assertEqual(first_counts, second_counts)
