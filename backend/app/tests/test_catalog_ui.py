from decimal import Decimal

from django.test import TestCase

from app.models import (
    ApprovalStatus,
    Category,
    CustomUser,
    Inventory,
    Product,
    ProductReview,
    Role,
    VendorProfile,
)


class CatalogApiTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name="Electronics", slug="electronics")
        self.customer = CustomUser.objects.create_user(
            username="customer",
            password="PassFail123!",
            role=Role.CUSTOMER,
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
        self.cheap = self.create_product("Cheap", "cheap", "10.00")
        self.expensive = self.create_product("Expensive", "expensive", "900.00")
        ProductReview.objects.create(product=self.expensive, customer=self.customer, rating=5)

    def create_product(self, name, slug, price):
        product = Product.objects.create(
            vendor=self.vendor,
            category=self.category,
            name=name,
            slug=slug,
            price=Decimal(price),
            image_url="",
        )
        Inventory.objects.create(product=product, quantity_on_hand=20)
        return product

    def test_catalog_page_renders_initial_cards_for_anonymous_user(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Showing 2 of 2 products")
        self.assertContains(response, f'data-product-id="{self.cheap.pk}"')
        self.assertContains(response, "Vendor One")

    def test_filter_endpoint_is_public_and_returns_expected_shape(self):
        response = self.client.get("/api/catalog/products/", {"sort": "price_asc"})

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(
            set(payload),
            {"products", "total", "page", "page_size", "has_more"},
        )
        self.assertEqual(payload["total"], 2)
        self.assertEqual(len(payload["products"]), 2)
        self.assertEqual(payload["products"][0]["name"], "Cheap")
        self.assertIn("vendor", payload["products"][0])
        self.assertIn("rating", payload["products"][0])
        self.assertIn("image_url", payload["products"][0])
        self.assertIn("stock", payload["products"][0])

    def test_sort_whitelist_orders_products(self):
        response = self.client.get("/api/catalog/products/", {"sort": "price_desc"})

        self.assertEqual(response.status_code, 200)
        names = [item["name"] for item in response.json()["products"]]
        self.assertEqual(names, ["Expensive", "Cheap"])
        self.assertEqual(response.json()["total"], 2)

    def test_invalid_sort_is_rejected(self):
        response = self.client.get("/api/catalog/products/", {"sort": "random"})

        self.assertEqual(response.status_code, 400)
        self.assertIn("sort", response.json())

    def test_price_validation_rejects_reversed_range(self):
        response = self.client.get(
            "/api/catalog/products/",
            {"min_price": "100", "max_price": "10"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("max_price", response.json())

    def test_product_fields_support_cards(self):
        response = self.client.get("/api/catalog/products/", {"sort": "rating"})

        product = response.json()["products"][0]
        self.assertEqual(product["review_count"], 1)
        self.assertEqual(product["rating"], 5.0)
        self.assertEqual(product["image_url"], "")
        self.assertEqual(product["stock"], 20)

    def test_pagination_preserves_filters(self):
        response = self.client.get(
            "/api/catalog/products/",
            {"category": "electronics", "page": "2", "page_size": "1"},
        )

        payload = response.json()
        self.assertEqual(payload["page"], 2)
        self.assertEqual(payload["total"], 2)
        self.assertEqual(len(payload["products"]), 1)
        self.assertFalse(payload["has_more"])
