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
    Order,
    Product,
    Role,
    VendorOrder,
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


class StageFourFixtureMixin:
    def create_user(self, username, role):
        return CustomUser.objects.create_user(
            username=username,
            password="PassFail123!",
            email=f"{username}@example.com",
            role=role,
        )

    def create_cart(self, customer, product, quantity):
        cart = Cart.objects.create(customer=customer)
        CartItem.objects.create(cart=cart, product=product, quantity=quantity)
        return cart


class StageFourTests(StageFourFixtureMixin, TestCase):
    def setUp(self):
        self.category = Category.objects.create(name="Electronics", slug="electronics")
        self.customer = self.create_user("customer", Role.CUSTOMER)
        self.other_customer = self.create_user("other-customer", Role.CUSTOMER)
        self.vendor_user = self.create_user("vendor", Role.VENDOR)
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
        Inventory.objects.create(product=self.product, quantity_on_hand=10)

    def test_customer_signup_creates_user_without_vendor_profile(self):
        response = self.client.post(
            "/accounts/signup/",
            {
                "username": "new-customer",
                "email": "new-customer@example.com",
                "role": Role.CUSTOMER,
                "password1": "PassFail123!",
                "password2": "PassFail123!",
            },
        )

        self.assertEqual(response.status_code, 302)
        user = CustomUser.objects.get(username="new-customer")
        self.assertEqual(user.role, Role.CUSTOMER)
        self.assertFalse(VendorProfile.objects.filter(user=user).exists())

    def test_vendor_signup_creates_pending_vendor_profile(self):
        response = self.client.post(
            "/accounts/signup/",
            {
                "username": "new-vendor",
                "email": "new-vendor@example.com",
                "role": Role.VENDOR,
                "company_name": "New Vendor",
                "contact_email": "contact@newvendor.example.com",
                "password1": "PassFail123!",
                "password2": "PassFail123!",
            },
        )

        self.assertEqual(response.status_code, 302)
        vendor = VendorProfile.objects.get(user__username="new-vendor")
        self.assertEqual(vendor.company_name, "New Vendor")
        self.assertEqual(vendor.approval_status, ApprovalStatus.PENDING)

    def test_login_merges_anonymous_cart(self):
        session = self.client.session
        session.save()
        anonymous_cart = Cart.objects.create(session_key=session.session_key)
        CartItem.objects.create(cart=anonymous_cart, product=self.product, quantity=2)
        user_cart = self.create_cart(self.customer, self.product, 1)

        response = self.client.post(
            "/accounts/login/",
            {
                "username": "customer",
                "password": "PassFail123!",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertFalse(Cart.objects.filter(pk=anonymous_cart.pk).exists())
        user_cart.refresh_from_db()
        self.assertEqual(user_cart.items.get(product=self.product).quantity, 3)

    def test_cart_api_requires_customer_role(self):
        self.client.force_login(self.vendor_user)
        response = self.client.post(
            "/api/cart/items/",
            data=json.dumps({"product_id": self.product.id, "quantity": 1}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)

    def test_cart_api_add_update_remove(self):
        self.client.force_login(self.customer)

        add_response = self.client.post(
            "/api/cart/items/",
            data=json.dumps({"product_id": self.product.id, "quantity": 1}),
            content_type="application/json",
        )
        self.assertEqual(add_response.status_code, 200)
        self.assertEqual(add_response.json()["count"], 1)
        item_id = add_response.json()["items"][0]["id"]

        patch_response = self.client.patch(
            f"/api/cart/items/{item_id}/",
            data=json.dumps({"quantity": 3}),
            content_type="application/json",
        )
        self.assertEqual(patch_response.status_code, 200)
        self.assertEqual(patch_response.json()["count"], 3)
        self.assertEqual(patch_response.json()["total"], "300.00")

        delete_response = self.client.delete(f"/api/cart/items/{item_id}/")
        self.assertEqual(delete_response.status_code, 200)
        self.assertEqual(delete_response.json()["count"], 0)

    def test_checkout_page_creates_order(self):
        self.client.force_login(self.customer)
        self.create_cart(self.customer, self.product, 2)

        response = self.client.post("/checkout/", {**SHIPPING, "payment_method": "CARD"})

        order = Order.objects.get(customer=self.customer)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, f"/orders/{order.id}/")
        self.assertEqual(order.vendor_orders.count(), 1)

    def test_customer_cannot_view_another_customers_order(self):
        own_order = create_checkout_order(
            customer=self.customer,
            cart=self.create_cart(self.customer, self.product, 1),
            shipping=SHIPPING,
        )
        other_order = create_checkout_order(
            customer=self.other_customer,
            cart=self.create_cart(self.other_customer, self.product, 1),
            shipping=SHIPPING,
        )
        self.client.force_login(self.customer)

        self.assertEqual(self.client.get(f"/orders/{own_order.id}/").status_code, 200)
        self.assertEqual(self.client.get(f"/orders/{other_order.id}/").status_code, 404)

    def test_vendor_order_list_is_owner_scoped(self):
        own_order = create_checkout_order(
            customer=self.customer,
            cart=self.create_cart(self.customer, self.product, 1),
            shipping=SHIPPING,
        )
        other_vendor_user = self.create_user("vendor2", Role.VENDOR)
        other_vendor = VendorProfile.objects.create(
            user=other_vendor_user,
            company_name="Vendor Two",
            slug="vendor-two",
            contact_email="vendor2@example.com",
            approval_status=ApprovalStatus.APPROVED,
        )
        other_product = Product.objects.create(
            vendor=other_vendor,
            category=self.category,
            name="Monitor",
            slug="monitor",
            price=Decimal("50.00"),
        )
        Inventory.objects.create(product=other_product, quantity_on_hand=5)
        other_order = Order.objects.create(
            order_number="ORD-OTHER",
            customer=self.customer,
            full_name=SHIPPING["full_name"],
            email_snapshot=SHIPPING["email"],
            shipping_address=SHIPPING["shipping_address"],
            city=SHIPPING["city"],
            region=SHIPPING["region"],
            postal_code=SHIPPING["postal_code"],
            country=SHIPPING["country"],
        )
        VendorOrder.objects.create(parent=other_order, vendor=other_vendor)
        self.client.force_login(self.vendor_user)

        response = self.client.get("/vendor/orders/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, own_order.order_number)
        self.assertNotContains(response, other_order.order_number)
