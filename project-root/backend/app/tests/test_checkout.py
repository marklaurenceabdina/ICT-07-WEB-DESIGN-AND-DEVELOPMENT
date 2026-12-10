import threading
from decimal import Decimal
from threading import BrokenBarrierError
from unittest import skipUnless

from django.db import DatabaseError, close_old_connections, connection
from django.test import TestCase, TransactionTestCase

from app.models import (
    ApprovalStatus,
    Cart,
    CartItem,
    Category,
    CustomUser,
    Inventory,
    Notification,
    Order,
    Payment,
    Product,
    Role,
    StockMovement,
    VendorProfile,
)
from app.services import CheckoutError, create_checkout_order

SHIPPING = {
    "full_name": "Test Customer",
    "shipping_address": "1 Main Street",
    "city": "Test City",
    "region": "Test Region",
    "postal_code": "10000",
    "country": "Testland",
    "email": "buyer@example.com",
}


class CheckoutFixtureMixin:
    def create_user(self, username, role):
        return CustomUser.objects.create_user(
            username=username,
            password="PassFail123!",
            role=role,
        )

    def create_vendor(self, username, company_name, slug):
        vendor_user = self.create_user(username, Role.VENDOR)
        return VendorProfile.objects.create(
            user=vendor_user,
            company_name=company_name,
            slug=slug,
            contact_email=f"{slug}@example.com",
            approval_status=ApprovalStatus.APPROVED,
        )

    def create_product(self, vendor, name, slug, price, stock, reorder=2):
        category, _ = Category.objects.get_or_create(
            slug="electronics",
            defaults={"name": "Electronics"},
        )
        product = Product.objects.create(
            vendor=vendor,
            category=category,
            name=name,
            slug=slug,
            price=Decimal(price),
        )
        Inventory.objects.create(
            product=product,
            quantity_on_hand=stock,
            reorder_level=reorder,
        )
        return product

    def create_cart(self, customer, items):
        cart = Cart.objects.create(customer=customer)
        for product, quantity in items:
            CartItem.objects.create(cart=cart, product=product, quantity=quantity)
        return cart


class CheckoutServiceTests(CheckoutFixtureMixin, TestCase):
    def setUp(self):
        self.customer = self.create_user("customer", Role.CUSTOMER)
        self.vendor_one = self.create_vendor("vendor1", "Vendor One", "vendor-one")
        self.vendor_two = self.create_vendor("vendor2", "Vendor Two", "vendor-two")
        self.product_one = self.create_product(
            self.vendor_one,
            "Laptop",
            "laptop",
            "100.00",
            10,
        )
        self.product_two = self.create_product(
            self.vendor_two,
            "Monitor",
            "monitor",
            "50.00",
            8,
        )

    def test_checkout_creates_parent_and_per_vendor_orders(self):
        cart = self.create_cart(
            self.customer,
            [(self.product_one, 2), (self.product_two, 1)],
        )

        with self.captureOnCommitCallbacks(execute=True):
            order = create_checkout_order(customer=self.customer, cart=cart, shipping=SHIPPING)

        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(order.vendor_orders.count(), 2)
        self.assertEqual(
            order.vendor_orders.get(vendor=self.vendor_one).items.count(),
            1,
        )
        self.assertEqual(
            order.vendor_orders.get(vendor=self.vendor_two).items.count(),
            1,
        )

        item = order.vendor_orders.get(vendor=self.vendor_one).items.get()
        self.assertEqual(item.product_name_snapshot, "Laptop")
        self.assertEqual(item.unit_price_snapshot, Decimal("100.00"))
        self.assertEqual(item.quantity, 2)

        self.product_one.refresh_from_db()
        self.product_two.refresh_from_db()
        self.assertEqual(self.product_one.inventory.quantity_on_hand, 8)
        self.assertEqual(self.product_two.inventory.quantity_on_hand, 7)

        self.assertEqual(StockMovement.objects.count(), 2)
        self.assertEqual(cart.items.count(), 0)
        self.assertEqual(Payment.objects.get(order=order).amount, Decimal("250.00"))
        self.assertTrue(Notification.objects.filter(recipient=self.vendor_one.user).exists())
        self.assertTrue(Notification.objects.filter(recipient=self.customer).exists())

    def test_selecting_subset_places_order_for_only_selected_items(self):
        cart = self.create_cart(
            self.customer,
            [(self.product_one, 2), (self.product_two, 1)],
        )
        selected = cart.items.get(product=self.product_one)

        with self.captureOnCommitCallbacks(execute=True):
            order = create_checkout_order(
                customer=self.customer,
                cart=cart,
                shipping=SHIPPING,
                selected_item_ids=[selected.id],
            )

        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(order.vendor_orders.count(), 1)
        self.assertEqual(order.vendor_orders.get().vendor_id, self.vendor_one.id)
        self.assertEqual(order.vendor_orders.get().items.get().quantity, 2)
        self.assertEqual(Payment.objects.get(order=order).amount, Decimal("200.00"))

        self.product_one.refresh_from_db()
        self.product_two.refresh_from_db()
        self.assertEqual(self.product_one.inventory.quantity_on_hand, 8)
        self.assertEqual(self.product_two.inventory.quantity_on_hand, 8)
        self.assertEqual(cart.items.count(), 1)
        remaining = cart.items.get()
        self.assertEqual(remaining.product_id, self.product_two.id)
        self.assertEqual(remaining.quantity, 1)

    def test_partial_checkout_rollback_leaves_cart_and_stock_unchanged(self):
        cart = self.create_cart(
            self.customer,
            [(self.product_one, 2), (self.product_two, 99)],
        )
        selected_one = cart.items.get(product=self.product_one)
        selected_two = cart.items.get(product=self.product_two)

        with self.assertRaises(CheckoutError):
            create_checkout_order(
                customer=self.customer,
                cart=cart,
                shipping=SHIPPING,
                selected_item_ids=[selected_one.id, selected_two.id],
            )

        self.product_one.refresh_from_db()
        self.product_two.refresh_from_db()
        self.assertEqual(self.product_one.inventory.quantity_on_hand, 10)
        self.assertEqual(self.product_two.inventory.quantity_on_hand, 8)
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(Payment.objects.count(), 0)
        self.assertEqual(StockMovement.objects.count(), 0)
        self.assertEqual(cart.items.count(), 2)

    def test_tampered_selected_item_id_is_rejected(self):
        other_customer = self.create_user("tamper-customer", Role.CUSTOMER)
        other_cart = self.create_cart(other_customer, [(self.product_one, 1)])
        foreign_item = other_cart.items.get()
        cart = self.create_cart(self.customer, [(self.product_two, 1)])

        with self.assertRaises(CheckoutError):
            create_checkout_order(
                customer=self.customer,
                cart=cart,
                shipping=SHIPPING,
                selected_item_ids=[foreign_item.id],
            )

        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(cart.items.count(), 1)

    def test_empty_selection_is_rejected(self):
        cart = self.create_cart(self.customer, [(self.product_one, 1)])

        with self.assertRaises(CheckoutError):
            create_checkout_order(
                customer=self.customer,
                cart=cart,
                shipping=SHIPPING,
                selected_item_ids=[],
            )

        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(cart.items.count(), 1)

    def test_insufficient_stock_rolls_back_all_writes(self):
        cart = self.create_cart(self.customer, [(self.product_one, 11)])

        with self.assertRaises(CheckoutError):
            create_checkout_order(customer=self.customer, cart=cart, shipping=SHIPPING)

        self.product_one.refresh_from_db()
        self.assertEqual(self.product_one.inventory.quantity_on_hand, 10)
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(StockMovement.objects.count(), 0)
        self.assertEqual(Payment.objects.count(), 0)
        self.assertEqual(cart.items.count(), 1)

    def test_cart_must_belong_to_customer(self):
        other_customer = self.create_user("other-customer", Role.CUSTOMER)
        cart = self.create_cart(other_customer, [(self.product_one, 1)])

        with self.assertRaises(CheckoutError):
            create_checkout_order(customer=self.customer, cart=cart, shipping=SHIPPING)


class CheckoutViewTests(CheckoutFixtureMixin, TestCase):
    def setUp(self):
        self.customer = self.create_user("checkout-customer", Role.CUSTOMER)
        self.vendor = self.create_vendor("checkout-vendor", "Checkout Vendor", "checkout-vendor")
        self.product = self.create_product(
            self.vendor,
            "Checkout Product",
            "checkout-product",
            "25.00",
            5,
        )
        self.cart = self.create_cart(self.customer, [(self.product, 2)])
        self.client.force_login(self.customer)

    def post_checkout(self, selected_item_ids=None, **overrides):
        data = {**SHIPPING, "payment_method": "CARD", **overrides}
        if selected_item_ids is None:
            selected_item_ids = list(self.cart.items.values_list("id", flat=True))
        data["selected_item_ids"] = [str(item_id) for item_id in selected_item_ids]
        return self.client.post("/checkout/", data)

    def test_checkout_page_renders_styled_form_and_summary(self):
        session = self.client.session
        session['cart_selected_item_ids'] = list(self.cart.items.values_list('id', flat=True))
        session.save()
        response = self.client.get("/checkout/")
        html = response.content.decode()

        self.assertEqual(response.status_code, 200)
        self.assertIn("Contact", html)
        self.assertIn("Shipping address", html)
        self.assertIn("Payment", html)
        self.assertIn('autocomplete="name"', html)
        self.assertIn('autocomplete="street-address"', html)
        self.assertIn("payment-option", html)
        self.assertIn("Checkout Vendor", html)
        self.assertIn("Edit cart", html)
        self.assertIn("Place order", html)
        self.assertIn("Selected:", html)
        self.assertIn('name="selected_item_ids"', html)
        self.assertNotIn("Shipping\n", html)
        self.assertNotIn("Tax\n", html)

    def test_checkout_rejects_tampered_selected_item_id(self):
        other_customer = self.create_user("view-tamper-customer", Role.CUSTOMER)
        other_cart = self.create_cart(other_customer, [(self.product, 1)])
        foreign_item = other_cart.items.get()

        response = self.post_checkout(selected_item_ids=[foreign_item.id])

        self.assertEqual(response.status_code, 403)
        self.assertIn("One or more selected items are invalid", response.content.decode())
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(self.cart.items.count(), 1)

    def test_empty_required_fields_show_inline_errors(self):
        response = self.client.post("/checkout/", {"payment_method": "CARD"})
        html = response.content.decode()

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)
        self.assertIn("is-invalid", html)
        self.assertIn("invalid-feedback d-block", html)
        self.assertIn('role="alert"', html)
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(self.cart.items.count(), 1)

    def test_order_with_enough_stock_succeeds(self):
        response = self.post_checkout()

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, f"/orders/{Order.objects.get().id}/")
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(self.cart.items.count(), 0)
        self.product.refresh_from_db()
        self.assertEqual(self.product.inventory.quantity_on_hand, 3)

    def test_reduced_stock_shows_rollback_alert_and_preserves_cart(self):
        Inventory.objects.filter(product=self.product).update(quantity_on_hand=1)

        response = self.post_checkout()
        self.assertRedirects(response, "/cart/", fetch_redirect_response=False)
        response = self.client.get("/cart/")
        html = response.content.decode()

        self.assertEqual(response.status_code, 200)
        self.assertIn("Order not placed. Insufficient stock for: Checkout Product", html)
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(self.cart.items.count(), 1)
        self.product.refresh_from_db()
        self.assertEqual(self.product.inventory.quantity_on_hand, 1)

    def test_double_submit_creates_one_order(self):
        first = self.post_checkout()
        second = self.post_checkout()

        self.assertEqual(first.status_code, 302)
        self.assertEqual(Order.objects.count(), 1)
        self.assertIn(second.status_code, (200, 302))
        if second.status_code == 302:
            self.assertEqual(second.url, "/cart/")
        else:
            self.assertIn("Cart is empty", second.content.decode())


@skipUnless(
    connection.features.has_select_for_update,
    "requires a database with SELECT FOR UPDATE support",
)
class CheckoutConcurrencyTests(CheckoutFixtureMixin, TransactionTestCase):
    def setUp(self):
        self.customer_one = self.create_user("buyer-one", Role.CUSTOMER)
        self.customer_two = self.create_user("buyer-two", Role.CUSTOMER)
        self.vendor = self.create_vendor("vendor", "Vendor", "vendor")
        self.product = self.create_product(
            self.vendor,
            "Last Unit",
            "last-unit",
            "25.00",
            1,
        )
        self.cart_one = self.create_cart(self.customer_one, [(self.product, 1)])
        self.cart_two = self.create_cart(self.customer_two, [(self.product, 1)])

    def test_two_buyers_cannot_purchase_the_last_unit(self):
        barrier = threading.Barrier(2, timeout=10)
        results = []

        def buy(username, cart_id):
            try:
                close_old_connections()
                customer = CustomUser.objects.get(username=username)
                cart = Cart.objects.get(pk=cart_id)
                create_checkout_order(
                    customer=customer,
                    cart=cart,
                    shipping=SHIPPING,
                    before_lock=lambda: barrier.wait(timeout=10),
                )
                results.append("success")
            except (CheckoutError, DatabaseError, BrokenBarrierError) as exc:
                results.append(f"error: {exc}")
            finally:
                close_old_connections()

        threads = [
            threading.Thread(target=buy, args=("buyer-one", self.cart_one.id)),
            threading.Thread(target=buy, args=("buyer-two", self.cart_two.id)),
        ]

        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        close_old_connections()

        self.assertEqual(results.count("success"), 1)
        self.assertEqual(len([result for result in results if result.startswith("error")]), 1)
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(Payment.objects.count(), 1)
        self.assertEqual(StockMovement.objects.count(), 1)
        self.product.refresh_from_db()
        self.assertEqual(self.product.inventory.quantity_on_hand, 0)
