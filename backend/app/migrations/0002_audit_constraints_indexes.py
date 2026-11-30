from decimal import Decimal

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("app", "0001_initial"),
    ]

    operations = [
        migrations.AddConstraint(
            model_name="product",
            constraint=models.CheckConstraint(
                condition=models.Q(price__gte=Decimal("0.00")),
                name="product_price_nonnegative",
            ),
        ),
        migrations.AddConstraint(
            model_name="inventory",
            constraint=models.CheckConstraint(
                condition=models.Q(quantity_on_hand__gte=0),
                name="inventory_quantity_nonnegative",
            ),
        ),
        migrations.AddConstraint(
            model_name="orderitem",
            constraint=models.CheckConstraint(
                condition=models.Q(unit_price_snapshot__gte=Decimal("0.00")),
                name="suborder_item_price_nonnegative",
            ),
        ),
        migrations.AddConstraint(
            model_name="orderitem",
            constraint=models.CheckConstraint(
                condition=models.Q(unit_price_snapshot__gte=Decimal("0.00")),
                name="order_item_price_nonnegative",
            ),
        ),
        migrations.AddIndex(
            model_name="inventory",
            index=models.Index(fields=["quantity_on_hand"], name="idx_inventory_quantity"),
        ),
        migrations.AddIndex(
            model_name="product",
            index=models.Index(fields=["price"], name="idx_product_price"),
        ),
        migrations.AddIndex(
            model_name="product",
            index=models.Index(fields=["is_active", "created_at"], name="idx_product_active_created"),
        ),
    ]
