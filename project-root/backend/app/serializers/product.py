from decimal import Decimal

from rest_framework import serializers


class VendorProductPatchSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200, required=False, allow_blank=False)
    description = serializers.CharField(required=False, allow_blank=True)
    price = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01"),
        required=False,
    )
    is_active = serializers.BooleanField(required=False)

    def update(self, instance, validated_data):
        for field, value in validated_data.items():
            setattr(instance, field, value)
        instance.save()
        return instance
