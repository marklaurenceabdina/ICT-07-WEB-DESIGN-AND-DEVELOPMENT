from decimal import Decimal

from django.db import migrations, models


def backfill_added_price(apps, schema_editor):
    CartItem = apps.get_model("app", "CartItem")
    for item in CartItem.objects.select_related("product").all():
        CartItem.objects.filter(pk=item.pk).update(added_price=item.product.price)


class Migration(migrations.Migration):
    dependencies = [
        ("app", "0002_audit_constraints_indexes"),
    ]

    operations = [
        migrations.AddField(
            model_name="cartitem",
            name="added_price",
            field=models.DecimalField(decimal_places=2, max_digits=12, default=Decimal("0.00")),
        ),
        migrations.RunPython(backfill_added_price, migrations.RunPython.noop),
    ]
