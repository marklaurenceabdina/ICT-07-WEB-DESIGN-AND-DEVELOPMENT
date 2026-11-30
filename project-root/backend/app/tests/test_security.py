import json
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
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
from app.permissions import vendor_products


class SecurityTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name="Electronics", slug="electronics")

        self.customer = CustomUser.objects.create_user(
            username="customer",
            password="PassFail123!",
            role=Role.CUSTOMER,
        )
        self.vendor_one_user = CustomUser.objects.create_user(
            username="vendor1",
            password="PassFail123!",
            role=Role.VENDOR,
        )
        self.vendor_two_user = CustomUser.objects.create_user(
            username="vendor2",
            password="PassFail123!",
            role=Role.VENDOR,
        )
        self.vendor_one = VendorProfile.objects.create(
            user=self.vendor_one_user,
            company_name="Vendor One",
            slug="vendor-one",
            contact_email="one@example.com",
            approval_status=ApprovalStatus.APPROVED,
        )
        self.vendor_two = VendorProfile.objects.create(
            user=self.vendor_two_user,
            company_name="Vendor Two",
            slug="vendor-two",
            contact_email="two@example.com",
            approval_status=ApprovalStatus.APPROVED,
        )
        self.product_one = Product.objects.create(
            vendor=self.vendor_one,
            category=self.category,
            name="Owned Product",
            slug="owned-product",
            price=Decimal("100.00"),
        )
        Inventory.objects.create(product=self.product_one, quantity_on_hand=5)

    def test_anonymous_vendor_page_redirects_to_login(self):
        response = self.client.get("/vendor/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response.url)
        self.assertIn("next=%2Fvendor%2F", response.url)

    def test_customer_cannot_open_vendor_page(self):
        self.client.force_login(self.customer)
        response = self.client.get("/vendor/")
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, "Access denied", status_code=403)

    def test_vendor_cannot_open_customer_page(self):
        self.client.force_login(self.vendor_one_user)
        response = self.client.get("/cart/")
        self.assertEqual(response.status_code, 403)

    def test_anonymous_vendor_api_returns_401(self):
        response = self.client.get(f"/api/vendor/products/{self.product_one.id}/")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(
            response.json(),
            {"detail": "Authentication credentials were not provided."},
        )

    def test_customer_vendor_api_returns_403(self):
        self.client.force_login(self.customer)
        response = self.client.get(f"/api/vendor/products/{self.product_one.id}/")
        self.assertEqual(response.status_code, 403)

    def test_vendor_can_update_own_product(self):
        self.client.force_login(self.vendor_one_user)
        response = self.client.patch(
            f"/api/vendor/products/{self.product_one.id}/",
            data=json.dumps({"price": "125.50", "is_active": False}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.product_one.refresh_from_db()
        self.assertEqual(self.product_one.price, Decimal("125.50"))
        self.assertFalse(self.product_one.is_active)

    def test_vendor_cannot_update_another_vendors_product(self):
        self.client.force_login(self.vendor_two_user)
        response = self.client.patch(
            f"/api/vendor/products/{self.product_one.id}/",
            data=json.dumps({"price": "1.00"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 404)
        self.product_one.refresh_from_db()
        self.assertEqual(self.product_one.price, Decimal("100.00"))

    def test_vendor_product_queryset_is_owner_scoped(self):
        other_product = Product.objects.create(
            vendor=self.vendor_two,
            category=self.category,
            name="Other Product",
            slug="other-product",
            price=Decimal("50.00"),
        )
        self.assertEqual(list(vendor_products(self.vendor_one)), [self.product_one])
        self.assertNotIn(other_product, vendor_products(self.vendor_one))

    def test_zero_price_stays_rejected_by_stricter_constraint(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Product.objects.create(
                vendor=self.vendor_one,
                category=self.category,
                name="Zero Price Product",
                slug="zero-price-product",
                price=Decimal("0.00"),
            )

    def test_negative_price_is_rejected(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Product.objects.create(
                vendor=self.vendor_one,
                category=self.category,
                name="Negative Price Product",
                slug="negative-price-product",
                price=Decimal("-1.00"),
            )

    def test_zero_stock_is_allowed(self):
        product = Product.objects.create(
            vendor=self.vendor_one,
            category=self.category,
            name="Zero Stock Product",
            slug="zero-stock-product",
            price=Decimal("20.00"),
        )
        inventory = Inventory.objects.create(product=product, quantity_on_hand=0)
        self.assertEqual(inventory.quantity_on_hand, 0)

    def test_negative_stock_is_rejected(self):
        with self.assertRaises(ValidationError):
            Inventory(product=self.product_one, quantity_on_hand=-1).full_clean()


class RoleAccessMiddlewareTests(TestCase):
    def setUp(self):
        self.customer = CustomUser.objects.create_user(
            username="rbac-customer",
            password="PassFail123!",
            role=Role.CUSTOMER,
        )
        self.admin = CustomUser.objects.create_user(
            username="rbac-admin",
            password="PassFail123!",
            role=Role.ADMIN,
        )
        self.staff = CustomUser.objects.create_user(
            username="rbac-staff",
            password="PassFail123!",
            role=Role.CUSTOMER,
            is_staff=True,
        )

    def test_unauthenticated_page_request_redirects_to_login(self):
        response = self.client.get("/customer/orders/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response.url)

    def test_forbidden_role_returns_403_page(self):
        self.client.force_login(self.customer)
        response = self.client.get("/platform/")
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, "Access denied", status_code=403)

    def test_allowed_role_returns_200(self):
        self.client.force_login(self.customer)
        response = self.client.get("/cart/")
        self.assertEqual(response.status_code, 200)

    def test_staff_user_can_open_django_admin(self):
        self.client.force_login(self.staff)
        response = self.client.get("/admin/")
        self.assertEqual(response.status_code, 200)

    def test_ajax_unauthenticated_request_returns_json_401(self):
        response = self.client.get(
            "/admin/",
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(
            response.json(),
            {"detail": "Authentication credentials were not provided."},
        )

    def test_ajax_forbidden_role_returns_json_403(self):
        self.client.force_login(self.customer)
        response = self.client.get("/admin/", HTTP_ACCEPT="application/json")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            response.json(),
            {"detail": "You do not have permission to perform this action."},
        )

    def test_admin_role_can_open_platform_dashboard(self):
        self.client.force_login(self.admin)
        response = self.client.get("/platform/")
        self.assertEqual(response.status_code, 200)
