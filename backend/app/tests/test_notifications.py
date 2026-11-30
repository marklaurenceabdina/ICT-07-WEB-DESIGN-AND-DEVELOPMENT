import json
from decimal import Decimal
from itertools import islice

from django.middleware.csrf import get_token
from django.test import Client, TestCase
from django.utils import timezone

from app.models import (
    ApprovalStatus,
    Cart,
    CartItem,
    Category,
    CustomUser,
    Inventory,
    Notification,
    Order,
    OrderItem,
    OrderStatus,
    Payment,
    PaymentMethod,
    PaymentStatus,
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


class NotificationFixtureMixin:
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
        cart, _ = Cart.objects.get_or_create(customer=customer)
        for product, quantity in items:
            CartItem.objects.create(cart=cart, product=product, quantity=quantity)
        return cart

    def create_vendor_order(self, customer, vendor, product, order_number, quantity=1):
        order = Order.objects.create(
            order_number=order_number,
            customer=customer,
            email_snapshot=SHIPPING["email"],
            full_name=SHIPPING["full_name"],
            shipping_address=SHIPPING["shipping_address"],
            city=SHIPPING["city"],
            region=SHIPPING["region"],
            postal_code=SHIPPING["postal_code"],
            country=SHIPPING["country"],
            status=OrderStatus.PAID,
        )
        vendor_order = VendorOrder.objects.create(
            parent=order,
            vendor=vendor,
            status=OrderStatus.PAID,
        )
        OrderItem.objects.create(
            vendor_order=vendor_order,
            product=product,
            product_name_snapshot=product.name,
            unit_price_snapshot=product.price,
            quantity=quantity,
        )
        Payment.objects.create(
            order=order,
            method=PaymentMethod.CARD,
            provider_reference=f"PAY-{order_number}",
            amount=product.price * quantity,
            status=PaymentStatus.PAID,
            paid_at=timezone.now(),
        )
        return order, vendor_order


class CheckoutNotificationTests(NotificationFixtureMixin, TestCase):
    def setUp(self):
        self.customer = self.create_user("checkout-notify-customer", Role.CUSTOMER)
        self.vendor = self.create_vendor("checkout-notify-vendor", "Notify Vendor", "notify-vendor")
        self.product = self.create_product(
            self.vendor,
            "Notified Laptop",
            "notified-laptop",
            "100.00",
            10,
        )

    def test_committed_checkout_notifies_vendor_and_customer(self):
        cart = self.create_cart(self.customer, [(self.product, 2)])

        with self.captureOnCommitCallbacks(execute=True):
            order = create_checkout_order(customer=self.customer, cart=cart, shipping=SHIPPING)

        vendor_notifications = Notification.objects.filter(
            recipient=self.vendor.user,
            notification_type=Notification.NotificationType.ORDER_PLACED,
        )
        customer_notifications = Notification.objects.filter(
            recipient=self.customer,
            notification_type=Notification.NotificationType.ORDER_PLACED,
        )
        self.assertEqual(vendor_notifications.count(), 1)
        self.assertEqual(customer_notifications.count(), 1)
        self.assertIn(str(order.id), customer_notifications.get().related_url)
        self.assertRegex(
            vendor_notifications.get().message,
            r"^New order #[A-Z0-9]{4}: 2 items$",
        )

    def test_rolled_back_checkout_creates_no_notifications(self):
        cart = self.create_cart(self.customer, [(self.product, 1)])

        def abort():
            raise RuntimeError("abort before lock")

        with self.captureOnCommitCallbacks(execute=True), self.assertRaises(RuntimeError):
            create_checkout_order(
                customer=self.customer,
                cart=cart,
                shipping=SHIPPING,
                before_lock=abort,
            )

        self.assertEqual(Notification.objects.count(), 0)
        self.assertEqual(Order.objects.count(), 0)


class LowStockNotificationTests(NotificationFixtureMixin, TestCase):
    def setUp(self):
        self.customer = self.create_user("low-stock-customer", Role.CUSTOMER)
        self.vendor = self.create_vendor("low-stock-vendor", "Low Stock Vendor", "low-stock")
        self.product = self.create_product(
            self.vendor,
            "Threshold Product",
            "threshold-product",
            "25.00",
            5,
            reorder=4,
        )

    def test_low_stock_notification_fires_once_on_threshold_crossing(self):
        first_cart = self.create_cart(self.customer, [(self.product, 1)])

        with self.captureOnCommitCallbacks(execute=True):
            create_checkout_order(customer=self.customer, cart=first_cart, shipping=SHIPPING)

        self.product.refresh_from_db()
        self.assertEqual(self.product.inventory.quantity_on_hand, 4)
        low_stock = Notification.objects.filter(
            recipient=self.vendor.user,
            notification_type=Notification.NotificationType.LOW_STOCK,
        )
        self.assertEqual(low_stock.count(), 1)

        second_cart = self.create_cart(self.customer, [(self.product, 1)])
        with self.captureOnCommitCallbacks(execute=True):
            create_checkout_order(customer=self.customer, cart=second_cart, shipping=SHIPPING)

        self.product.refresh_from_db()
        self.assertEqual(self.product.inventory.quantity_on_hand, 3)
        self.assertEqual(low_stock.count(), 1)


class VendorOrderStatusNotificationTests(NotificationFixtureMixin, TestCase):
    def setUp(self):
        self.vendor = self.create_vendor("status-vendor", "Status Vendor", "status-vendor")
        self.other_vendor = self.create_vendor("other-vendor", "Other Vendor", "other-vendor")
        self.product = self.create_product(
            self.vendor,
            "Status Product",
            "status-product",
            "75.00",
            20,
        )
        self.shipped_customer = self.create_user("shipped-customer", Role.CUSTOMER)
        self.cancelled_customer = self.create_user("cancelled-customer", Role.CUSTOMER)

    def patch_status(self, vendor_order_id, status_value):
        return self.client.patch(
            f"/api/vendor/orders/{vendor_order_id}/status/",
            data=json.dumps({"status": status_value}),
            content_type="application/json",
        )

    def test_status_changes_notify_customer_with_expected_notification_types(self):
        _, shipped_vendor_order = self.create_vendor_order(
            self.shipped_customer,
            self.vendor,
            self.product,
            "ORD-SHIPNOTIFY",
        )
        _, cancelled_vendor_order = self.create_vendor_order(
            self.cancelled_customer,
            self.vendor,
            self.product,
            "ORD-CANCELNOTIFY",
        )
        self.client.force_login(self.vendor.user)

        with self.captureOnCommitCallbacks(execute=True):
            shipped_response = self.patch_status(shipped_vendor_order.id, "SHIPPED")
        with self.captureOnCommitCallbacks(execute=True):
            cancelled_response = self.patch_status(cancelled_vendor_order.id, "CANCELLED")

        self.assertEqual(shipped_response.status_code, 200)
        self.assertEqual(cancelled_response.status_code, 200)
        shipped_vendor_order.refresh_from_db()
        cancelled_vendor_order.refresh_from_db()
        self.assertEqual(shipped_vendor_order.status, OrderStatus.SHIPPED)
        self.assertEqual(cancelled_vendor_order.status, OrderStatus.CANCELLED)

        self.assertTrue(
            Notification.objects.filter(
                recipient=self.shipped_customer,
                notification_type=Notification.NotificationType.ORDER_STATUS,
            ).exists()
        )
        self.assertFalse(
            Notification.objects.filter(
                recipient=self.shipped_customer,
                notification_type=Notification.NotificationType.ORDER_CANCELLED,
            ).exists()
        )
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.cancelled_customer,
                notification_type=Notification.NotificationType.ORDER_CANCELLED,
            ).exists()
        )
        self.assertFalse(
            Notification.objects.filter(
                recipient=self.cancelled_customer,
                notification_type=Notification.NotificationType.ORDER_STATUS,
            ).exists()
        )

    def test_other_vendor_cannot_update_order_status(self):
        customer = self.create_user("status-other-customer", Role.CUSTOMER)
        _, vendor_order = self.create_vendor_order(
            customer,
            self.vendor,
            self.product,
            "ORD-OTHERVENDOR",
        )
        self.client.force_login(self.other_vendor.user)

        response = self.patch_status(vendor_order.id, "SHIPPED")

        self.assertEqual(response.status_code, 404)
        vendor_order.refresh_from_db()
        self.assertEqual(vendor_order.status, OrderStatus.PAID)
        self.assertFalse(Notification.objects.filter(recipient=customer).exists())


class NotificationStreamTests(NotificationFixtureMixin, TestCase):
    def setUp(self):
        self.owner = self.create_user("stream-owner", Role.CUSTOMER)
        self.other_user = self.create_user("stream-other", Role.CUSTOMER)
        self.old_notification = Notification.objects.create(
            recipient=self.owner,
            notification_type=Notification.NotificationType.ORDER_STATUS,
            title="Old notification",
            message="Old owner notification",
            related_url="/orders/1/",
        )
        self.other_notification = Notification.objects.create(
            recipient=self.other_user,
            notification_type=Notification.NotificationType.LOW_STOCK,
            title="Other notification",
            message="Other user notification",
            related_url="/vendor/products/1/",
        )
        self.new_notification = Notification.objects.create(
            recipient=self.owner,
            notification_type=Notification.NotificationType.ORDER_STATUS,
            title="New notification",
            message="New owner notification",
            related_url="/orders/2/",
        )

    @staticmethod
    def decode_chunk(chunk):
        return chunk.decode() if isinstance(chunk, bytes) else chunk

    def read_chunks(self, iterator, limit):
        return [self.decode_chunk(chunk) for chunk in islice(iterator, limit)]

    def read_chunks_until_event(self, iterator, limit=5):
        chunks = []
        for chunk in islice(iterator, limit):
            chunks.append(self.decode_chunk(chunk))
            if self.parse_events(chunks):
                break
        return chunks

    @staticmethod
    def parse_events(chunks):
        events = []
        for block in "".join(chunks).replace("\r\n", "\n").split("\n\n"):
            fields = {}
            for line in block.splitlines():
                if not line or line.startswith(":"):
                    continue
                key, separator, value = line.partition(":")
                if separator and value.startswith(" "):
                    value = value[1:]
                fields[key] = value
            if "event" in fields and "data" in fields:
                events.append(fields)
        return events

    def test_stream_requires_authentication_with_json_401(self):
        response = self.client.get(
            "/api/notifications/stream/",
            HTTP_ACCEPT="application/json",
        )

        self.assertEqual(response.status_code, 401)
        self.assertIn("application/json", response["Content-Type"])
        body = response.content.decode().lower()
        self.assertNotIn("<!doctype html", body)
        self.assertNotIn("<html", body)
        self.assertIn("detail", response.json())

    def test_stream_headers_and_first_connection_does_not_replay_history(self):
        self.client.force_login(self.owner)

        response = self.client.get("/api/notifications/stream/")

        self.assertEqual(response.status_code, 200)
        self.assertIn("text/event-stream", response["Content-Type"])
        self.assertEqual(response["Cache-Control"], "no-cache")
        self.assertEqual(response["X-Accel-Buffering"], "no")
        iterator = iter(response.streaming_content)
        first_chunk = self.decode_chunk(next(iterator))
        self.assertTrue(first_chunk.startswith(": connected"))
        replay_text = "".join(self.read_chunks(iterator, 2))
        self.assertNotIn(f"id: {self.old_notification.id}", replay_text)
        self.assertNotIn(f"id: {self.new_notification.id}", replay_text)

    def test_stream_resumes_after_last_event_id_and_only_for_owner(self):
        self.client.force_login(self.owner)

        response = self.client.get(
            "/api/notifications/stream/",
            HTTP_LAST_EVENT_ID=str(self.old_notification.id),
        )

        self.assertEqual(response.status_code, 200)
        iterator = iter(response.streaming_content)
        chunks = self.read_chunks_until_event(iterator)
        events = [
            event
            for event in self.parse_events(chunks)
            if event["event"] in {choice.value for choice in Notification.NotificationType}
        ]
        self.assertEqual([event["id"] for event in events], [str(self.new_notification.id)])

        event = events[0]
        self.assertEqual(event["event"], "ORDER_STATUS")
        payload = json.loads(event["data"])
        self.assertEqual(payload["id"], self.new_notification.id)
        payload_type = payload.get("notification_type", payload.get("type"))
        self.assertEqual(payload_type, "ORDER_STATUS")
        self.assertEqual(payload["title"], self.new_notification.title)
        self.assertEqual(payload["message"], self.new_notification.message)
        self.assertEqual(payload["related_url"], self.new_notification.related_url)
        self.assertFalse(payload["is_read"])


class NotificationInboxTests(NotificationFixtureMixin, TestCase):
    def setUp(self):
        self.owner = self.create_user("inbox-owner", Role.CUSTOMER)
        self.other_user = self.create_user("inbox-other", Role.CUSTOMER)
        self.owner_notification = Notification.objects.create(
            recipient=self.owner,
            notification_type=Notification.NotificationType.ORDER_PLACED,
            title="Order placed",
            message="Your order was placed",
            related_url="/orders/1/",
        )
        self.other_notification = Notification.objects.create(
            recipient=self.other_user,
            notification_type=Notification.NotificationType.ORDER_PLACED,
            title="Other order",
            message="Another customer order",
            related_url="/orders/2/",
        )
        self.second_owner_notification = Notification.objects.create(
            recipient=self.owner,
            notification_type=Notification.NotificationType.ORDER_STATUS,
            title="Order shipped",
            message="Your order was shipped",
            related_url="/orders/1/",
        )

    def test_list_is_owner_scoped_with_unread_count_and_cursor_shape(self):
        self.client.force_login(self.owner)

        response = self.client.get("/api/notifications/")

        self.assertEqual(response.status_code, 200)
        data = response.json()
        items = data.get("notifications")
        if items is None:
            items = data.get("results", data.get("items"))
        self.assertIsNotNone(items)
        self.assertEqual(
            {item["id"] for item in items},
            {self.owner_notification.id, self.second_owner_notification.id},
        )
        self.assertNotIn(self.other_notification.id, {item["id"] for item in items})
        self.assertEqual(data["unread_count"], 2)
        self.assertIn("next_cursor", data)
        self.assertIn("has_more", data)
        for item in items:
            self.assertIn("notification_type", item)
            self.assertIn("title", item)
            self.assertIn("message", item)
            self.assertIn("related_url", item)
            self.assertIn("is_read", item)
            self.assertIn("created_at", item)

    def test_mark_read_and_read_all_enforce_ownership_and_csrf(self):
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.owner)
        token = get_token(csrf_client.get("/api/notifications/").wsgi_request)
        csrf_client.cookies["csrftoken"] = token
        mark_url = f"/api/notifications/{self.owner_notification.id}/read/"
        other_mark_url = f"/api/notifications/{self.other_notification.id}/read/"
        read_all_url = "/api/notifications/read-all/"

        self.assertEqual(csrf_client.post(mark_url).status_code, 403)
        self.assertEqual(csrf_client.post(read_all_url).status_code, 403)

        with self.captureOnCommitCallbacks(execute=True):
            marked_response = csrf_client.post(mark_url, HTTP_X_CSRFTOKEN=token)
        self.assertEqual(marked_response.status_code, 200)
        self.owner_notification.refresh_from_db()
        self.assertTrue(self.owner_notification.is_read)

        with self.captureOnCommitCallbacks(execute=True):
            other_marked_response = csrf_client.post(other_mark_url, HTTP_X_CSRFTOKEN=token)
        self.assertEqual(other_marked_response.status_code, 404)
        self.other_notification.refresh_from_db()
        self.assertFalse(self.other_notification.is_read)

        with self.captureOnCommitCallbacks(execute=True):
            read_all_response = csrf_client.post(read_all_url, HTTP_X_CSRFTOKEN=token)
        self.assertEqual(read_all_response.status_code, 200)
        self.second_owner_notification.refresh_from_db()
        self.other_notification.refresh_from_db()
        self.assertTrue(self.second_owner_notification.is_read)
        self.assertFalse(self.other_notification.is_read)


class InventoryLowStockNotificationTests(NotificationFixtureMixin, TestCase):
    def setUp(self):
        self.vendor = self.create_vendor("inventory-vendor", "Inventory Vendor", "inventory")
        self.product = self.create_product(
            self.vendor,
            "Inventory Product",
            "inventory-product",
            "40.00",
            10,
            reorder=5,
        )

    def test_patch_crossing_threshold_creates_low_stock_notification(self):
        self.client.force_login(self.vendor.user)

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.patch(
                f"/api/vendor/inventory/{self.product.inventory.id}/",
                data=json.dumps({"quantity_on_hand": 4}),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        notifications = Notification.objects.filter(
            recipient=self.vendor.user,
            notification_type=Notification.NotificationType.LOW_STOCK,
        )
        self.assertEqual(notifications.count(), 1)
        self.assertIn(self.product.name, notifications.get().message)
