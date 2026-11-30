import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("app", "0003_cart_price_snapshot"),
    ]

    operations = [
        migrations.AlterField(
            model_name="notification",
            name="notification_type",
            field=models.CharField(
                choices=[
                    ("ORDER_PLACED", "Order placed"),
                    ("ORDER_STATUS", "Order status changed"),
                    ("LOW_STOCK", "Low stock"),
                    ("ORDER_CANCELLED", "Order cancelled"),
                ],
                max_length=30,
            ),
        ),
        migrations.AddField(
            model_name="notification",
            name="related_order",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="notifications",
                to="app.order",
            ),
        ),
        migrations.AddField(
            model_name="notification",
            name="related_product",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="notifications",
                to="app.product",
            ),
        ),
        migrations.AddIndex(
            model_name="notification",
            index=models.Index(fields=["recipient", "id"], name="idx_notification_recipient_id"),
        ),
    ]
