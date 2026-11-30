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
    Role,
    VendorProfile,
)
from app.services import serialize_cart


class CartUiSerializerTests(TestCase):
    def setUp(self):
        self.customer = CustomUser.objects.create_user(
            username="cart-ui-customer",
            password="PassFail123!",
            role=Role.CUSTOMER,
        )
        vendor_user = CustomUser.objects.create_user(
            username="cart-ui-vendor",
            password="PassFail123!",
            role=Role.VENDOR,
        )
        vendor = VendorProfile.objects.create(
            user=vendor_user,
            company_name="Cart Vendor",
            slug="cart-vendor",
            contact_email="vendor@example.com",
            approval_status=ApprovalStatus.APPROVED,
        )
        category = Category.objects.create(name="Cart Category", slug="cart-category")
        self.product = Product.objects.create(
            vendor=vendor,
            category=category,
            name="Cart Product",
            slug="cart-product",
            price=Decimal("10.00"),
        )
        self.inventory = Inventory.objects.create(product=self.product, quantity_on_hand=5)
        self.cart = Cart.objects.create(customer=self.customer)

    def add_item(self, quantity=2, added_price=Decimal("10.00")):
        return CartItem.objects.create(
            cart=self.cart,
            product=self.product,
            quantity=quantity,
            added_price=added_price,
        )

    def test_serializer_reports_price_change_and_stock_shortage(self):
        self.add_item()
        self.product.price = Decimal("12.50")
        self.product.save(update_fields=["price"])
        Inventory.objects.filter(pk=self.inventory.pk).update(quantity_on_hand=1)

        data = serialize_cart(self.cart)
        item = data["items"][0]

        self.assertEqual(item["current_price"], "12.50")
        self.assertEqual(item["added_price"], "10.00")
        self.assertEqual(item["line_total"], "25.00")
        self.assertTrue(item["price_changed"])
        self.assertFalse(item["unavailable"])
        self.assertTrue(item["stock_shortage"])
        self.assertEqual(data["vendor_subtotals"][0]["total"], "25.00")

    def test_serializer_reports_unavailable_item(self):
        self.add_item(quantity=1)
        Inventory.objects.filter(pk=self.inventory.pk).update(quantity_on_hand=0)

        item = serialize_cart(self.cart)["items"][0]

        self.assertTrue(item["unavailable"])
        self.assertTrue(item["stock_shortage"])
        self.assertFalse(item["price_changed"])

    def test_cart_api_sets_added_price_once_and_updates_quantity(self):
        self.client.force_login(self.customer)
        add_response = self.client.post(
            "/api/cart/items/",
            data=json.dumps({"product_id": self.product.id, "quantity": 1}),
            content_type="application/json",
        )
        self.assertEqual(add_response.status_code, 200)
        item_id = add_response.json()["items"][0]["id"]
        self.assertEqual(add_response.json()["items"][0]["added_price"], "10.00")

        self.product.price = Decimal("14.00")
        self.product.save(update_fields=["price"])
        patch_response = self.client.patch(
            f"/api/cart/items/{item_id}/",
            data=json.dumps({"quantity": 3}),
            content_type="application/json",
        )
        payload = patch_response.json()
        item = payload["items"][0]

        self.assertEqual(patch_response.status_code, 200)
        self.assertEqual(item["current_price"], "14.00")
        self.assertEqual(item["added_price"], "10.00")
        self.assertTrue(item["price_changed"])
        self.assertEqual(item["line_total"], "42.00")
        self.assertEqual(payload["count"], 3)
        self.assertEqual(payload["total"], "42.00")
        self.assertEqual(payload["vendor_subtotals"][0]["total"], "42.00")
        self.assertEqual(CartItem.objects.get(pk=item_id).added_price, Decimal("10.00"))

    def test_cart_api_rejects_quantity_above_stock_without_changing_item(self):
        item = self.add_item(quantity=1)
        self.client.force_login(self.customer)

        response = self.client.patch(
            f"/api/cart/items/{item.id}/",
            data=json.dumps({"quantity": 9}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        item.refresh_from_db()
        self.assertEqual(item.quantity, 1)
