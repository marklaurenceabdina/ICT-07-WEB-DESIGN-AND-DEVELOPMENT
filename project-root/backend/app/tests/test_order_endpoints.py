from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from app.models import (
    ApprovalStatus,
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
    StockMovement,
    StockMovementType,
    VendorOrder,
    VendorProfile,
)


class OrderEndpointTests(TestCase):
    def setUp(self):
        self.customer = CustomUser.objects.create_user(
            username="customer",
            password="PassFail123!",
            role=Role.CUSTOMER,
        )
        self.other_customer = CustomUser.objects.create_user(
            username="other-customer",
            password="PassFail123!",
            role=Role.CUSTOMER,
        )
        vendor_user = CustomUser.objects.create_user(
            username="vendor",
            password="PassFail123!",
            role=Role.VENDOR,
        )
        self.vendor = VendorProfile.objects.create(
            user=vendor_user,
            company_name="Tech Hub",
            slug="tech-hub",
            contact_email="vendor@example.com",
            approval_status=ApprovalStatus.APPROVED,
        )
        self.category = Category.objects.create(name="Electronics", slug="electronics")
        self.product = Product.objects.create(
            vendor=self.vendor,
            category=self.category,
            name="Laptop",
            slug="laptop",
            price=Decimal("100.00"),
        )
        self.inventory = Inventory.objects.create(
            product=self.product,
            quantity_on_hand=10,
            reorder_level=2,
        )
        self.list_url = reverse("api-customer-orders")

    def create_order(
        self,
        customer,
        order_number,
        order_status,
        *,
        placed_at=None,
        quantity=1,
        deduct_stock=False,
    ):
        order = Order.objects.create(
            order_number=order_number,
            customer=customer,
            email_snapshot="buyer@example.com",
            full_name="Test Customer",
            shipping_address="1 Main Street",
            city="Test City",
            region="Test Region",
            postal_code="10000",
            country="Testland",
            status=order_status,
        )
        if placed_at is not None:
            Order.objects.filter(pk=order.pk).update(placed_at=placed_at)

        vendor_order = VendorOrder.objects.create(
            parent=order,
            vendor=self.vendor,
            status=order_status,
        )
        OrderItem.objects.create(
            vendor_order=vendor_order,
            product=self.product,
            product_name_snapshot=self.product.name,
            unit_price_snapshot=self.product.price,
            quantity=quantity,
        )

        paid = order_status in {
            OrderStatus.PAID,
            OrderStatus.PROCESSING,
            OrderStatus.SHIPPED,
            OrderStatus.DELIVERED,
        }
        Payment.objects.create(
            order=order,
            method=PaymentMethod.CARD,
            provider_reference=f"PAY-{order_number}",
            amount=self.product.price * quantity,
            status=PaymentStatus.PAID if paid else PaymentStatus.PENDING,
            paid_at=timezone.now() if paid else None,
        )

        if deduct_stock:
            new_quantity = self.inventory.quantity_on_hand - quantity
            Inventory.objects.filter(pk=self.inventory.pk).update(
                quantity_on_hand=new_quantity,
            )
            self.inventory.quantity_on_hand = new_quantity

        return order

    def test_authentication_is_required(self):
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, 401)

        cancel_response = self.client.post(
            reverse("api-customer-order-cancel", args=[1]),
        )
        self.assertEqual(cancel_response.status_code, 401)

        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(self.list_url).status_code, 200)

    def test_list_and_cancel_are_scoped_to_the_customer(self):
        own_order = self.create_order(self.customer, "ORD-OWN001", OrderStatus.PAID)
        other_order = self.create_order(self.other_customer, "ORD-OTHER1", OrderStatus.PAID)
        self.client.force_login(self.customer)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [order["id"] for order in response.json()["orders"]],
            [own_order.id],
        )

        cancel_response = self.client.post(
            reverse("api-customer-order-cancel", args=[other_order.id]),
        )
        self.assertEqual(cancel_response.status_code, 404)
        other_order.refresh_from_db()
        self.assertEqual(other_order.status, OrderStatus.PAID)

    def test_status_filter_and_invalid_status(self):
        pending = self.create_order(self.customer, "ORD-PEND01", OrderStatus.PENDING)
        paid = self.create_order(self.customer, "ORD-PAID01", OrderStatus.PAID)
        shipped = self.create_order(self.customer, "ORD-SHIP01", OrderStatus.SHIPPED)
        self.client.force_login(self.customer)

        paid_response = self.client.get(self.list_url, {"status": "PAID"})
        self.assertEqual(paid_response.status_code, 200)
        self.assertEqual(
            [order["id"] for order in paid_response.json()["orders"]],
            [paid.id],
        )

        all_response = self.client.get(self.list_url, {"status": "all"})
        self.assertEqual(all_response.json()["total"], 3)
        self.assertEqual(
            {order["id"] for order in all_response.json()["orders"]},
            {pending.id, paid.id, shipped.id},
        )

        invalid_response = self.client.get(self.list_url, {"status": "UNKNOWN"})
        self.assertEqual(invalid_response.status_code, 400)

    def test_pagination_shape_and_order_fields(self):
        now = timezone.now()
        orders = []
        for index in range(7):
            order_number = "ORD-A1B2C3" if index == 0 else f"ORD-{index:06d}"
            orders.append(
                self.create_order(
                    self.customer,
                    order_number,
                    OrderStatus.PAID,
                    placed_at=now - timedelta(minutes=index),
                )
            )
        self.client.force_login(self.customer)

        response = self.client.get(self.list_url)
        data = response.json()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            set(data),
            {"orders", "total", "page", "page_size", "has_more"},
        )
        self.assertEqual(len(data["orders"]), 6)
        self.assertEqual(data["total"], 7)
        self.assertEqual(data["page"], 1)
        self.assertEqual(data["page_size"], 6)
        self.assertTrue(data["has_more"])
        self.assertEqual(
            [order["id"] for order in data["orders"]],
            [order.id for order in orders[:6]],
        )

        first = data["orders"][0]
        self.assertEqual(
            set(first),
            {
                "id",
                "display_id",
                "order_number",
                "placed_at_iso",
                "placed_at_display",
                "status",
                "status_label",
                "payment_status",
                "item_count",
                "total",
                "vendor_orders",
            },
        )
        self.assertEqual(first["display_id"], "ORD-A1B2C3")
        self.assertEqual(first["status"], "PAID")
        self.assertEqual(first["status_label"], "Confirmed")
        self.assertEqual(first["payment_status"], "PAID")
        self.assertEqual(first["item_count"], 1)
        self.assertEqual(first["total"], "100.00")
        self.assertEqual(len(first["vendor_orders"]), 1)
        self.assertEqual(first["vendor_orders"][0]["vendor"], "Tech Hub")
        self.assertIn(" · ", first["placed_at_display"])
        self.assertTrue(first["placed_at_display"].endswith(("AM", "PM")))

        second_page = self.client.get(self.list_url, {"page": 2}).json()
        self.assertEqual(len(second_page["orders"]), 1)
        self.assertEqual(second_page["page"], 2)
        self.assertFalse(second_page["has_more"])

        oversized = self.client.get(self.list_url, {"page_size": 25})
        self.assertEqual(oversized.status_code, 400)

    def test_cancel_restores_stock_and_updates_order(self):
        order = self.create_order(
            self.customer,
            "ORD-CANCEL1",
            OrderStatus.PAID,
            quantity=2,
            deduct_stock=True,
        )
        self.client.force_login(self.customer)

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                reverse("api-customer-order-cancel", args=[order.id]),
            )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["order"]["status"], "CANCELLED")
        self.assertEqual(data["order"]["status_label"], "Cancelled")
        self.assertEqual(data["order"]["payment_status"], "REFUNDED")
        self.assertEqual(data["order"]["item_count"], 2)
        self.assertEqual(data["order"]["total"], "200.00")

        order.refresh_from_db()
        self.assertEqual(order.status, OrderStatus.CANCELLED)
        self.assertEqual(order.vendor_orders.get().status, OrderStatus.CANCELLED)
        self.assertEqual(order.payment.status, PaymentStatus.REFUNDED)

        self.inventory.refresh_from_db()
        self.assertEqual(self.inventory.quantity_on_hand, 10)
        movement = StockMovement.objects.get(order=order)
        self.assertEqual(movement.movement_type, StockMovementType.RESTOCK)
        self.assertEqual(movement.quantity_delta, 2)
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.customer,
                notification_type=Notification.NotificationType.ORDER_CANCELLED,
            ).exists()
        )

    def test_cancel_rejects_shipped_order(self):
        order = self.create_order(
            self.customer,
            "ORD-SHIP01",
            OrderStatus.SHIPPED,
            quantity=3,
            deduct_stock=True,
        )
        self.client.force_login(self.customer)

        response = self.client.post(
            reverse("api-customer-order-cancel", args=[order.id]),
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()["cancellable"])

        order.refresh_from_db()
        self.assertEqual(order.status, OrderStatus.SHIPPED)
        self.assertEqual(order.vendor_orders.get().status, OrderStatus.SHIPPED)
        self.assertEqual(order.payment.status, PaymentStatus.PAID)
        self.inventory.refresh_from_db()
        self.assertEqual(self.inventory.quantity_on_hand, 7)
        self.assertFalse(StockMovement.objects.filter(order=order).exists())
        self.assertFalse(Notification.objects.filter(recipient=self.customer).exists())
